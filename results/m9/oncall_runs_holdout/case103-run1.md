# 值班报告 case103-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T23:00:30Z
- 模型：qwen3.7-flash；模型调用 5 次；token 输入 57,125、输出 7,284；费用 0.0173 元；耗时 74.1 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

12-10 23:00 UTC 采集器两条连接因 pong_timeout 断开，断线期间的成交已全部通过 REST 补档补齐。BTC-USDT 补回 5,401 笔，ETH-USDT 补回 2,535 笔，所有 gaps 状态均为 filled，无数据缺失。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 断线时长 | ~82分钟 分钟 | E6 |
| BTC断档笔数 | 5401 笔 | E11 |
| ETH断档笔数 | 2535 笔 | E11 |
| 补档方式 | rest | E11 |
| 未补齐gaps数 | 0 个 | E9 |

## 发现

- pong_timeout 断开发生在 2026-12-10T23:00:12Z 至 2026-12-11T00:22:43Z 期间，共 6 次 disconnect 事件 〔E6〕
- 断线期间产生 6 个 gaps（BTC 3 个、ETH 3 个），全部 status=filled，fill_method=rest，无 partial/open/error 状态 〔E9, E11〕
- BTC-USDT 补回 5,401 笔（3,531+691+1,179），ETH-USDT 补回 2,535 笔（1,757+252+526） 〔E11〕
- 主机未睡眠，采集进程持续运行，断线为网络层面问题 〔E7〕
- 质量规则失败的 trades_ts_disorder 和 trades_volume_jump 为 warn 级，属预期内提示 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.2} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS total_ws, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 22:50:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id ORDER BY inst_id", "max_rows": 10}` | ok | {"columns":["inst_id","total_ws","first_exch","last_exch"],"rows":[["BTC-USDT",33048,"2026-12-10T22:50:00.570000Z","2026-12-11T00:29:58.560000Z"],["ETH-USDT",14395,"2026-12-10T22:50:00.945000Z","2026- |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows FROM gaps FINAL WHERE detected_at >= '2026-12-10 22:50:00' AND detected_at < '2026-12-11 00:30:00' GROUP BY inst_id, status, fill_method ORDER BY inst_id, status", ` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows"],"rows":[["BTC-USDT","filled","rest",3,5401,5401],["ETH-USDT","filled","rest",3,2535,2535]],"row_count":2,"truncated":fa |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS total, countIf(source = 'ws') AS ws_count, countIf(source = 'rest') AS rest_count FROM trades WHERE exch_ts >= '2026-12-10 23:00:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id ORDER BY inst_id", "max_rows": 10}` | ok | {"columns":["inst_id","total","ws_count","rest_count"],"rows":[["BTC-USDT",35406,32933,2473],["ETH-USDT",15310,14349,961]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows FROM gaps FINAL WHERE detected_at >= '2026-12-10 22:50:00' AND detected_at < '2026-12-11 00:30:00' ORDER BY inst_id, detected_at", "max_rows": 20}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","filled_rows"],"rows":[["BTC-USDT",1105204367,1105207897,"filled","rest",3531],["BTC-USDT",1105237620,1105238310,"filled","rest",691],["B |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
