# TickTrace

纯 Python 的行情数据管道、数据质量检查和事件驱动回测与模拟撮合系统。数据源是 OKX 公开行情（BTC-USDT、ETH-USDT 逐笔成交与订单簿）和 baostock 的 A 股日线、证券主表与指数成分，不需要任何账号或密钥。在此之上有只读查询服务、给大模型用的只读工具，以及一个查数据事故的值班 Agent（唯一用到密钥的部分，见 [docs/oncall.md](docs/oncall.md)）。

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
| G6 | 回放 = 实盘 | 模拟盘与历史回放共用同一套撮合代码；模拟盘边跑边把原始报文写进自己的原始层 | 模拟盘跑完后用它的原始层回放，逐笔比对成交、委托和结果哈希 |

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
| ETH 延迟超标来源 | 12-10 晚 ETH 延迟超过 1 秒的成交全部落在 8 个单独的分钟里：7 个分钟的成交笔数是平时的 2.4～24 倍，另一个是刚上线的第一分钟；没有对上断线或时钟偏差 | `scripts/latency_spikes.py` → `results/m9/latency_spikes.json`，design §10 |
| 7 天连续运行 | 进行中，从 2026-12-11 16:32 UTC 计起；结束后用同一脚本出统计 | — |
| G2 实时链路完整率 | 未测：第一个完整的实时交易日 2026-12-11 的官方归档预计 12-12 发布，届时每日作业自动对账 | `reports/daily/` |
| 每日对账耗时 | BTC-USDT 799,987 笔 4.5 秒（下载、暂存、逐笔比对、补齐、复核） | `ticktrace reconcile` → `results/m3/reconcile-archive-only-2026-12-08.jsonl` |
| 写入吞吐 | 完整导入一天归档（解压、CSV 解析、精确十进制转换、写入、批次日志）3,232,104 笔，中位数 150,292 行/秒；只计 ClickHouse 写入，中位数 901,639 行/秒（每批 10 万行） | `scripts/bench_ingest.py` → `results/m6/bench_ingest.json` |
| 质量规则（真实数据） | 23 条规则在 BTC-USDT 一天 799,987 笔上全部跑通，约 2.5 秒 | `ticktrace quality run` → `results/m3/quality-real-2026-12-08.txt` |
| 质量规则（注入异常） | 每条规则在 ClickHouse 上注入后，检出数和隔离行数都精确等于注入数；A 股端到端注入 7 类异常全部按数检出 | `tests/integration/test_quality_rules_ch.py`、`tests/integration/test_ashare_quality_e2e.py` |
| A 股复权 | 2020 年以来出现过的全部沪深 300 成分股（含已调出、已退市）493 只，801,821 行；自算前、后复权价与厂商复权价逐行比对，0 行不一致，最大相对误差 0 | `ticktrace ashare ingest --from-index hs300`、`ashare adjust` → `results/m7/ashare_backfill_hs300.json` |
| 证券主表与指数成分 | 9,069 只证券（含已退市 344 只）、13,162 天交易日历；沪深 300、中证 500、上证 50 各 281 个采样日的成分名单；入库检查发现中证 500 有 2 个采样日只有 499 只，记为不合格 | 同上 |
| 幸存者偏差 | 沪深 300 等权月度调仓，2020-01-02～2026-12-11：用每个调仓日当时的名单累计 21.3%（年化 2.8%），用今天的名单回看累计 175.2%（年化 15.7%），偏差年化 12.9 个百分点 | `scripts/survivorship.py` → `results/m7/survivorship.json` |
| 1 分钟 K 线 | 14 个交易对日，每天 1,440 根，笔数、成交量与逐笔成交全部一致 | `ticktrace derive candles` |
| G5 回测确定性 | 做市示例 12,883 个事件、722 笔成交，A 股均线示例 2,547 个事件、120 笔成交；两次运行结果哈希一致且等于回归基线 | `scripts/bt_determinism.py` → `results/m4/determinism.json`（CI 每次运行） |
| 回放速度 | 完整回放（订单簿重建 + 撮合 + 策略）中位数 37,375 事件/秒；写全量事件流时 8,760 事件/秒；A 股日线 158,192 事件/秒 | `scripts/bench_replay.py` → `results/m4/bench_replay.json` |
| G6 回放一致率 | 模拟盘实时运行 1 小时（75,821 条原始报文、8,728 笔委托），用它自己的原始层回放：成交 5,449/5,449 逐行一致，委托一致，结果哈希、事件流哈希相同；模拟盘收到的成交、订单簿与采集器原始层完全重合。断线重连后的一致性只有测试覆盖，没有实测 | `scripts/paper_consistency.py` → `results/m5/paper_consistency.json` |
| 查询服务 | 16 并发、30 秒：关缓存 292.9 请求/秒，P50 51.3 ms、P99 139.3 ms；开缓存 5,109 请求/秒，P50 2.9 ms、P99 8.2 ms；0 错误。分页拉取一天 503,256 笔，与库内 FINAL 结果逐行一致 | `scripts/bench_api.py` → `results/m7/bench_api.json` |
| 大模型只读工具 | 20 道题工具链全部通过（17 道查数、3 道越权全部拦截，覆盖 10 个工具），单次调用 P95 15.5 ms；接真实模型的端到端未测 | `scripts/eval_agent.py` → `results/m8/agent_tools.json` |
| 值班 Agent（qwen3.7-flash，开启思考，每题 3 次） | 范围内 7 道调优题严格判对 5/7、6/7、7/7，平均 85.7%、最差 71.4%，达到 75% / 62.5% 的目标；误报 0，注入指令 100% 拦截；每次排查平均 0.019 元、最贵 0.062 元、平均 79 秒。延迟告警的根因定位七轮都不稳，先写好的 5 道新题上改进也没有提升，已移出范围：遇到延迟告警或延迟问题由代码直接判为范围外，不调用模型。两组留出题在用过的题上重跑为 86.7% 和 100%，不能当作没见过的新题 | `scripts/eval_oncall.py` → `results/m9/oncall_eval.json`、`oncall_eval_holdout*_scoped.json`，design §15.7～§15.9 |
| 测试 | 549 个测试，覆盖率 93.3%；ruff、mypy strict 通过 | `make check` |

服务目标值在动手测量之前写在 [design §10](docs/design.md)。

## 架构

![系统架构](docs/img/architecture.png)

完整分层图见 [docs/architecture.html](docs/architecture.html)（源文件，可在浏览器里打开）。下面是数据流的文字版：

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
- **证券主表**（`ashare/master.py`、`ashare/pit.py`）：含已退市股票的主表和指数成分名单按双时态存储（数据所属日期 + 系统得知日期），按日期查当时在市的股票、当时有效的指数名单，回测不会用到当时还不知道的信息。
- **模拟盘**（`backtest/paper.py`）：接 OKX 实时行情，用回测的同一套撮合代码下模拟单，原始报文同时落盘，事后可原样回放比对。
- **查询服务**（`api/`）：FastAPI 只读服务，参数化 SQL、键集分页、只读账号与超时、并发上限、响应缓存；附 Python 客户端。
- **大模型工具**（`agent/`，`ticktrace mcp serve`）：13 个只读工具（成交、K 线、日线、股票池、指数名单、日报、质量结果、对账、告警、受限 SQL、主机睡眠记录等），以 MCP 方式提供；SQL 只允许单条只读查询。
- **值班 Agent**（`oncall/`）：告警或每日作业结束后自动排查，调用上面的只读工具和电源日志，输出结论、证据表和处理建议，不执行任何操作；有步数、token、费用、时间上限。延迟告警不在范围内，由人工处理。
- **调度**（`deploy/airflow/`）：Airflow 3.4.0，每天 10:00（UTC+8）处理前一天：对账 → 断档复核 → K 线，与 A 股主表 → 拉取 → 复权并行，然后质量检查 → 延迟分位数 → 日报 → 值班 Agent 排查。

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
# A 股证券主表、指数成分、日线与幸存者偏差实验
uv run ticktrace ashare master && uv run ticktrace ashare index
uv run ticktrace ashare ingest --from-index hs300 && uv run ticktrace ashare adjust
uv run python scripts/survivorship.py --index hs300 --start 2020-01-01

# 查询服务（127.0.0.1:18000/docs）与值班 Agent（需要环境变量 DASHSCOPE_API_KEY）
uv run ticktrace api serve
uv run ticktrace oncall run --day 2026-12-08
```

每个阶段的验收命令和预期输出见 [docs/progress.md](docs/progress.md)。

## 文档

- [docs/design.md](docs/design.md)：设计与数据契约，包括 M0 对数据源的实测核对（OKX 序号与校验字段、归档格式、baostock 复权因子）
- [docs/plan.md](docs/plan.md)：里程碑
- [docs/progress.md](docs/progress.md)、[progress-m3a.md](docs/progress-m3a.md)、[progress-m4.md](docs/progress-m4.md)、[progress-m5.md](docs/progress-m5.md)、[progress-api.md](docs/progress-api.md)、[progress-agent.md](docs/progress-agent.md)、[progress-oncall.md](docs/progress-oncall.md)：每个阶段做了什么、偏离设计的地方和原因、实测结果
- [docs/agent.md](docs/agent.md)、[docs/oncall.md](docs/oncall.md)：大模型只读工具和值班 Agent 的用法；[docs/agent-research.md](docs/agent-research.md)：动手前对开源 Agent 架构的调研
- [reports/daily/](reports/daily/)：每日对账与质量报告

## 参考

以下项目只用于设计参考，没有作为依赖，也没有复制代码：

- [cryptofeed](https://github.com/bmoscon/cryptofeed)：交易所连接与写入后端的组织方式
- [qlib](https://github.com/microsoft/qlib) 的 `check_data_health`：数据健康检查的规则划分
- [hftbacktest](https://github.com/nkaz001/hftbacktest)：排队位置模型（风险厌恶排队假设）
- [rqalpha](https://github.com/ricequant/rqalpha) 的 simulation mod：A 股撮合规则（涨跌停、成交量占比）
- [vn.py](https://github.com/vnpy/vnpy) 的事件引擎：事件驱动循环的结构
- [NautilusTrader](https://github.com/nautechsystems/nautilus_trader)：回测与实盘共用撮合代码的架构
