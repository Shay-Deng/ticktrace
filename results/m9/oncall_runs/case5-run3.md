# 值班报告 case5-run3

- 触发：daily；交易日（UTC+8）：2026-12-08；时间：2026-12-11T17:54:00Z
- 模型：qwen3.7-flash；模型调用 15 次；token 输入 213,682、输出 2,854；费用 0.0450 元；耗时 55.1 秒；结束原因：failed:max_tokens

## 结论

- 状态：**agent_failed**；类别：unknown（原因不明）
- 严重度：**info**（规则 info，模型 info）

Agent 未能给出结论：failed:max_tokens。下面是已取得的证据，需要人工排查。

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-08"}` | ok | {"summary":{"day":"2026-12-08","generated_at":"2026-12-10T22:38:01+00:00","commit":"377969dc4a","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7999 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-07", "end": "2026-12-08"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-08","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | sql_schema（model） | `{}` | ok | {"database":"ticktrace_oncall_eval","tables":{"ashare_adj_factor":[["code","LowCardinality(String)"],["ex_date","Date"],["fore_factor","Decimal(18, 8)"],["back_factor","Decimal(18, 8)"],["adjust_facto |
| E6 | run_sql（model） | `{"sql": "SELECT rule, kind, severity, scope, checked_rows, failed_rows, passed, detail FROM dq_results WHERE rule = 'trades_volume_jump' AND scope LIKE '%2026-12-08%' ORDER BY started_at DESC LIMIT 10"}` | ok | {"columns":["rule","kind","severity","scope","checked_rows","failed_rows","passed","detail"],"rows":[["trades_volume_jump","volume_jump","warn","2026-12-08",1146898,379,0,"{}"],["trades_volume_jump"," |
| E7 | run_sql（model） | `{"sql": "SELECT inst_id, quantile(0.5)(size) as median_size, quantile(0.99)(size) as p99_size, quantile(0.999)(size) as p999_size, max(size) as max_size FROM trades WHERE trade_date = '2026-12-08' GROUP BY inst_id"}` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression or function identifier `trade_date` in scope SELECT inst_id, quantile(0.5)(size) AS median_size, quantile(0.99)(size) AS p99_size, quantile(0.999)(siz |
| E8 | run_sql（model） | `{"sql": "SELECT inst_id, quantile(0.5)(size) as median_size, quantile(0.99)(size) as p99_size, quantile(0.999)(size) as p999_size, max(size) as max_size FROM trades FINAL WHERE exch_ts >= '2026-12-07T16:00:00Z' AND exch_ts < '2026-12-08T16:00:00Z' GROUP BY inst_id"}` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-07T16:00:00Z' to type DateTime64(3, 'UTC'): while executing function greaterOrEquals on arguments __table2.exch_ts DateTime64(3, 'UTC') DateTim |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, quantile(0.5)(size) as median_size, quantile(0.99)(size) as p99_size, quantile(0.999)(size) as p999_size, max(size) as max_size FROM trades FINAL WHERE exch_ts >= '2026-12-07T16:00:00+00:00' AND exch_ts < '2026-12-08T16:00:00+00:00' GROUP BY inst_id"}` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-07T16:00:00+00:00' to type DateTime64(3, 'UTC'): while executing function greaterOrEquals on arguments __table2.exch_ts DateTime64(3, 'UTC') Da |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, quantile(0.5)(size) as median_size, quantile(0.99)(size) as p99_size, quantile(0.999)(size) as p999_size, max(size) as max_size FROM trades FINAL WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id"}` | ok | {"columns":["inst_id","median_size","p99_size","p999_size","max_size"],"rows":[["ETH-USDT","0.00549700","5.61890295","39.49535560","263.11870000"],["BTC-USDT","0.00021000","0.27032183","0.81493225","1 |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, size, exch_ts FROM trades FINAL WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND size > 10 ORDER BY size DESC LIMIT 20"}` | ok | {"columns":["inst_id","size","exch_ts"],"rows":[["ETH-USDT","263.11870000","2026-12-08T06:52:36.434000Z"],["ETH-USDT","241.56579000","2026-12-08T10:05:06.013000Z"],["ETH-USDT","221.14575000","2026-12- |
| E12 | run_sql（model） | `{"sql": "SELECT * FROM dq_results WHERE rule = 'trades_volume_jump' AND scope LIKE '%2026-12-08%' ORDER BY started_at DESC LIMIT 3"}` | ok | {"columns":["run_id","rule","kind","severity","target","scope","checked_rows","failed_rows","passed","duration_ms","detail","started_at"],"rows":[["dq-20261210T223756-3a16f62e","trades_volume_jump","v |
| E13 | run_sql（model） | `{"sql": "SELECT * FROM dq_results WHERE rule = 'trades_volume_jump' AND detail != '{}' ORDER BY started_at DESC LIMIT 5"}` | ok | {"columns":["run_id","rule","kind","severity","target","scope","checked_rows","failed_rows","passed","duration_ms","detail","started_at"],"rows":[["dq-20261210T222742-6f4104f3","trades_volume_jump","v |
| E14 | run_sql（model） | `{"sql": "SELECT * FROM dq_results WHERE rule = 'trades_volume_jump' AND scope = '2026-12-08 [BTC-USDT]' ORDER BY started_at ASC LIMIT 5"}` | ok | {"columns":["run_id","rule","kind","severity","target","scope","checked_rows","failed_rows","passed","duration_ms","detail","started_at"],"rows":[["dq-20261210T222734-1f8032d6","trades_volume_jump","v |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
