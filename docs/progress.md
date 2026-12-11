# 进度记录

## M0 设计与骨架（2026-12-10）

### 做了什么
- 核实三件事（脚本在 `scripts/probes/`，结论在 design §2）：
  1. OKX WebSocket：`trades-all` 的 tradeId 严格连续；`books` 有 seqId/prevSeqId，但**校验值已被官方废弃且恒为 0**。改用 books5 和 REST 快照按相同 seqId 比对（实测 547/547 和 23/23 一致）。
  2. 对账数据：OKX 官方逐笔日归档（按 UTC+8 切日）和 REST `history-trades`（近 3 个月）。与实时源同属 OKX，可以逐笔对账。
  3. baostock 0.9.4 可匿名拉取不复权日线、厂商前后复权价、复权因子；已核对因子乘法规则。
- 写设计文档、计划、本文件；仓库骨架；CI；Docker Compose；表结构。

### 和任务原始表述的偏离
| 偏离 | 原因 |
|---|---|
| 订单簿“与交易所校验值比对”改为“与交易所独立全量快照（books5、REST）按 seqId 比对” | OKX 已废弃 checksum（恒为 0），继续使用没有意义 |
| 不使用币安归档 | 和实时源不是同一家，不能对账；OKX 自己有归档 |
| ClickHouse 写入用同步客户端加 `asyncio.to_thread` | `clickhouse-connect` 的异步客户端需要额外安装 aiohttp，而写入本来就是攒批后低频调用 |
| 交易日按 UTC+8 切分 | 与 OKX 归档切分一致，否则无法逐日对账 |

### 自定的待决定项
- 订单簿只采集 BTC-USDT；成交采集 BTC-USDT 和 ETH-USDT。等磁盘占用实测后再决定是否扩展。
- Airflow 使用 LocalExecutor（官方 compose 默认是 Celery）；M3 实现时以实际运行结果为准。

### 验收命令与预期输出
```bash
make check                                              # ruff、mypy strict、pytest：35 passed，覆盖率 ≥ 80%
docker compose -f deploy/docker-compose.yml up -d --wait clickhouse
uv run ticktrace db migrate                             # 第一次：applied: 001_market.sql … 005_ashare.sql，列出 18 张表
uv run ticktrace db migrate                             # 第二次：applied: (无新迁移)
uv run pytest -m integration                            # 1 passed
```
实测（2026-12-10）：以上全部符合预期。另外，本机 9000 端口被其他程序占用，Compose 只映射 HTTP 8123 端口，并且只绑定 127.0.0.1。

### 磁盘占用
- 尚未产生数据。Docker 镜像：clickhouse-server:25.8 约 0.98 GB，另外拉取了 airflow:3.4.0-python3.12、prometheus:v3.5.0、grafana:12.2.0。

## M1 原始层、历史回补、幂等入库（2026-12-10）

### 做了什么
- `raw/store.py`：分段追加写、按时间或大小轮转、封存（gzip → fsync → sha256 → 清单 → 只读）、崩溃恢复（截掉半行、处理“已压缩未登记”）、按偏移读取、原文件（zip）入原始层、全量复核（哈希、只读、缺失、未登记）。
- `sources/okx/archive.py`：下载日归档（404 视为未发布）、zip 完整性检查、按字节偏移流式读取 CSV、按偏移回读单行。
- `pipeline/load_archive.py`：10 万行一批，批次号由（原始文件，起止偏移）决定；批次日志跳过已提交批次；行级 ReplacingMergeTree 兜底；解析失败和精度问题进隔离表。
- `store/checksums.py`：内容校验和与血缘校验和（`sumWithOverflow(cityHash64(...))`，与行顺序无关，重复不会互相抵消）。
- `pipeline/rebuild.py`：删除某交易对某交易日 → 从原始层重建 → 随机抽样逐行回指原始层比对。
- 命令：`ticktrace backfill archive`、`ticktrace raw verify`、`ticktrace checksum trades`。
- 脚本：`scripts/verify_idempotency.py`（G1）、`scripts/verify_rebuild.py`（G4）。

### 实测结果（数字都来自 `results/m1/` 中的文件）
| 项目 | 结果 | 出处 |
|---|---|---|
| G1：同一天导入 3 次（第 2、3 次绕过批次日志强制物理重写） | `FINAL` 后行数 799,987、内容和血缘校验和 3 次完全一致；物理行数一度达到 1,599,974，`OPTIMIZE FINAL` 后回到 799,987；第 4 次走正常路径时 8 个批次全部跳过 | `results/m1/idempotency-BTC-USDT-2026-12-08.json` |
| G4：删除后从原始层重建 | 内容校验和、血缘校验和一致；随机抽样 5,000 行回指原始层，5,000/5,000 一致；原始层复核通过 | `results/m1/rebuild-BTC-USDT-2026-12-08.json` |
| 一周回补 | BTC-USDT、ETH-USDT 各 7 天（2026-12-02～12-08），共 14,469,193 行；每天 tradeId 首尾差 + 1 都等于行数（无断档） | `results/m1/backfill-week.jsonl`；`ticktrace checksum trades` |
| 归档中的浮点残留 | 14 天共 2,093 行被规范化（BTC-USDT 12-08 当天 64 行，占 0.008%），全部写入隔离表 warn 级记录 | 同上 |

### 和设计的偏离及原因
| 偏离 | 原因 |
|---|---|
| 新增 `float_artifact` 规范化规则（design §2.2） | 实测官方归档存在浮点序列化残留；直接隔离会让每天的完整率低于 100%，而这些值能无歧义地恢复 |
| 删除某交易对某日数据使用 `DELETE FROM ... WHERE`，而不是 `DROP PARTITION` | 分区按交易日划分且包含所有交易对，DROP PARTITION 会误删其他交易对 |
| 测试默认包含 ClickHouse 集成测试；CI 合并为一个带 ClickHouse 服务的作业 | 覆盖率要把数据库相关代码算进去，否则单元测试覆盖率会掩盖未测的写库逻辑 |

### 验收命令与预期输出
```bash
make up && make check                                                   # 52 passed，覆盖率 88%
uv run ticktrace backfill archive --inst BTC-USDT ETH-USDT --start 2026-12-02 --end 2026-12-08
uv run python scripts/verify_idempotency.py --inst BTC-USDT --day 2026-12-08 --times 3   # 末行 PASS
uv run python scripts/verify_rebuild.py --inst BTC-USDT --day 2026-12-08 --sample 5000   # 末行 PASS
uv run ticktrace raw verify                                             # "ok": true
```

### 磁盘占用（2026-12-10）
- 原始层 `data/raw`：126 MB（14 个归档 zip）。
- ClickHouse `trades`：245 MiB（14,474,687 物理行，含尚未合并的验证残留）。

## M2 实时采集、断档检测与回补、订单簿重建与校验（2026-12-10）

### 做了什么
- `sources/okx/ws.py`：连接、订阅、空闲 20 秒发 ping、10 秒无 pong 重连、0.5～30 秒指数退避加抖动、恢复时间统计、故障注入开关。
- `pipeline/collector.py`：先写原始层再入队；Q1 满时丢弃内存消息并写重放日志；处理协程负责解析、断档检测、订单簿重建、books5 和 REST 参照校验、重同步（同一交易对限频 3 秒）；8 张表各自攒批写入；原始段每 15 分钟封存；时钟偏差采样；平滑退出（排空队列、写完批次、封存原始段）。
- `store/batcher.py`：按 5,000 行或 1 秒出批；失败后指数退避重试；积压超过 200 批时丢弃最旧批次，并把它的原始层位置写入重放日志；退出时写不进去的批次同样写入重放日志。
- `pipeline/gaps.py`：在线断档检测、离线窗口函数扫描、回补（重放日志 → 查库确认 → REST 按 tradeId 分页）。
- `book/verify.py`：保存最近 600 个 seqId 的前 50 档，按 seqId 与参照快照比对。
- `pipeline/journal.py`：重放日志（崩溃时中断的处理可以续做）。
- 命令：`ticktrace collect`、`ticktrace gaps scan|fill`；脚本 `scripts/collector_report.py`；`Dockerfile` 和 Compose `collector` 服务。
- 测试：组件单测（攒批、重放日志、断档、REST 分页、参照校验），以及本地仿交易所端到端集成测试（断档补齐、断线重连、books5 错误触发重同步、原始层复核）。

### 实测结果
| 项目 | 结果 | 出处 |
|---|---|---|
| 断线故障注入（真实 OKX，成交和订单簿连接各断一次） | 两次都在 1.33 秒内恢复；断线期间缺失的成交（BTC 3 笔、ETH 2 笔）由 REST 补齐；订单簿重连后按 `reconnect` 重同步 1 次 | `results/m2/smoke-kill-ws-report.json` |
| 重启补齐 | 两次运行之间停机约 3 分钟，重启后检测到断档 BTC 472 笔、ETH 178 笔，全部由 REST 补齐，最长耗时 6.7 秒 | 同上 |
| 订单簿参照校验（约 2 分钟） | books5 前 5 档 529/529 一致；REST 前 50 档 1/1 一致 | 同上 |
| 采集延迟（约 2 分钟，BTC-USDT 527 笔） | 原始 P50 86.6 ms、P99 367 ms；时钟偏差 +6.7 ms（往返 198 ms），校正后 P50 93 ms、P99 374 ms | 同上 |
| 单元和集成测试 | 65 passed，覆盖率 86% | `make check` |

以上是几分钟的冒烟数据，只说明链路正确；正式指标以 7 天连续运行的统计为准。

### 和设计的偏离及原因
| 偏离 | 原因 |
|---|---|
| REST 参照比对 50 档，不是 400 档（design §6.3） | 每个 seqId 都要保存一份本地前 N 档，400 档的开销是 50 档的 8 倍 |
| books5 不写入 `book_deltas` | 与 books 快照的唯一键冲突；原始层已完整保存 |
| 重启后只在线补齐最近 2 天内的断档 | 更长的停机由每日归档回补和对账覆盖 |
| 测试改用独立库 `ticktrace_test` | 首次运行集成测试时，仿交易所的假时钟数据写进了正式库的 `clock_offsets`（已删除）；连续运行期间必须隔离 |

### 自定的待决定项
- Q1 上限 50,000 条、积压上限 200 批：按 BTC 订单簿峰值约 10 条/秒估算，相当于 80 分钟以上的缓冲。是否需要调整，等 7 天运行后看队列深度峰值再定。
- 处理入口的乱序、重复、丢弃注入放到 M6 和故障注入一起做。

### 验收命令与预期输出
```bash
make up && make check                                   # 65 passed，覆盖率 ≥ 80%
uv run ticktrace collect --duration 100 --summary results/m2/smoke-kill-ws.json &
sleep 30; echo '{"kill_ws": "business"}' > data/state/fault.json   # 日志出现 disconnect fault_injected、recovered，随后“断档 … 回补 filled”
uv run python scripts/collector_report.py --since <开始 UTC> --until <结束 UTC> --out results/m2/report.json
```

### 磁盘占用估算（按冒烟运行实测推算）
- 原始层：订单簿约 2.3 KB/s（约 200 MB/天），成交约 0.13 KB/s（约 11 MB/天）。
- ClickHouse `book_deltas`：约 3.5 KB/s（约 300 MB/天）。7 天合计约 3.5 GB。

## M3 主线部分：每日对账、日报、1 分钟 K 线、Airflow（2026-12-10）

M3 的另一半（A 股日线与复权、质量规则引擎、隔离表、延迟日表）在并行分支 `claude/m3-ashare-quality-c3daa8` 上开发，合入后在这里补记。

### 做了什么
- `pipeline/reconcile.py`、`ticktrace reconcile`（design §7.4）：归档写入暂存表 `archive_stage`，与实时链路逐笔比对，算出三个完整率（仅 ws、ws+REST、最终），记录缺失区间、多余、字段不一致；然后用归档补齐，再复核。结果写入 `reconcile_daily`。新增迁移 `010_reconcile.sql`，编号跳过 006～009，留给并行分支。
- `ops/daily_report.py`、`ticktrace report daily`：生成 `reports/daily/{D}.md` 和同名 `.json`，内容包括对账、当日成交来源、断档与回补、订单簿校验、延迟分位数、连接事件、质量检查。采集窗口统计移到 `ops/window_stats.py`，冒烟报告脚本和日报共用。
- `pipeline/derive.py`、`ticktrace derive candles`（design §5.3）：按交易日重算 1 分钟 K 线，并核对 K 线里的笔数、成交量与逐笔成交一致。
- Airflow 3.4.0（design §6.6）：
  - 自建镜像 `deploy/airflow/Dockerfile`；Compose 的 `airflow` profile 包含 postgres、init、api-server、scheduler、dag-processor。
  - DAG `deploy/airflow/dags/ticktrace_daily.py`：resolve_day → reconcile → gaps_scan → candles → daily_report。
  - `make airflow-up` 和 `make airflow-down`。
- 测试：对账 3 个集成测试（缺口、价格不一致和补齐；全部吻合且可重跑；多一笔判不通过），日报 1 个集成测试加 2 个单元测试，K 线 1 个集成测试。

### 实测结果
| 项目 | 结果 | 出处 |
|---|---|---|
| 对账（2026-12-08，只有归档、没有实时数据的一天，验证整条路径） | BTC-USDT 799,987 笔，用时 4.5 秒；ETH-USDT 346,911 笔，用时 1.9 秒。最终完整率 1.0，条数、成交量、首尾 tradeId 全部一致，判定通过。实时链路完整率为 0，因为当天采集器还没有启动 | `results/m3/reconcile-archive-only-2026-12-08.jsonl` |
| 1 分钟 K 线（BTC-USDT、ETH-USDT，2026-12-02～08） | 14 个交易对日，每天 1,440 根；K 线笔数、成交量与逐笔成交全部一致 | 命令 `uv run ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-02 --end 2026-12-08` |
| Airflow 手动运行 `ticktrace_daily`（day=2026-12-08） | 5 个任务全部成功，整次运行 12 秒 | `reports/daily/2026-12-08.md`（由这次运行生成） |
| 单元和集成测试 | 72 passed，覆盖率 85% | `make check` |

实时链路的完整率（仅 ws、ws+REST）要等归档发布后才能算。第一个有实时数据的交易日是 2026-12-11（UTC+8），归档预计 12-12 发布，由每日作业自动对账。这一天开头缺了 00:00～01:55（UTC+8），因为采集器在 01:58 才启动。

### 和设计的偏离及原因
| 偏离 | 原因 |
|---|---|
| DAG 没有单独的 load_archive、optimize 任务，都并入 reconcile | 对账要先量实时链路，再用归档补齐，放在一个任务里才能保证这个顺序 |
| Airflow 镜像把项目装进独立虚拟环境，而不是挂载源码后 `pip install -e` | 避免与 Airflow 自身依赖冲突；镜像内容与构建时的代码版本一一对应 |
| `reconcile_daily` 没有加“阶段”列，三个口径记在同一行 | 一次对账一行，日报查询最简单 |
| 质量检查、延迟日表、A 股任务暂未进入 DAG | 这些命令在并行分支上，合入后再加 |

### 自定的待决定项
- `archive_stage` 不清理旧数据，目前约 29 MiB。可以考虑加 30 天的 TTL。
- 采集容器运行期间，会写原始层的命令（下载归档、REST 补档）不要在宿主机上执行。原因：实测 flock 在容器之间有效，在容器与宿主机之间无效（design §6.6）。
- Airflow 界面在 127.0.0.1:18080，用户名 admin，密码由 SimpleAuthManager 生成在 `deploy/airflow/state/passwords.json`（不入库）。

### 验收命令与预期输出
```bash
make up && make check                                    # 72 passed，覆盖率 ≥ 80%
uv run ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-08   # 两行 JSON，"completeness": 1.0, "passed": true
uv run ticktrace derive candles --inst BTC-USDT --start 2026-12-08       # "candles": 1440, "consistent": true
make airflow-up                                          # api-server、scheduler、dag-processor 全部 healthy 或 Up
docker compose -f deploy/docker-compose.yml --profile airflow exec airflow-scheduler \
  airflow dags trigger ticktrace_daily --conf '{"day": "2026-12-08"}'
docker compose -f deploy/docker-compose.yml --profile airflow exec airflow-scheduler \
  airflow dags list-runs ticktrace_daily                 # 状态 success，reports/daily/2026-12-08.md 被重新生成
```

### 磁盘占用（2026-12-10 20:30 UTC）
- 原始层 `data/raw` 共 163 MB：归档 126 MB，ws 37 MB（采集器启动约 2.5 小时）。
- ClickHouse：`trades` 247 MiB（1,453 万行），`book_deltas` 30 MiB，`archive_stage` 29 MiB，其余各表都不到 2 MiB。
- Airflow 镜像 3.2 GB，是官方镜像本身的大小。

## 并行分支合入（2026-12-10）

两个并行分支已合入 `main`，各自的详细记录保留在原文件：
- M3 的 A 股与质量部分：`docs/progress-m3a.md`（分支 `claude/m3-ashare-quality-c3daa8`）
- M4 回测与撮合：`docs/progress-m4.md`（分支 `claude/m4-backtest-a92088`）

### 合入方式
- 先在临时工作副本里依次合并两个分支，解决冲突，跑完全部检查，再把 `main` 快进过去。
- 冲突有 4 处：`cli.py` 两次，现在注册全部 4 组命令；`tests/test_schema.py`，采用分支的规则（之后的迁移只能建新表，或用 `ADD COLUMN IF NOT EXISTS` 加列）；CI 保留主线的单个作业，最后加上回测确定性检查。
- 合入后：251 passed，覆盖率 91.8%；`scripts/bt_determinism.py` 输出 PASS，结果哈希与 M4 分支的基线一致。迁移 006 已应用到正式库。

### 合入后在真实数据上发现并修复的问题
两个分支只用合成数据测试过。在主线回补的真实数据（BTC-USDT 2026-12-08，799,987 笔）上首次运行质量规则时，暴露了两个问题：
| 问题 | 修复 |
|---|---|
| 违规行回表时一次带最多 10,000 个键，超出 ClickHouse HTTP 表单字段的长度上限，规则直接报错 | 按 500 个键分块查询；新增 1,500 行违规的回归测试 |
| `adj_mismatch` 在范围内没有 A 股数据时，`max()` 返回 NULL，`float(None)` 报错 | 记为 None |
| `trades_volume_jump` 阈值 500 倍中位数低于 P99，一天检出 20,443 笔（2.6%） | 按实测分布改为 10,000 倍：BTC 检出 238 笔（0.03%），ETH 141 笔（0.04%）；依据写在 `config/quality.yaml` |

修复后，23 条规则在真实数据上全部跑通，BTC 一天约 2.5 秒。输出保存在 `results/m3/quality-real-2026-12-08.txt`。

### 合入后还要做的整合
- `ashare/rawlog.py` 换成主线的 `raw/store.py`（两边的记录编码、清单字段相同）。
- 质量演示脚本里临时的 OKX 归档导入，换成主线的 `backfill archive`。
- 质量检查、延迟日表、A 股任务加进 `ticktrace_daily` DAG，并重建 Airflow 镜像。
- 在正式库里导入 A 股数据（`ticktrace ashare ingest`）。

## M6 部分：监控、写入基准、README（2026-12-10）

为了尽快对外展示，M6 先做了监控、写入基准和 README；故障注入的其余几项和 M5 放到后面。

### 做了什么
- Grafana 仪表盘 `deploy/grafana/dashboards/ticktrace-collector.json`，共 20 个面板：连接、吞吐、延迟分位数、断档与回补、订单簿校验与重同步、ClickHouse 写入与积压、原始层写入。数据源和仪表盘都由 provisioning 自动加载。截图在 `docs/img/grafana-collector.jpg`。
- Prometheus 告警规则 `deploy/prometheus/rules/ticktrace.yml`，共 10 条，阈值对应 design §10；已用 `promtool check config` 校验，加载后全部健康。
- `scripts/bench_ingest.py`：写入吞吐基准，在独立的库 `ticktrace_bench` 里运行。
- 每日 DAG 加入 A 股拉取与复权、质量规则、延迟分位数。Airflow 镜像带上 `config/`，任务在 `/opt/ticktrace` 下执行。
- README：六条保证、实测指标表（每个数字注明脚本和结果文件）、架构、运行方式、设计参考。
- 结果文件里的脚本路径改为相对仓库根目录。

### 实测结果
| 项目 | 结果 | 出处 |
|---|---|---|
| 写入吞吐 | 完整导入 BTC-USDT 2026-12-05 归档 3,232,104 笔，中位数 150,292 行/秒；只计 ClickHouse 写入，中位数 901,639 行/秒 | `results/m6/bench_ingest.json` |
| 连续运行前 4.7 小时 | books5 比对 135,230/135,230 一致；自然断线 1 次，1.76 秒恢复；校正后延迟 P99 BTC 648 ms、ETH 1,214 ms | `results/m6/longrun-day1.json` |
| 每日 DAG 完整运行（day=2026-12-08） | 9 个任务全部成功；首次 A 股全量拉取约 4 分钟，正式库入库 10 只股票 16,820 行 | Airflow 运行 `manual-2026-12-08-b` |

### 发现的问题
- ETH-USDT 的采集延迟 P99 为 1,214 ms，没有达到 §10 的 1,000 ms 目标；BTC 为 648 ms。原因还没有查，可能与 ETH 推送更稀疏、本机网络或 OKX 服务端有关。如实写进 README，不调整目标。

### 还没做
- M5：模拟盘与回放一致性（G6）。
- 故障注入：杀采集进程、停 ClickHouse、在处理入口注入乱序、重复、丢弃（断线注入已在 M2 完成）。
- 7 天连续运行的完整统计，以及第一份实时链路对账（12-11 的归档预计 12-12 发布）。

### 验收命令与预期输出
```bash
docker run --rm --entrypoint promtool -v "$PWD/deploy/prometheus:/etc/prometheus:ro" prom/prometheus:v3.5.0 \
  check config /etc/prometheus/prometheus.yml           # SUCCESS: 10 rules found
docker compose -f deploy/docker-compose.yml --profile monitoring up -d prometheus grafana
curl -s "http://127.0.0.1:13000/api/search?query=TickTrace"   # 返回 uid 为 ticktrace-collector 的仪表盘
uv run python scripts/bench_ingest.py --repeat 3        # 两行吞吐结果，写入 results/m6/bench_ingest.json
uv run python scripts/collector_report.py --since 2026-12-10T17:58:00 --out results/m6/longrun-day1.json
```

## 证券主表、并行分支合入、值班 Agent（2026-12-11）

### 做了什么
- 证券主表与时点正确的股票池（design §6.7）：`ticktrace ashare master`、`ashare index`、`ashare universe`；正式库完成全量回补，再按"2020 年以来出现过的全部沪深 300 成分股"拉取日线并复权。
- 幸存者偏差与前视偏差实验 `scripts/survivorship.py`。
- 合入 `claude/m5-paper`（模拟盘，G6）、`claude/oncall-agent`（值班 Agent）、`claude/oncall-tune`（值班 Agent 调优）。每次合入只有 `cli.py` 命令注册处冲突，手工保留全部注册。
- 结果文件的命令行参数不再记录本机路径（`results.py` 的 `_clean_arg`）。

### 实测结果
| 项目 | 结果 | 出处 |
|---|---|---|
| 证券主表 | 9,069 只证券（在市股票 5,224、已退市 344），交易日历 13,162 天；入库检查 0 不合格 | `results/m7/ashare_backfill_hs300.json` 的 `master` |
| 指数成分 | 1,092 次查询，沪深 300、中证 500、上证 50 各 281 个采样日；中证 500 有 2 个采样日只有 499 只（2021-09-13、09-27），按规则记为不合格，没有补造 | 同上 `index` |
| 日线回补 | 493 只股票、785,001 行日线、9,180 行复权因子，1,972 次请求 0 失败，耗时 15,704 秒（baostock 每次约 8 秒，同一 IP 只能开一个会话） | 同上 `ingest` |
| 复权 | 801,821 行，自算前、后复权价与厂商复权价逐行比对 0 行不一致；1,239 行没有可用的复权因子 | 同上 `adjust` |
| 幸存者偏差 | 2020-01-02～2026-12-11，等权月度调仓：时点正确名单累计 21.3%（年化 2.8%），今日名单回看累计 175.2%（年化 15.7%），偏差年化 12.9 个百分点；起点时在市的 3,761 只股票中 224 只已退市 | `results/m7/survivorship.json` |

### 和设计的偏离及原因
- 日线回补开始时预计约 2 小时，实际 4.4 小时：baostock 单次查询从约 1 秒变成 7～8 秒，同一 IP 开第二个会话会卡住，不能并行。东方财富作为第二个数据源在单独分支评估，尚未合入（design §6.8）。

### 运行记录
- 2026-12-10 晚到 12-11 上午，主机合盖睡眠导致实时采集中断约 14.7 小时；7 天连续运行从 2026-12-11 16:32 UTC 重新计起。

### 验收命令与预期输出
```bash
uv run ticktrace ashare master && uv run ticktrace ashare index
uv run ticktrace ashare ingest --from-index hs300       # 写原始层的命令在采集容器运行期间要放进容器里执行
uv run ticktrace ashare adjust                          # mismatch_qfq、mismatch_hfq 都是 0
uv run python scripts/survivorship.py --index hs300 --start 2020-01-01   # 写入 results/m7/survivorship.json
```
