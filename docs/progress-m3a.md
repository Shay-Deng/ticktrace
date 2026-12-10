# 进度记录：M3 中的 A 股入库复权与质量规则引擎（A 股与质量线）

分支 `claude/m3-ashare-quality-c3daa8`，只提交在本分支，未合并 `main`。日期 2026-12-10。
本文件只记本线的工作，`docs/progress.md` 由主线维护。

## 做了什么

| 部分 | 位置 | design |
|---|---|---|
| baostock 拉取：复权因子全量、日线按代码增量、因子变化时整段重拉；重试 3 次（1、2、4 秒退避并重新登录）并计数 | `src/ticktrace/ashare/fetch.py`、`ingest.py` | §2.3、§6.5 |
| 原始层窄接口：`baostock/{k_daily,adj_factor}/{日期}/{start_ns}.jsonl.gz`，封存时 gzip、fsync、sha256、追加 MANIFEST、chmod 0444 | `src/ticktrace/ashare/rawlog.py` | §5.1 |
| 入库：先写原始层再读回；每行带 `batch_id/raw_file/raw_offset/ver`；确定性批次号，已提交批次跳过；入库时结构检查（缺列、空值、精度）不合格进隔离表 | `src/ticktrace/ashare/ingest.py` | §5.4、§7.1 |
| 复权：Decimal 精确计算开高低收的前、后复权价，与厂商复权收盘价交叉验证 | `src/ticktrace/ashare/adjust.py` | §7.2 |
| 质量规则引擎：YAML 配置、11 种规则、隔离表、结果表 | `src/ticktrace/quality/`、`config/quality.yaml` | §7.1 |
| 采集延迟分位数（原始值和时钟偏差校正值） | `src/ticktrace/quality/latency.py` | §7.3 |
| 迁移 `006_quality_detail.sql`：只加列 | `src/ticktrace/store/schema/` | §7.1、§7.3 |
| 命令行：`ticktrace ashare ingest|adjust|reload [--rebuild]`、`ticktrace quality run|latency` | `cli.py` 的 `_registrars()` | — |
| 演示脚本：真实数据跑全部规则，结果写 `results/m3/` | `scripts/run_quality_demo.py` | §6.5、§7 |

股票池（`config/ashare.yaml`，2026-12-10 用 `query_sz50_stocks()` 核对均为上证 50 成分股）：
sh.600519、sh.601318、sh.600036、sh.600900、sh.601012、sh.600276、sh.603259、sh.600030、sh.600887、sh.601888。
演示脚本从因子表实测出的送转股事件（后复权因子单日涨幅 > 10%，2020 年起）：
sh.600276 2020-05-25（×1.2029）、2021-06-10（×1.2028）；sh.601012 2021-06-23（×1.4032）、2022-06-06（×1.4046）；
sh.603259 2020-06-04（×1.4041）、2021-06-08（×1.2025）。

## 偏离及原因

| 偏离 | 原因 |
|---|---|
| A 股两张表的 `ver` 不用 `core.row_version`（最早收到优先），改为 `1×10^15 + recv_ms`（**最新收到优先**），实现为 `ashare.ingest.snapshot_version` | 每出现一个新除权日，全部历史的前复权因子和厂商前复权价都会整体改变（sh.603259 在 2026-09-04 刚除权）。保留最早的一份会让前复权过期。`ver` 仍完全由原始层的 `recv_ns` 决定，重复导入、重建结果不变。没有改 `core.py` |
| 原始层 `m` 不是逐字节原文，而是“字段名 → 返回字符串”的 JSON 对象 | baostock 的报文是库内部的分页压缩协议，拿不到原文；返回的每个字符串原样保存 |
| 停牌日（`tradestatus=0`）空成交量、空成交额按 0 入库 | 首次全量拉取有 17 行因此被隔离（sh.600030 2022-01 配股停牌 6 天，sh.600900 2021-11～12 及 2022-10-26 共 11 天），都是停牌日；交易日的空值仍然隔离 |
| 规则增加 `price_jump`、`volume_jump` 的流式实现；`null_value` 对非 Nullable 列按“等于类型默认值”判断 | 见 design §7.1 补充；ClickHouse 非 Nullable 列存不了 NULL |
| 延迟校正 = 延迟 **+** `offset_ms` | 主线指标约定 `offset = 交易所时钟 − 本机时钟`，按这个约定校正是加；design §7.3 已写明 |
| 改了一处共享测试 `tests/test_schema.py`：允许 `ALTER TABLE … ADD COLUMN IF NOT EXISTS` | 迁移 006 只加列；原测试要求每条语句都是 `CREATE TABLE`。被检查的表集合不变 |
| `trades` 的真实测试数据用演示脚本里的临时导入（OKX ATOM-USDT 2026-12-08 日归档） | 主线的正式回补代码尚未合并；按任务要求不依赖它。合并后应换成主线的 `backfill archive` |

## 自定的待决定项

- 规则阈值：`trades_price_jump` 5%、`trades_volume_jump` 前 1000 笔中位数的 500 倍、A 股 `price_jump` 11%、`ashare_daily_volume_jump` 前 20 日中位数的 10 倍。依据写在 `config/quality.yaml` 每条规则上方。
- 隔离表每条规则每次最多写 10,000 行（`--max-quarantine`），`failed_rows` 始终是精确数。
- 原始层每条 k 线记录都带完整请求参数，未压缩约 20 MB / 全量，压缩后 2.3 MB；量很小，没有为节省空间改格式。
- `ashare/rawlog.py` 与主线 `raw/store.py` 的记录编码、清单字段相同；合并时把 `SegmentWriter` 换成主线的 `RawWriter`、`iter_lines` 换成 `iter_records` 即可。
- 演示脚本里的 OKX 归档导入是临时代码，主线的回补完成后删除。
- 集成测试在同一个库里写入随机代码（`zz.*`）、随机交易对（`T*-USDT`）和 2001 年的测试数据，不删除；规则和演示脚本都按代码、交易对限定范围，不受影响。CI 每次是新库。

## 验收命令与实测输出

环境：本线自己的 ClickHouse，避免和主线冲突。

```bash
TICKTRACE_COMPOSE_PROJECT=tt-quality TICKTRACE_CH_PORT=18123 docker compose -f deploy/docker-compose.yml up -d --wait clickhouse
export TICKTRACE_CH_PORT=18123 TICKTRACE_DATA=$PWD/data
uv run ticktrace db migrate             # applied: 001 … 006_quality_detail.sql
make check                              # ruff、mypy strict、pytest
uv run pytest -m integration            # 集成测试
uv run python scripts/run_quality_demo.py
```

实测（2026-12-10）：

- `make check`：ruff、ruff format、mypy（38 个源文件）全部通过；`91 passed, 10 deselected`，覆盖率 87.27%。
- `pytest -m integration`：`10 passed`。其中：
  - `test_quality_rules_ch.py`（每条 SQL 规则在 ClickHouse 上注入后精确计数，`failed_rows` 与隔离表行数都等于注入数）：missing_column 4 列中缺 2；null_value 10 行注入 3；duplicate_key 23 个物理行中重复 3；seq_gap 删 3 个编号（2 次断档）检出 2；ts_disorder 注入 1 检出 1；price_jump 一个尖峰检出 2（上冲、回落）；volume_jump 注入 1 检出 1；crossed_book 注入 2（另有 1 行单侧为空不算）检出 2；延迟 100 笔 1..100 ms 得 P50=51、P90=91、P99=100、max=100，偏差 +7 ms 后校正 P50=58、max=107。
  - `test_ashare_quality_e2e.py`（真实 baostock 原始记录夹具 sh.601012 2021-05-06..07-30 共 61 个交易日）：干净数据 11 条 A 股规则不合格数全部为 0、复权与厂商 0 不一致；注入后 ingest.null_value 1、ashare_daily_null_value 1、duplicate_key 2、price_jump 1、adj_factor_missing 1、adj_mismatch 28（删除转增因子后 2021-06-23 起的 28 个交易日）、ashare_daily_adj_price_jump 2，其余 0，隔离表行数与之一一相等。
- 首次全量拉取（`ticktrace ashare ingest --today 2026-12-10`）：40 次请求、0 次重试、0 次失败，耗时 385.5 秒（baostock 每次查询约 10 秒）；日线 16,820 行检查，当时 17 行停牌日被隔离（随后按上面的偏离处理，`ticktrace ashare reload --rebuild` 从原始层重建，1.2 秒，16,820 行全部入库、隔离 0 行，未重新拉取）；复权因子 264 行。
- `scripts/run_quality_demo.py`（代码版本 `8c0ab0e`，结果 `results/m3/quality_demo.md`、`quality_demo.json`）：
  - 增量拉取：10 个代码都走增量，40 次请求、0 次重试、0 次失败，20.6 秒；新日线 0 行（拉取时 2026-12-11 尚无数据），因子 264 行与库中相同未重复写入。
  - 幂等（G1）：原始层 4 个 baostock 段共 40 个批次重新导入，40 个全部跳过、写入 0 行；`ashare_daily` FINAL 16,820 行、物理 16,820 行，前后不变；`ashare_adj_factor` 264 / 264 不变。
  - 复权交叉验证：16,820 行，前复权、后复权各比较 16,820 行，**不一致 0 行，最大相对误差 0**（逐位相等）；乘积舍入 0 次；无可用因子 0 行。
  - 规则（A 股范围 2020-01-01..2026-12-10、10 个代码；trades 为 ATOM-USDT 2026-12-08 共 6,645 笔，book_l1 当天无数据检查 0 行）：23 条规则中只有 `ashare_daily_volume_jump`（warn）检出 5 行，均为 sh.600030 的真实放量日（2023-07-28、07-31、08-04 和 2024-10-09、10-10），不是数据错误；其余 22 条不合格数为 0。单条规则耗时 1.8～59.5 ms。
  - OKX 归档：6,645 行 CSV 全部入库（该批在本次运行前的一次运行中导入，本次按批次号跳过），`precision_loss` 0 行；tradeId 无断档、无物理重复。

## 磁盘占用（2026-12-10 实测）

- 原始层 `data/raw/`：2.3 MB（baostock 一次全量日线段 2.3 MB 压缩后、3 个因子段各约 5.4 KB；OKX ATOM-USDT 一日归档 64 KB）。
- ClickHouse（含集成测试写入的测试数据）：`ashare_daily` 1.01 MiB / 17,062 行，`ashare_daily_adj` 1.69 MiB，`ashare_adj_factor` 8.6 KiB，`trades` 136 KiB，`dq_results` 10.8 KiB，`dq_quarantine` 14.7 KiB。
