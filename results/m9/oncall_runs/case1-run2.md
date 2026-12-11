# 值班报告 case1-run2

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T17:35:25Z
- 模型：qwen3.7-flash；模型调用 16 次；token 输入 225,145、输出 3,591；费用 0.0479 元；耗时 60.2 秒；结束原因：failed:max_tokens

## 结论

- 状态：**agent_failed**；类别：unknown（原因不明）
- 严重度：**warning**（规则 warning，模型 info）

Agent 未能给出结论：failed:max_tokens。下面是已取得的证据，需要人工排查。

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"GapNotFilled","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":84914.0,"threshold":{"op":">","value":0},"for_s":1800,"active_at":" |
| E4 | active_alerts（model） | `{"include_rules": true}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"GapNotFilled","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":84914.0,"threshold":{"op":">","value":0},"for_s":1800,"active_at":" |
| E5 | run_sql（model） | `{"sql": "SELECT inst_id, from_id, to_id, to_id - from_id + 1 AS gap_size, status, fill_method, filled_rows, error FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY from_id", "max_rows": 20}` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier `error` in scope SELECT inst_id, from_id, to_id, (to_id - from_id) + 1 AS gap_size, status, fill_method, filled_rows, error FROM gaps FINAL |
| E6 | sql_schema（model） | `{}` | ok | {"database":"ticktrace_oncall_eval","tables":{"ashare_adj_factor":[["code","LowCardinality(String)"],["ex_date","Date"],["fore_factor","Decimal(18, 8)"],["back_factor","Decimal(18, 8)"],["adjust_facto |
| E7 | run_sql（model） | `{"sql": "SELECT inst_id, from_id, to_id, to_id - from_id + 1 AS gap_size, status, fill_method, filled_rows FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY from_id", "max_rows": 20}` | ok | {"columns":["inst_id","from_id","to_id","gap_size","status","fill_method","filled_rows"],"rows":[["BTC-USDT",1105246138,1105281802,35665,"open","error",0],["BTC-USDT",1105292945,1105577858,284914,"par |
| E8 | run_sql（model） | `{"sql": "SELECT inst_id, from_id, to_id, to_id - from_id + 1 AS gap_size, status, fill_method, filled_rows, detected_at, updated_at FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY detected_at", "max_rows": 20}` | ok | {"columns":["inst_id","from_id","to_id","gap_size","status","fill_method","filled_rows","detected_at","updated_at"],"rows":[["BTC-USDT",1105246138,1105281802,35665,"open","error",0,"2026-12-11T02:19:0 |
| E9 | run_sql（model） | `{"sql": "SELECT ts, kind, conn_id, detail, duration_ms FROM collector_events WHERE ts >= '2026-12-11T00:00:00Z' AND ts <= '2026-12-11T16:00:00Z' ORDER BY ts", "max_rows": 50}` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-11T00:00:00Z' to type DateTime64(3, 'UTC'): while executing function greaterOrEquals on arguments __table2.ts DateTime64(3, 'UTC') DateTime64(s |
| E10 | run_sql（model） | `{"sql": "SELECT ts, kind, conn_id, detail, duration_ms FROM collector_events WHERE ts >= '2026-12-11T00:00:00' AND ts <= '2026-12-11T16:00:00' ORDER BY ts", "max_rows": 50}` | ok | {"columns":["ts","kind","conn_id","detail","duration_ms"],"rows":[["2026-12-11T00:18:34.997000Z","disconnect","business-20261210T175822-2","pong_timeout",0.0],["2026-12-11T00:18:36.096000Z","connect", |
| E11 | host_power_log（model） | `{"start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "min_minutes": 5, "max_events": 50}` | ok | {"query":{"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z","min_minutes":5},"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:38:04Z","end":"2026-12 |
| E12 | run_sql（model） | `{"sql": "SELECT inst_id, trade_id, exch_ts, recv_ts, source FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id <= 1105246138 ORDER BY trade_id DESC LIMIT 3", "max_rows": 5}` | ok | {"columns":["inst_id","trade_id","exch_ts","recv_ts","source"],"rows":[["BTC-USDT",1105246137,"2026-12-11T00:38:05.284000Z","2026-12-11T00:38:05.362312Z","ws"],["BTC-USDT",1105246136,"2026-12-11T00:38 |
| E13 | run_sql（model） | `{"sql": "SELECT inst_id, trade_id, exch_ts, recv_ts, source FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id >= 1105281803 ORDER BY trade_id ASC LIMIT 3", "max_rows": 5}` | ok | {"columns":["inst_id","trade_id","exch_ts","recv_ts","source"],"rows":[["BTC-USDT",1105281803,"2026-12-11T02:19:01.698000Z","2026-12-11T02:19:03.404033Z","ws"],["BTC-USDT",1105281804,"2026-12-11T02:19 |
| E14 | run_sql（model） | `{"sql": "SELECT inst_id, trade_id, exch_ts, recv_ts, source FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id <= 1105292944 ORDER BY trade_id DESC LIMIT 3", "max_rows": 5}` | ok | {"columns":["inst_id","trade_id","exch_ts","recv_ts","source"],"rows":[["BTC-USDT",1105292944,"2026-12-11T02:44:56.037000Z","2026-12-11T15:21:59.946392Z","ws"],["BTC-USDT",1105292943,"2026-12-11T02:44 |
| E15 | run_sql（model） | `{"sql": "SELECT inst_id, trade_id, exch_ts, recv_ts, source FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id >= 1105577859 ORDER BY trade_id ASC LIMIT 3", "max_rows": 5}` | ok | {"columns":["inst_id","trade_id","exch_ts","recv_ts","source"],"rows":[["BTC-USDT",1105577859,"2026-12-11T15:22:00.666000Z","2026-12-11T15:22:01.051458Z","ws"],["BTC-USDT",1105577860,"2026-12-11T15:22 |
| E16 | run_sql（model） | `{"sql": "SELECT inst_id, from_id, to_id, to_id - from_id + 1 AS gap_size, status, fill_method, filled_rows FROM gaps FINAL WHERE inst_id = 'ETH-USDT' AND status != 'filled' ORDER BY detected_at", "max_rows": 20}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":20,"tables":["gaps"],"elapsed_ms":8.9} |
| E17 | run_sql（model） | `{"sql": "SELECT inst_id, trade_id, exch_ts, recv_ts, source FROM trades FINAL WHERE inst_id = 'ETH-USDT' AND (exch_ts >= '2026-12-11T00:38:00' AND exch_ts <= '2026-12-11T15:22:00') ORDER BY exch_ts LIMIT 5", "max_rows": 10}` | ok | {"columns":["inst_id","trade_id","exch_ts","recv_ts","source"],"rows":[["ETH-USDT",905753740,"2026-12-11T00:38:00.174000Z","2026-12-11T00:38:00.254779Z","ws"],["ETH-USDT",905753741,"2026-12-11T00:38:0 |
| E18 | run_sql（model） | `{"sql": "SELECT source, count() FROM trades FINAL WHERE inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-11T00:38:00' AND exch_ts <= '2026-12-11T15:22:00' GROUP BY source", "max_rows": 10}` | ok | {"columns":["source","count()"],"rows":[["ws",3761],["rest",166561]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":9.7} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
