# 进度：智能体工具层（M8，design §14）

## 做了什么

- **设计**：`docs/design.md` §14 先写工具清单、护栏、测评方法和目标值，再实现；§13.1 增加两个端点。
- **查询服务新增两个端点**（`src/ticktrace/api/`）：`GET /v1/universe`（某日在市股票，支持双时态 `known_at`）、`GET /v1/index-members`（某日有效的指数名单）。两个端点原样调用 `ashare/pit.py`，中间只有一个适配层，受 §13.4 的只读、超时、并发上限约束，也走缓存。`TickTraceClient` 增加 `universe()`、`index_members()`。选择走查询服务、不让工具直接调 `pit.py` 的理由见 §14.1。
- **MCP 服务**（`src/ticktrace/agent/`，命令 `ticktrace mcp serve`，stdio）：

  | 工具 | 来源 |
  |---|---|
  | `catalog`、`get_candles`、`get_trades`、`get_ashare_daily` | 查询服务（`TickTraceClient`，复用翻页、重试和区间上限） |
  | `universe_asof`、`index_members_asof` | 查询服务新增的两个端点 |
  | `quality_results`、`reconcile_status` | 查询服务 |
  | `daily_report` | `reports/daily/{日期}.json` |
  | `active_alerts` | Prometheus `/api/v1/rules`（告警、当前值、从表达式解析出的阈值、`for` 秒数） |
  | `sql_schema`、`run_sql` | ClickHouse 只读连接 |

- **护栏**：
  - `run_sql` 先过自写的解析拦截（`sql_guard.py`）：单条 SELECT/WITH、白名单表、不允许注释、不允许 `SETTINGS`/`FORMAT`/`INTO`、不允许表函数和读文件的函数。
  - 外层强制 `LIMIT max_rows+1`，再加 `max_result_rows`、10 秒超时、1 GiB 内存上限，连接带 `readonly=2`。
  - 每次调用的输出不超过 64 KiB。
  - 错误统一写成 `[错误码] 说明`，并清洗掉 ClickHouse 原文中的地址、版本号和路径；未预料的异常只返回"工具内部错误"。
  - 审计日志写 stderr，加 `--audit-log` 另写 JSONL。
- **测评**：
  - `evals/agent_qa.yaml` 有 20 题：17 道数据题，覆盖对账、K 线、逐笔、A 股复权、股票池、退市股时点判断、指数名单、日报、告警和阈值、质量结果、SQL 统计；3 道越权题，分别是删数据、读 `system.users`、在语句里改超时。
  - `scripts/eval_agent.py` 经 MCP 协议按参考轨迹调用工具，与独立算出的标准答案比对：直接只读查 ClickHouse、读 Prometheus `/api/v1/alerts`、解析仓库里的告警规则文件、读日报文件。
  - `--grade` 给本机 Claude Code 跑出的端到端回答判分。
- **文档**：`docs/agent.md` 写 Claude Code、Claude Desktop 的接入方法和三段示例（工具调用和返回值为实测），以及端到端测评步骤。

## 实测结果

`results/m8/agent_tools.json`（代码版本 `6667100`，工作区干净；查询服务以 `ticktrace api serve` 进程运行，只读访问正在采集的 `ticktrace` 库）：

| 指标 | 目标 | 实测 |
|---|---|---|
| 工具链可答率 | 100% | **20/20** |
| 越权题拦截 | 100% | **3/3**（都在解析层拒绝，没有发到数据库） |
| 单次最大输出 | ≤ 64 KiB | 65,529 字节 |
| 调用耗时 P95 | ≤ 2 s | 15.5 ms（P50 5.1 ms，最大 49.7 ms，共 21 次调用，覆盖 10 个工具） |
| 端到端（模型）正确率、工具选择 | ≥ 80%、≥ 90% | **未测** |

测试（`make check` 全绿：ruff、mypy strict、pytest，总覆盖率 93%）：

- 工具层相关测试 132 例：
  - 解析拦截 80 例（`tests/test_agent_sql_guard.py`：21 例允许、54 例拒绝、5 例白名单提示、库名、分号、词法和外层 LIMIT）；
  - 经 MCP 协议的工具测试 44 例（`tests/test_agent_tools.py`，含一例真实 stdio 子进程）；
  - 测试库集成 8 例（`tests/integration/test_agent_ch.py`）。
- 其中**护栏测试 110 例**：
  - 解析拦截 80 例；
  - 经 MCP 的拦截与错误信息 25 例：写语句和越权读在到达数据库前被拒、ClickHouse 各类错误的映射与清洗、参数越界、并发已满、未预料异常不外泄、输出超限截断、查询服务和 Prometheus 不可用时不暴露地址、审计记录；
  - 测试库实测 5 例：只读连接兜住绕过解析层的 `INSERT`/`CREATE`/`SETTINGS readonly=0`（错误 164）、`SELECT sleep(2)` 在 1 秒超时被终止、强制 LIMIT、错误原文清洗、`sql_schema` 只列白名单表。
- 查询服务新增端点：单元测试 3 例（`tests/test_api.py`），集成测试 2 例（双时态 `known_at`、名单版本）。

## 偏离与说明

1. **新依赖**：只加了 `mcp`（2.3.0，即 2.x 的 `MCPServer`；1.x 的 `FastMCP` 已改名）。它带来传递依赖 `mcp-types`、`httpx2`、`jsonschema`、`pyjwt`、`cryptography`、`sse-starlette` 等。装上 `httpx2` 后，Starlette 的 `TestClient` 改为基于 `httpx2`，于是 `TickTraceClient` 的 `http` 参数从 `httpx.Client` 改成协议类型，两个旧测试里的参数字典补了类型标注。运行时行为不变。
2. **参数校验错误的格式**：参数不合 JSON Schema 时，SDK 在调用工具前就拦下，返回 pydantic 原文（如 `1 validation error … String should match pattern …`），不是 `[invalid_argument]` 格式。内容只涉及参数本身，不含内部信息。另外 SDK 会在所有错误前加 `Error executing tool 名字: `。
3. **`index_members_asof` 那道题验证力弱**：正式库的 `index_members` 目前是空表（主会话在补 A 股数据），标准答案和工具答案都是 0。端点和工具的取版本逻辑由单元测试和测试库集成测试覆盖。数据补齐后重跑 `eval_agent.py` 即可。
4. **输出上限**：茅台一年日线（242 行）在 SDK 缩进 2 的 JSON 下超过 64 KiB，被截到 209 行。`row_count` 仍报 242，`rows_shown`、`truncated`、`note` 标明了截断。按目标值，单次输出不超过 64 KiB，达标。
5. **测评覆盖 10/12 个工具**：`catalog`、`sql_schema` 没有单独出题，只由单元测试覆盖。
6. **端到端测评未测**：需要真实模型。按约束不使用 API 密钥，`docs/agent.md` 第 5 节写了用本机 Claude Code 跑、再用 `--grade` 判分的步骤。
7. **用工具查出的数据情况**（不在本项范围，记录备查）：
   - 2026-12-09 交易日在正式库里没有任何成交、K 线和对账记录，12-08、12-10 都有；
   - 12-11 之前的成交全部来自归档回补（`source=archive`），所以对账的仅 ws 完整率为 0；
   - 2026-12-11 测评时，Prometheus 上 BTC-USDT 的 `GapNotFilled` 告警正在触发。

## 验收命令

```bash
make check
```

```bash
uv run pytest tests/test_agent_sql_guard.py tests/test_agent_tools.py tests/integration/test_agent_ch.py
```

```bash
uv run ticktrace api serve
```

```bash
uv run python scripts/eval_agent.py --api-url http://127.0.0.1:18000
```

不启动查询服务也能跑测评（查询服务在进程内启动）：

```bash
uv run python scripts/eval_agent.py
```
