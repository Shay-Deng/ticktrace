# TickTrace

纯 Python 的行情数据管道、数据质量检查和事件驱动回测与模拟撮合系统。数据源是 OKX 公开行情（BTC-USDT、ETH-USDT 逐笔成交与订单簿）和 baostock 的 A 股日线，不需要任何账号或密钥。

重点不是“能跑通”，而是把六条数据保证做成可以检查的东西：每条都有代码里的检查、测试和实测数字，所有数字都能用仓库里的脚本重跑出来。

![采集链路仪表盘](docs/img/grafana-collector.jpg)

## 六条保证

| 编号 | 保证 | 怎么做到 | 怎么验证 |
|---|---|---|---|
| G1 | 不重 | 确定性批次号 + 批次日志跳过已提交批次；ReplacingMergeTree，版本号由来源优先级和接收时间决定，读取用 FINAL | 同一天导入 3 次（后两次强制重插），行数与内容、血缘校验和不变 |
| G2 | 不丢 | 实时按 tradeId 连续性检测断档，先从重放日志补，再查库，最后用 REST 分页补；每天与 OKX 官方日归档逐笔对账 | 每日对账报告：仅 ws、ws+REST、最终三个完整率，缺失区间，字段不一致 |
| G3 | 订单簿正确 | 快照 + 增量按 seqId 链重建；OKX 的 checksum 字段已废弃（恒为 0），改为按同一 seqId 与 books5 快照、REST 快照逐档比对，不一致即重新订阅并计数 | 比对通过率、重同步次数（指标、日报） |
| G4 | 可重建 | 原始报文先落盘：分段 gzip、sha256 清单、封存后只读；每行记录批次号、连接、原始文件与偏移 | 删库后从原始层重建，校验和一致；抽样逐行回指原始报文 |
| G5 | 回测确定 | 定点整数运算，事件按 (时间, 序号) 排序，不依赖哈希顺序；运行留档记录 git 版本、配置哈希、数据哈希与结果哈希 | CI 里两次运行（不同 `PYTHONHASHSEED`）结果哈希一致且等于回归基线 |
| G6 | 回放 = 实盘 | 模拟盘与历史回放共用同一套撮合代码 | 未测（M5 未完成） |

## 实测指标

每个数字都注明产生它的脚本和结果文件。没有跑出来的写“未测”。机器：Apple M5 Pro，Python 3.12，ClickHouse 25.8（Docker Desktop）。

| 指标 | 结果 | 来源 |
|---|---|---|
| 历史回补 | BTC-USDT、ETH-USDT 2026-12-02～08 共 14,469,193 笔；14 个交易对日的 tradeId 跨度全部等于笔数（无缺口） | `ticktrace backfill archive` → `results/m1/backfill-week.jsonl` |
| G1 幂等导入 | 799,987 笔导入 3 次，内容、血缘校验和不变；强制重插后物理行数一度为 1,599,974，FINAL 读取与合并后恢复为 799,987 | `scripts/verify_idempotency.py` → `results/m1/idempotency-BTC-USDT-2026-12-08.json` |
| G4 重建 | 删除后从原始层重建，校验和一致；5,000/5,000 行抽样回指原始报文一致 | `scripts/verify_rebuild.py` → `results/m1/rebuild-BTC-USDT-2026-12-08.json` |
| 归档浮点误差 | OKX 归档约 0.008% 的行存在浮点序列化误差（如 `0.0021595299999999998`），规范化后入库并记入隔离表 | 同上 `rows_normalized` |
| 断线恢复（故障注入） | 成交、订单簿两条连接各强制断开一次，都在 1.33 秒内恢复；断线期间缺失的成交由 REST 补齐 | `ticktrace collect` + 故障开关 → `results/m2/smoke-kill-ws-report.json` |
| 重启补齐 | 停机约 3 分钟后重启，BTC 472 笔、ETH 178 笔断档全部由 REST 补齐，最长 6.7 秒 | 同上 |
| 连续运行（前 4.7 小时，2026-12-10 17:58～22:40 UTC） | 实时成交 BTC 67,997 笔、ETH 32,950 笔；启动时检出 BTC 190 笔、ETH 61 笔断档，全部由 REST 补齐，最长 5.6 秒；自然断线 1 次，1.76 秒恢复；books5 逐档比对 135,230/135,230 一致；采集延迟（已校正时钟偏差）P50 BTC 95 ms、ETH 96 ms，P99 BTC 648 ms、ETH 1,214 ms（ETH 未达 §10 的 1,000 ms 目标） | `scripts/collector_report.py` → `results/m6/longrun-day1.json` |
| G2 实时链路完整率 | 未测：第一个完整的实时交易日 2026-12-11 的官方归档预计 12-12 发布，届时每日作业自动对账 | `reports/daily/` |
| 每日对账耗时 | BTC-USDT 799,987 笔 4.5 秒（下载、暂存、逐笔比对、补齐、复核） | `ticktrace reconcile` → `results/m3/reconcile-archive-only-2026-12-08.jsonl` |
| 写入吞吐 | 完整导入一天归档（解压、CSV 解析、精确十进制转换、写入、批次日志）3,232,104 笔，中位数 150,292 行/秒；只计 ClickHouse 写入，中位数 901,639 行/秒（每批 10 万行） | `scripts/bench_ingest.py` → `results/m6/bench_ingest.json` |
| 质量规则（真实数据） | 23 条规则在 BTC-USDT 一天 799,987 笔上全部跑通，约 2.5 秒 | `ticktrace quality run` → `results/m3/quality-real-2026-12-08.txt` |
| 质量规则（注入异常） | 每条规则在 ClickHouse 上注入后，检出数和隔离行数都精确等于注入数；A 股端到端注入 7 类异常全部按数检出 | `tests/integration/test_quality_rules_ch.py`、`tests/integration/test_ashare_quality_e2e.py` |
| A 股复权 | 10 只上证 50 成分股 2020 年起 16,820 行；自算前、后复权价与厂商复权价逐行比对，0 行不一致，最大相对误差 0 | `scripts/run_quality_demo.py` → `results/m3/quality_demo.md` |
| 1 分钟 K 线 | 14 个交易对日，每天 1,440 根，笔数、成交量与逐笔成交全部一致 | `ticktrace derive candles` |
| G5 回测确定性 | 做市示例 12,883 个事件、722 笔成交，A 股均线示例 2,547 个事件、120 笔成交；两次运行结果哈希一致且等于回归基线 | `scripts/bt_determinism.py` → `results/m4/determinism.json`（CI 每次运行） |
| 回放速度 | 完整回放（订单簿重建 + 撮合 + 策略）中位数 37,375 事件/秒；写全量事件流时 8,760 事件/秒；A 股日线 158,192 事件/秒 | `scripts/bench_replay.py` → `results/m4/bench_replay.json` |
| 测试 | 251 个测试，覆盖率 91.8%；ruff、mypy strict 通过 | `make check` |
| G6 回放一致率 | 未测 | — |

服务目标值在动手测量之前写在 [design §10](docs/design.md)。

## 架构

```
OKX WebSocket ──► 原始层（gzip 分段 + sha256 清单，只读）──► 队列 ──► 解析 / 断档检测 / 订单簿重建
OKX REST（补档、参照快照）┘                                          │
OKX 日归档（回补、对账）──► 原始层 ─────────────────────────────────┤
baostock（A 股日线、复权因子）──► 原始层 ───────────────────────────┤
                                                                     ▼
                                        ClickHouse 标准层（trades、book_deltas、A 股日线……，每行带血缘）
                                                                     │
                     ┌───────────────────────────────┬──────────────┴───────────┬─────────────────────┐
                     ▼                               ▼                          ▼                     ▼
          派生层（1 分钟 K 线、复权价）     质量规则 → 结果表、隔离表      每日对账 → 日报        回测 / 模拟撮合
                     └──────────── Airflow 每日作业串起来；Prometheus + Grafana 监控采集链路 ─────────────┘
```

- **采集**（`pipeline/collector.py`）：asyncio；报文先写原始层再入队，队列满时从内存丢弃并记下原始层位置，之后从原始层重放；8 张表各自攒批写入（5,000 行或 1 秒），写失败退避重试，积压超限写入重放日志；断线指数退避重连；每 15 分钟封存原始段。
- **对账**（`pipeline/reconcile.py`）：先拿实时链路的数据与官方归档逐笔比对，衡量实时链路自己做到了什么；再用归档补齐缺口并复核。
- **质量**（`quality/`）：规则写在 `config/quality.yaml`，覆盖缺列、空值、时间戳乱序、序号断档、重复、价格跳变、成交量跳变、盘口交叉、缺复权因子、复权不一致、精度损失；不合格行进隔离表（不删除），每次检查写结果表。
- **回测**（`backtest/`）：自写事件循环。加密货币撮合用逐笔成交和 L2 订单簿：价格被穿过时整笔成交，价格相等时按排队位置部分成交；A 股日线撮合处理涨跌停、停牌、成交量占比上限、T+1、佣金与印花税。每笔成交记录原因，全量事件流落盘。
- **调度**（`deploy/airflow/`）：Airflow 3.4.0，每天 10:00（UTC+8）处理前一天：对账 → 断档复核 → K 线，与 A 股拉取 → 复权并行，然后质量检查 → 延迟分位数 → 日报。

## 运行

需要 Docker 和 [uv](https://docs.astral.sh/uv/)。

```bash
uv sync
make up                     # 启动 ClickHouse（127.0.0.1:8123）
uv run ticktrace db migrate
make check                  # ruff、mypy strict、pytest（含 ClickHouse 集成测试）

# 历史回补一周，并验证幂等与重建
uv run ticktrace backfill archive --inst BTC-USDT ETH-USDT --start 2026-12-02 --end 2026-12-08
uv run python scripts/verify_idempotency.py --inst BTC-USDT --day 2026-12-08
uv run python scripts/verify_rebuild.py --inst BTC-USDT --day 2026-12-08

# 实时采集与监控（Prometheus 127.0.0.1:19090，Grafana 127.0.0.1:13000）
docker compose -f deploy/docker-compose.yml --profile collector --profile monitoring up -d collector prometheus grafana

# 每日作业（Airflow 127.0.0.1:18080）
make airflow-up

# 回测
uv run ticktrace backtest run --config tests/fixtures/bt_okx_mm.yaml
uv run python scripts/bt_determinism.py
```

每个阶段的验收命令和预期输出见 [docs/progress.md](docs/progress.md)。

## 文档

- [docs/design.md](docs/design.md)：设计与数据契约，包括 M0 对数据源的实测核对（OKX 序号与校验字段、归档格式、baostock 复权因子）
- [docs/plan.md](docs/plan.md)：里程碑
- [docs/progress.md](docs/progress.md)、[progress-m3a.md](docs/progress-m3a.md)、[progress-m4.md](docs/progress-m4.md)：每个阶段做了什么、偏离设计的地方和原因、实测结果
- [reports/daily/](reports/daily/)：每日对账与质量报告

## 参考

以下项目只用于设计参考，没有作为依赖，也没有复制代码：

- [cryptofeed](https://github.com/bmoscon/cryptofeed)：交易所连接与写入后端的组织方式
- [qlib](https://github.com/microsoft/qlib) 的 `check_data_health`：数据健康检查的规则划分
- [hftbacktest](https://github.com/nkaz001/hftbacktest)：排队位置模型（风险厌恶排队假设）
- [rqalpha](https://github.com/ricequant/rqalpha) 的 simulation mod：A 股撮合规则（涨跌停、成交量占比）
- [vn.py](https://github.com/vnpy/vnpy) 的事件引擎：事件驱动循环的结构
- [NautilusTrader](https://github.com/nautechsystems/nautilus_trader)：回测与实盘共用撮合代码的架构
