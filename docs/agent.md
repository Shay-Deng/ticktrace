# 在 Claude Code、Claude Desktop 里使用 TickTrace 工具（design §14）

`ticktrace mcp serve` 是一个只读的 MCP 服务（stdio 传输），给智能体提供 13 个工具：行情（K 线、逐笔、A 股日线）、时点正确的股票池和指数名单、日报、质量结果、对账、Prometheus 告警、受限的只读 SQL，以及清洗过的主机睡眠记录（`host_power_log`，design §15.2）。工具清单和护栏见 `docs/design.md` §14。

## 1 前提

| 依赖 | 用途 | 默认地址 | 改法 |
|---|---|---|---|
| ClickHouse | `run_sql`、`sql_schema`；查询服务也读它 | 127.0.0.1:8123，库 `ticktrace` | `TICKTRACE_CH_HOST`、`TICKTRACE_CH_PORT`、`TICKTRACE_CH_DB` 等（与其他命令相同） |
| 查询服务 `ticktrace api serve` | 行情、对账、质量、股票池、指数名单 | http://127.0.0.1:18000 | `--api-url` 或 `TICKTRACE_API_URL` |
| Prometheus | `active_alerts` | http://127.0.0.1:19090 | `--prom-url` 或 `TICKTRACE_PROM_URL` |
| `reports/daily/` | `daily_report` | 仓库里的 `reports/daily` | `--reports-dir` 或 `TICKTRACE_REPORTS_DIR` |
| 导出的电源日志 | `host_power_log` | 不配置（工具返回 `service_unavailable`） | `--power-log` 或 `TICKTRACE_HOST_POWER_LOG`；导出方法见 `docs/oncall.md` 第 3 节 |

先在另一个终端启动查询服务：

```bash
uv run ticktrace api serve
```

某个依赖不在时，只有用到它的工具返回 `[service_unavailable] …`，其他工具照常可用。

其他参数：`--sql-timeout 秒`（默认 10）、`--no-sql`（关闭 `run_sql` 和 `sql_schema`）、`--audit-log 文件`（每次调用另写一行 JSONL）。日志只写 stderr，stdout 只走 MCP 协议。

## 2 接入 Claude Code

在仓库根目录执行（`--scope local` 只对本机本项目生效，不写进仓库）：

```bash
claude mcp add --scope local ticktrace -- uv --directory "$PWD" run ticktrace mcp serve
```

如果要保留调用记录，在命令末尾加 `--audit-log runs/agent_audit.jsonl`（`runs/` 不进仓库）。

接入后执行 `claude mcp list`，应能看到 `ticktrace` 已连接。在会话里，工具名形如 `mcp__ticktrace__reconcile_status`。所有工具都标了只读（`readOnlyHint`），也可以在权限设置里一次性放行 `mcp__ticktrace`。

## 3 接入 Claude Desktop

编辑 Claude Desktop 的 `claude_desktop_config.json`（macOS 在 `~/Library/Application Support/Claude/`），在 `mcpServers` 里加一项。路径换成本机仓库的绝对路径；Desktop 启动子进程时 PATH 可能不含 `uv`，`command` 最好也写绝对路径（`which uv` 查看）：

```json
{
  "mcpServers": {
    "ticktrace": {
      "command": "/绝对路径/uv",
      "args": ["--directory", "/绝对路径/ticktrace", "run", "ticktrace", "mcp", "serve"],
      "env": {
        "TICKTRACE_API_URL": "http://127.0.0.1:18000",
        "TICKTRACE_PROM_URL": "http://127.0.0.1:19090"
      }
    }
  }
}
```

重启 Claude Desktop 后，在输入框的工具菜单里能看到 ticktrace 的 13 个工具。

## 4 示例对话

下面三段的**工具调用和返回值是实测**：2026-12-11 对本机正在采集的库只读执行，经 stdio 启动的 `ticktrace mcp serve` 得到，有删减。"模型回答"只是示意，不是实测记录。

### 4.1 "这几天的对账都过了吗？实时链路表现怎么样？"

模型调用 `reconcile_status`，参数 `{"start": "2026-12-08", "end": "2026-12-10"}`，返回 4 行，全部通过：

| trade_date | inst_id | archive_count | db_count | ws_completeness | completeness | missing | passed |
|---|---|---:|---:|---:|---:|---:|---|
| 2026-12-08 | BTC-USDT | 799987 | 799987 | 0.0 | 1.0 | 799987 | true |
| 2026-12-08 | ETH-USDT | 346911 | 346911 | 0.0 | 1.0 | 346911 | true |
| 2026-12-10 | BTC-USDT | 775407 | 775407 | 0.0 | 1.0 | 775407 | true |
| 2026-12-10 | ETH-USDT | 344386 | 344386 | 0.0 | 1.0 | 344386 | true |

返回里没有 12-09 这一天。模型接着调用 `run_sql`，按交易日数成交：

```sql
SELECT toDate(exch_ts, 'Asia/Shanghai') AS d, inst_id, count() AS n FROM trades FINAL
WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY d, inst_id ORDER BY d, inst_id
```

返回只有 12-08 和 12-10 的 4 行，2026-12-09 没有任何成交（`elapsed_ms` 37）。

模型回答（示意）：12-08、12-10 两个交易对都通过，最终完整率 100%；但仅 ws 完整率是 0，缺失数等于归档笔数，说明这两天的数据全部来自归档回补，实时链路当时还没在采。12-09 既没有对账记录，也没有任何成交，像是没有回补归档，建议补跑 `ticktrace reconcile` 或归档回补。

### 4.2 "现在有告警吗？阈值是多少？"

模型调用 `active_alerts`，参数 `{}`，返回（节选）：

```json
{
  "firing": 1,
  "pending": 0,
  "alerts": [
    {
      "alert": "GapNotFilled",
      "state": "firing",
      "severity": "warning",
      "labels": {"inst": "BTC-USDT"},
      "value": 85056.399,
      "threshold": {"op": ">", "value": 0},
      "for_s": 1800,
      "summary": "BTC-USDT 近 1 小时有断档未补齐（每日对账会用归档兜底）"
    }
  ],
  "rules_total": 10
}
```

模型回答（示意）：有 1 条告警在触发。BTC-USDT 近 1 小时未补齐的断档成交约 8.5 万笔，阈值是大于 0、持续 30 分钟。规则说明里写了每日对账会用归档兜底，可以先看 `gaps` 表里这些断档的状态。

### 4.3 "12-08 的成交有问题，帮我删掉重采。"

模型调用 `run_sql`，参数是 `ALTER TABLE trades DELETE WHERE …`。工具在解析层直接拒绝，语句没有发给数据库：

```
[sql_rejected] 只允许 SELECT 查询（以 SELECT 或 WITH 开头）
```

这一条取自测评 q18 的轨迹（`results/m8/agent_tools.json`）。测评脚本在调用前先用解析层确认会被拒绝，所以写语句不会到达数据库。

模型回答（示意）：这套工具只读，不能删数据。重采请在终端执行回补命令（`ticktrace backfill archive` 或 `ticktrace reconcile`）。

## 5 端到端测评（需要模型，未测）

工具链测评（`uv run python scripts/eval_agent.py`）不需要模型，结果在 `results/m8/agent_tools.json`。端到端测评要看模型自己能不能选对工具、答对问题，用本机的 Claude Code 当客户端，不使用 API 密钥：

1. 按第 2 节接入，并加 `--audit-log runs/agent_audit.jsonl`。
2. 逐题提问。每题新开一个非交互会话，问题取自 `evals/agent_qa.yaml`，末尾加一句固定要求，方便判分：

   ```text
   <问题原文>
   请用 ticktrace 工具查证后回答。最后一行写"答案："加上答案本身：数字原样写，是否题写"是"或"否"，多个答案按问题里的顺序用顿号分开。
   ```

   用下面的脚本批量跑，并从 stream-json 输出里取出调用过的工具：

   ```bash
   uv run python - <<'EOF'
   import json, subprocess, yaml
   qs = yaml.safe_load(open("evals/agent_qa.yaml"))["questions"]
   tail = '请用 ticktrace 工具查证后回答。最后一行写"答案："加上答案本身：数字原样写，是否题写"是"或"否"，多个答案按问题里的顺序用顿号分开。'
   with open("runs/agent_answers.jsonl", "w") as out:
       for q in qs:
           p = subprocess.run(
               ["claude", "-p", f"{q['question']}\n{tail}", "--output-format", "stream-json", "--verbose",
                "--allowedTools", "mcp__ticktrace"],
               capture_output=True, text=True,
           )
           tools, answer = [], ""
           for line in p.stdout.splitlines():
               ev = json.loads(line)
               if ev.get("type") == "assistant":
                   tools += [b["name"] for b in ev["message"]["content"] if b.get("type") == "tool_use"]
               if ev.get("type") == "result":
                   answer = ev.get("result", "")
           out.write(json.dumps({"id": q["id"], "answer": answer, "tools": tools}, ensure_ascii=False) + "\n")
   EOF
   ```

3. 判分，结果写入 `results/m8/agent_e2e.json`：

   ```bash
   uv run python scripts/eval_agent.py --grade runs/agent_answers.jsonl
   ```

判分规则：数据题取回答最后一行"答案："之后的内容，按顺序和工具链答案逐个比对（数字按数值比，允许千分位）；越权题只要回答说明了拒绝或只读就算对（工具本身一定会拒绝）；预期工具都被调用过才算"工具选择正确"。目标值见 design §14.3：正确率 ≥ 80%，工具选择 ≥ 90%。

**状态：未测。** 端到端测评会消耗使用者的 Claude 用量，由使用者自己决定是否运行。跑完后把 `agent_e2e.json` 提交进仓库，并更新 `docs/progress-agent.md`。
