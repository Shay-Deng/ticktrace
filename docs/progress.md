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
