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
