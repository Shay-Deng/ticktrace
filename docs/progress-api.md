# 进度记录：只读数据查询服务与 Python 客户端（design §13）

分支 `claude/data-api`，从 `main`（改写后的历史）切出，只提交在本分支，未推送、未合并。日期 2026-12-11。

## 做了什么

| 部分 | 位置 | design |
|---|---|---|
| FastAPI 只读服务：7 个端点、OpenAPI 文档（`/docs`、`/openapi.json`） | `src/ticktrace/api/app.py`、`models.py` | §13.1 |
| 各端点 SQL（全部服务端参数化）、键集分页、行格式（Decimal 以字符串输出） | `src/ticktrace/api/queries.py`、`cursor.py` | §13.1、§13.2 |
| 统一错误响应与错误码；ClickHouse 错误映射（159 → 504，连接失败 → 503） | `src/ticktrace/api/errors.py` | §13.3 |
| 只读访问：每个查询 `readonly=2`、`max_execution_time`、`max_memory_usage`；信号量限制并发查询数 | `src/ticktrace/api/db.py`、`settings.py` | §13.4 |
| LRU + TTL 响应缓存，同键请求合并；`Server-Timing` 响应头 | `src/ticktrace/api/cache.py`、`app.py` | §13.5 |
| Python 客户端：自动翻页、503/504 与连接错误退避重试、`decimal_fields()` | `src/ticktrace/client.py` | §13 |
| 命令行 `ticktrace api serve [--host] [--port 18000] [--workers] [--no-access-log]` | `src/ticktrace/api/commands.py`，`cli.py` 注册一行 | §13 |
| docker compose 的 `api` 服务：单独 profile `api`、单独镜像名 `ticktrace-api`、端口 `127.0.0.1:18000`、健康检查 | `deploy/docker-compose.yml` | §13 |
| 压测脚本 | `scripts/bench_api.py` → `results/m7/bench_api.json` | §13.6 |
| 单元测试 42 个、ClickHouse 集成测试 9 个 | `tests/test_api.py`、`tests/test_api_db_client.py`、`tests/integration/test_api_ch.py` | §13 |

### 端点

| 端点 | 说明 |
|---|---|
| `GET /health` | 服务与 ClickHouse 状态（版本、往返耗时）、缓存命中数；ClickHouse 不可用时 503 |
| `GET /v1/catalog` | 有哪些交易对（成交首末时间、K 线首末时间与根数）和 A 股代码（首末交易日、行数） |
| `GET /v1/candles` | `candles_1m FINAL`，`inst_id`、`start`、`end`（≤ 31 天），按 `ts` 翻页，每页 ≤ 10,000 |
| `GET /v1/trades` | `trades FINAL`，`inst_id`、`start`、`end`（≤ 7 天），按 `trade_id` 翻页，每页 ≤ 5,000；`lineage=true` 附带来源列 |
| `GET /v1/ashare/daily` | `ashare_daily FINAL`，`adjust=none|qfq|hfq`（后两者左连 `ashare_daily_adj FINAL`，缺复权为 null），每页 ≤ 5,000 |
| `GET /v1/quality/results` | `dq_results`，按 `target`、`rule`、`passed`、时间（≤ 31 天）过滤，最新在前，每页 ≤ 1,000 |
| `GET /v1/reconcile/daily` | `reconcile_daily FINAL`，按日期（≤ 366 天）、交易对、`passed` 过滤，每页 ≤ 1,000 |

研究员用法示例：

```python
from ticktrace.client import TickTraceClient, decimal_fields

with TickTraceClient("http://127.0.0.1:18000") as tt:
    trades = list(tt.trades("BTC-USDT", "2026-12-08T00:00:00Z", "2026-12-09T00:00:00Z", page_size=5000))
    bars = [
        decimal_fields(b, ("open", "high", "low", "close"))
        for b in tt.ashare_daily("sh.601012", "2021-01-01", "2021-12-31", adjust="qfq")
    ]
    failed = list(tt.quality_results(passed=False))
```

## 偏离及原因

| 偏离 | 原因 |
|---|---|
| 只读靠每个请求的 `readonly=2`，没有另建 ClickHouse 只读用户 | 不改正式库的用户配置（连续采集在跑）。集成测试确认建表、写入都被拒绝（错误 164）。生产部署可以再加只读用户，两层都生效（design §13.4） |
| 压测客户端用 4 个进程分摊 16 个并发，而不是 §13.6 原文的单进程 | 第一、二次实测证明单个 Python 压测进程本身是瓶颈（见下）。目标值没改 |
| 缓存加了同键请求合并 | 第一次压测后为排除“条目同时到期、并发重复查询”而加；实测只合并了很少的请求，不是延迟的主因，但能避免对 ClickHouse 的重复查询，保留 |
| 新依赖：`fastapi` 0.167.0、`uvicorn` 0.56.0（任务允许）；没有加其他依赖 | 客户端用已有的 `httpx`，压测用 `httpx` + 标准库 |

## 自定的待决定项

- 每页上限、区间上限（§13.1 表）是按“单次响应几百 KB、查询几十毫秒”定的，未按研究员实际用法调过。
- Decimal 以字符串输出、`trade_id` 以 JSON 数字输出（OKX 的 tradeId 远小于 2^53）。
- 缓存 TTL 5 秒、512 条、单条 4 MiB；同时执行的 ClickHouse 查询上限 8、排队 2 秒。都可用环境变量改（`TICKTRACE_API_*`）。
- compose 的 api 服务默认 2 个 uvicorn 工作进程（`TICKTRACE_API_WORKERS`）；压测按 §13.6 用 1 个。
- 股票池、证券主表相关端点未做，等主会话的 `security_master_hist`、`index_members`、`trade_calendar` 合并后补。

## 验收命令

```bash
# 单元测试 + 集成测试（集成测试用测试库 ticktrace_test；本线用自己的 ClickHouse 18123，避免压正式实例）
TICKTRACE_CH_PORT=18123 make check
# 压测：默认只读访问正在采集的 127.0.0.1:8123/ticktrace
uv run python scripts/bench_api.py
# 本地起服务，文档在 http://127.0.0.1:18000/docs
uv run ticktrace api serve
# 容器方式（单独 profile 和镜像名，不影响正在运行的采集器）
docker compose -f deploy/docker-compose.yml --profile api up -d --build --wait api
```

## 实测结果

### make check

`TICKTRACE_CH_PORT=18123 make check`：ruff、ruff format、mypy strict（125 个源文件）通过；pytest 302 passed（含全部集成测试），总覆盖率 92.52%（新代码：`api/app.py` 97%、`api/cache.py` 99%、`api/queries.py` 98%、`client.py` 99%）。

容器：`TICKTRACE_COMPOSE_PROJECT=tt-quality TICKTRACE_CH_PORT=18123 docker compose -f deploy/docker-compose.yml --profile api up -d --build --wait api` 在本线自己的 ClickHouse 上构建并启动，健康检查通过（`healthy`），`/health`、`/v1/ashare/daily?adjust=hfq`、`/docs` 正常返回；镜像 `ticktrace-api:latest` 687 MB。验证后已停掉。

集成测试（`tests/integration/test_api_ch.py`，测试库、随机交易对和代码）核对的内容：

- 2,500 笔成交（其中 100 笔以 rest 来源再写一份），客户端每页 1,000 行翻 3 页，取回的 trade_id 列表与 `trades FINAL` 逐个相同，重复写入的保留实时来源；
- K 线一天 1,440 根；A 股 30 天日线 `none/qfq/hfq` 各 30 行，复权表缺的 5 天复权价为 null；
- 质量结果最新在前、按 `passed` 过滤；对账按日期升序；
- `readonly=2` 下 `CREATE TABLE`、`INSERT` 都被拒绝且库里没有留下任何东西；`max_execution_time=1` 时慢查询返回 504。

### 压测（`results/m7/bench_api.json`）

条件：Apple 芯片 macOS（18 个逻辑核），单个 uvicorn 进程，固定 51 个查询（K 线一天 1,440 行、成交 12 个窗口首页各 1,000 行、同一窗口第 2～6 页、10 只股票 2025 年日线 × 3 种复权、质量结果、对账、目录），并发 16，预热 3 秒后压 30 秒；ClickHouse 是正在连续采集的正式实例（只读）。

三次运行都在 git 历史里（每次提交一次结果文件）：

| 运行 | 提交 | 压测端 | 模式 | QPS | P50 ms | P99 ms | 服务端 P99 ms | 错误 |
|---|---|---|---|---:|---:|---:|---:|---:|
| 1 | `0abdb18` | 1 进程 | 关缓存 | 323.7 | 46.78 | 126.12 | — | 0 |
| 1 | `0abdb18` | 1 进程 | 开缓存 | 753.3 | 12.53 | 99.33 | — | 0 |
| 2 | `a1f99ab` | 1 进程 | 关缓存 | 302.6 | 49.70 | 135.59 | 120.20 | 0 |
| 2 | `a1f99ab` | 1 进程 | 开缓存 | 731.7 | 12.95 | 106.61 | 5.01 | 0 |
| **3** | `d15a3a8` | 4 进程 | 关缓存 | **292.9** | **51.28** | **139.28** | 132.20 | 0 |
| **3** | `d15a3a8` | 4 进程 | 开缓存 | **5,109.4** | **2.89** | **8.23** | 4.28 | 0 |

第 3 次（当前结果文件）与 §13.6 目标对照：

| 指标 | 目标 | 实测 | 结论 |
|---|---|---|---|
| 吞吐，关缓存 | ≥ 100 QPS | 292.9 | 达到 |
| P50，关缓存 | ≤ 50 ms | 51.28 | **未达到**（差 1.28 ms；前两次 46.78、49.70） |
| P99，关缓存 | ≤ 300 ms | 139.28 | 达到 |
| P99，开缓存 | ≤ 50 ms | 8.23 | 达到 |
| 错误率 | 0 | 0（共 162,092 个请求） | 达到 |
| 翻页取回一天成交与 FINAL 一致 | 完全一致 | BTC-USDT 2026-12-08（UTC）503,256 笔，101 次请求，2.89 秒（174,359 行/秒），列表逐个相同 | 达到 |

分析：

- **开缓存 P99 从 99 ms 到 8 ms，变化来自压测端而不是服务**。第 2 次加了 `Server-Timing` 后看到服务端耗时 P99 只有 5.01 ms，而单个压测进程 30 秒用了 19.8 CPU 秒、要解析 62 MB/s 的响应，请求在压测端的事件循环里排队。改为 4 个压测进程后，同一服务达到 5,109 QPS（431 MB/s），客户端 P99 8.23 ms。第 2 次加的同键请求合并只合并了 35 个请求，不是延迟的主因。
- **关缓存时瓶颈是单个服务进程的 CPU**：第 3 次服务进程用了 46.56 CPU 秒（含 3 秒预热，约 1.4 个核），每个请求要把 ClickHouse 返回的行转成 Python 对象（Decimal、datetime）再格式化成 JSON。并发 16 时 P50 ≈ 16 / QPS，所以 P50 在 50 ms 上下浮动，三次是 46.78、49.70、51.28 ms。改进方向（未做）：多个 uvicorn 工作进程（compose 默认 2 个），或让 ClickHouse 直接输出 JSON、服务只做透传，省掉 Python 端的转换。
- 深翻页（同一窗口第 2～6 页）关缓存 P50 66.6 ms，与首页 60.6 ms 相近；键集分页的代价不随页码增加。
- 目录端点关缓存 P50 134.5 ms，最慢，要扫全部成交的首末时间；开缓存后 2.85 ms。

## 磁盘与资源

- 新增代码不写磁盘；`results/m7/bench_api.json` 约 20 KB。
- 压测对正式 ClickHouse 只读，关缓存的一轮约 8,800 个查询 / 30 秒，同时执行数受服务端信号量限制为 8。
