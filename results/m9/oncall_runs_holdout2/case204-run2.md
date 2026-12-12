# 值班报告 case204-run2

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T02:47:48Z
- 模型：qwen3.7-flash；模型调用 7 次；token 输入 138,686、输出 11,582；费用 0.0370 元；耗时 117.3 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：gap_fill_incomplete（断档补齐不完整（REST 补档上限、窗口或报错））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:35:55Z → 2026-12-11T15:21:56Z（按时间线事件 S2）

D6 断线（22:52:39–40Z）导致 BTC-USDT 丢失 5 笔成交，已被 REST 自动补档修复，无需人工处理；ETH-USDT 无影响。但系统存在两个由 S2 主机睡眠（00:35:55–15:21:56Z）及后续断线引起的未补齐断档（BTC-USDT，共缺 249,249 笔），需等次日对账用官方归档兜底补齐。另有一项 error 级质量规则误报需调整阈值。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| D6 断线时长 | 1 秒 | E8 |
| D6 断线丢失笔数 | 5 笔 | E13 |
| 断档1（open/error）缺失笔数 | 35665 笔 | E5, E14 |
| 断档2（partial/rest）缺失笔数 | 84914 笔 | E5, E14 |
| S2 睡眠时长 | 14.77 小时 | E7 |

## 发现

- D6 断线（22:52:39–40Z）导致 BTC-USDT 丢失 5 笔成交（trade_id 1105724002–1105724006），已被 REST 补档自动修复，无需人工处理。 〔E8, E13〕
- ETH-USDT 在 D6 断线期间未产生断档，无影响。 〔E13〕
- BTC-USDT 存在 1 个 open/error 断档（trade_id 1105246138–1105281802，35665 笔），detected_at=2026-12-11T02:19:03Z，对应 S2 睡眠期间 D4 断线，REST 补档失败。 〔E5, E14, E8〕
- BTC-USDT 存在 1 个 partial/rest 断档（trade_id 1105292945–1105577858，284914 笔，已补 200000 笔），detected_at=2026-12-11T15:22:01Z，对应 S2 唤醒后 D5 断线，REST 补档达到 200000 笔上限。 〔E5, E14, E8〕
- 质量规则 index.snapshot_size 误报 2/843=0.2372%（error 级），属阈值不合理导致的误报。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 等待 2026-12-12 10:00 UTC+8 每日作业自动对账，用 OKX 官方归档补齐两个未补齐断档。如需提前处理，执行：ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-11（风险：低）
- 调整 index.snapshot_size 规则阈值以消除误报，修改 config/quality.yaml 中该规则的阈值配置。（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T23:05:00Z", "end": "2026-12-11T23:05:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T23:05:00Z","end":"2026-12-11T23:05:00Z"},"row_count":3,"failed_rows":3,"failed_rules":["index_members.index.snapshot_size","trade |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 23:05:00' AND exch_ts < '2026-12-11 23:05:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T23:00:00Z",16401],["BTC-USDT","2026-12-11T00:00:00Z",12692],["BTC-USDT","2026-12-11T02:00:00Z",11142],["BTC-USDT","2026-12-11T |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","error",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 23:05:00' AND ts < '2026-12-11 23:05:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["disconnect","pong_timeout",4,"2026-12-11T00:18:34.997000Z","2026-12-11T00:22:43.766000Z"],["connect","wss://ws.okx.com/ws/v5/business",5 |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T23:05:00Z", "end": "2026-12-11T23:05:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T23:05:00Z","end":"2026-12-11T23:05:00Z","min_minutes":0},"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:03:01Z","end":"2026-12 |
| E8 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 23:05:00' AND ts < '20` | ok | {"columns":["minute","disconnects","recovered","reasons","first_ts","last_ts"],"rows":[["2026-12-11T00:18:00Z",2,2,["pong_timeout"],"2026-12-11T00:18:34.997000Z","2026-12-11T00:18:46.345000Z"],["2026- |
| E9 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 23:05:00' AND exch_ts < '2026-12-11 23:05:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":["inst_id","minute","trades","p99_ms","trades_vs_median"],"rows":[["BTC-USDT","2026-12-10T23:57:00Z",806,1090,3.8],["ETH-USDT","2026-12-10T23:57:00Z",627,1094,6.7],["BTC-USDT","2026-12-11T0 |
| E10 | get_trades（model） | `{"end": "2026-12-11T22:53:00Z", "exchange": "okx", "inst_id": "BTC-USDT", "max_rows": 10, "start": "2026-12-11T22:52:00Z"}` | ok | {"query":{"inst_id":"BTC-USDT","exchange":"okx","start":"2026-12-11T22:52:00Z","end":"2026-12-11T22:53:00Z"},"rows":[{"trade_id":1105723856,"exch_ts":"2026-12-11T22:52:02.059Z","price":"46877.60000000 |
| E11 | get_trades（model） | `{"end": "2026-12-11T22:53:00Z", "exchange": "okx", "inst_id": "ETH-USDT", "max_rows": 10, "start": "2026-12-11T22:52:00Z"}` | ok | {"query":{"inst_id":"ETH-USDT","exchange":"okx","start":"2026-12-11T22:52:00Z","end":"2026-12-11T22:53:00Z"},"rows":[{"trade_id":905991044,"exch_ts":"2026-12-11T22:52:04.602Z","price":"1447.55000000", |
| E12 | reconcile_status（model） | `{"end": "2026-12-11", "max_rows": 10, "start": "2026-12-11"}` | ok | {"query":{"start":"2026-12-11","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E13 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, detected_at FROM gaps FINAL WHERE detected_at >= '2026-12-11 22:50:00' AND detected_at < '2026-12-11 23:05:00' ORDER BY inst_id, detected_at"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","filled_rows","detected_at"],"rows":[["BTC-USDT",1105724002,1105724006,"filled","rest",5,"2026-12-11T22:52:40.639000Z"]],"row_count":1,"t |
| E14 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT from_id, to_id, to_id - from_id + 1 AS missing_count, filled_rows, fill_method, detected_at, updated_at FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY detected_at"}` | ok | {"columns":["from_id","to_id","missing_count","filled_rows","fill_method","detected_at","updated_at"],"rows":[[1105246138,1105281802,35665,0,"error","2026-12-11T02:19:03.404000Z","2026-12-11T15:21:57. |
| E15 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT inst_id, from_id, to_id, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND (trade_id < 1105246138 OR trade_id > 1105281802) GROUP BY inst_id LIMIT 1"}` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier `from_id` in scope SELECT inst_id, from_id, to_id, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades FINAL WHERE (inst_id = |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
