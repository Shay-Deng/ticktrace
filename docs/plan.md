# 实施计划

一次推进一个里程碑。每个里程碑结束时必须满足：`make check`（ruff、mypy strict、pytest 加覆盖率）通过；`docs/progress.md` 已更新；验收命令和预期输出已写明；已提交。

## 并行安排

M0 定下契约（本文件、`docs/design.md`、表结构、`ticktrace.core` 中的数据类型）以后，拆成三条线并行：

| 线 | 内容 | 依赖 | 工作位置 |
|---|---|---|---|
| 主线 | M1 → M2 → 启动 7 天挂机 → M3 中的对账和调度 → M5 → M6 | 全部 | 主目录 `main` 分支 |
| 回测线 | M4 全部（事件循环、加密货币撮合、A 股撮合、性质测试、确定性、回归哈希） | 只依赖 `ticktrace.core` 和 `book/l2.py` 的接口；用固定的小数据集，不连数据库 | 独立 worktree 分支 |
| A 股与质量线 | M3 中的 A 股入库和复权、质量规则引擎、隔离表、结果表 | 依赖 `store/schema` 和 `store/clickhouse.py`；使用自己的 ClickHouse 端口 | 独立 worktree 分支 |

各分支由用户确认后合并回 `main`。

## 里程碑

### M0 设计与骨架
- `docs/design.md`、`docs/plan.md`、`docs/progress.md`
- uv 项目、`src/ticktrace` 包骨架、`ticktrace` 命令行入口
- ruff、mypy strict、pytest 配置；GitHub Actions CI 工作流（本地也能用 `make check` 运行）
- `deploy/docker-compose.yml`：ClickHouse、Prometheus、Grafana（Airflow 在 M3 加入）
- 表结构 SQL 和迁移命令
- 验收：`make check` 通过；`docker compose up -d clickhouse` 后执行 `uv run ticktrace db migrate`，列出建好的表

### M1 原始层、历史回补、幂等入库（G1、G4）
- `raw/`：分段写入、轮转封存、清单、校验、读取（带偏移）
- `sources/okx/archive.py`：下载归档，写入原始层
- `pipeline/load_archive.py`：流式解析、确定性批次号、写入 `trades`
- `pipeline/rebuild.py`：从原始层重建标准层
- 校验和工具：`store/checksums.py`
- 脚本：`scripts/verify_idempotency.py`（导入 3 次）、`scripts/verify_rebuild.py`
- 验收：两个脚本输出 `PASS`，结果写入 `results/m1/`

### M2 实时采集、断档、订单簿（G2、G3）
- `sources/okx/ws.py`：连接、订阅、保活、重连
- `pipeline/collector.py`：先写原始层、Q1、处理协程、Q2 攒批写入、队列满的策略、重放日志
- `pipeline/gaps.py`：在线和离线断档检测，原始层重放和 REST 回补
- `book/l2.py` 和 `book/verify.py`：重建、seqId 链、books5 和 REST 比对、重同步
- 时钟偏差采样
- 验收：采集运行 10 分钟后，执行断档扫描和订单簿检查汇总，输出写入 `results/m2/`
- **M2 完成后立即启动 7 天连续运行**，并请用户决定防休眠方式

### M3 质量、对账、调度、A 股
- `quality/`：YAML 规则、SQL 规则、流式规则、隔离表、结果表
- `pipeline/reconcile.py`：对账和日报
- `ashare/`：baostock 拉取、复权计算、与厂商复权价交叉验证
- `airflow/dags/ticktrace_daily.py` 和 Compose 中的 Airflow 服务
- 验收：手动触发 DAG 一次，全部任务成功；对账报告生成

### M4 回测引擎（G5）
- `backtest/`：事件、事件循环、Feed、`Matcher`（加密货币）、`DailyMatcher`（A 股）、账户、策略接口、记录器、留档
- 示例策略：加密货币挂单做市示例、A 股均线示例
- hypothesis 性质测试；固定小数据集回归哈希；CI 中执行确定性检查
- 验收：`scripts/bt_determinism.py` 输出两次哈希相同；回归测试通过

### M5 实时模拟盘（G6）
- `ticktrace paper`：使用实时 Feed 和同一套 Engine
- `scripts/replay_consistency.py`：一致率
- 验收：模拟盘运行至少 1 小时后回放，一致率写入 `results/m5/`

### M6 监控、故障注入、基准、README
- Grafana 看板和告警规则、导出器
- `scripts/fault/*.py`：四类故障
- `scripts/bench_*.py`：写入吞吐、回放速度
- README：指标表（每个数字标明出处的脚本和运行）、设计参考
- 验收：全部脚本的结果文件都在 `results/` 中
