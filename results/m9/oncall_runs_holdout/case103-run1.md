# 值班报告 case103-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T21:53:59Z
- 模型：qwen3.7-flash；模型调用 7 次；token 输入 84,373、输出 1,823；费用 0.0183 元；耗时 26.7 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

2026-12-10T23:00:12Z 两条 WebSocket 连接（public 和 business）因 pong_timeout 断开，分别在 23:00:13.489Z 和 23:00:15.721Z 重连恢复。断线期间检测到的断档（BTC-USDT: trade_id 1105204367-1105207897，共 3531 笔；ETH-USDT: trade_id 905735670-905737426，共 1757 笔）均已通过 REST 补档补齐，status 均为 filled。gaps 表中无未处理断档。对账因每日作业尚未运行（当前 00:30 UTC，作业通常 02:00 UTC 运行）暂无数据，但断档已补齐，预计对账将通过。

## 发现

- 2026-12-10T23:00:12Z 两条连接因 pong_timeout 断开，分别在约 1.4 秒和 3.6 秒后重连恢复 〔E8〕
- 断线期间检测到的断档已通过 REST 补档补齐，无未处理断档 〔E11, E13〕
- 断线期间（23:00:12-23:00:15）有成交数据被采集（BTC-USDT 412 笔，ETH-USDT 129 笔） 〔E10〕

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.8} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT ts, kind, detail FROM collector_events WHERE ts >= '2026-12-10 22:50:00' AND ts < '2026-12-11 00:30:00' ORDER BY ts"}` | ok | {"columns":["ts","kind","detail"],"rows":[["2026-12-10T23:00:12.580000Z","disconnect","pong_timeout"],["2026-12-10T23:00:13.320000Z","disconnect","pong_timeout"],["2026-12-10T23:00:13.489000Z","connec |
| E9 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, count() AS cnt, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades WHERE exch_ts >= '2026-12-10 22:59:00' AND exch_ts < '2026-12-10 23:01:30' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","cnt","first_exch","last_exch"],"rows":[["BTC-USDT",5880,"2026-12-10T22:59:00.126000Z","2026-12-10T23:01:29.966000Z"],["ETH-USDT",4345,"2026-12-10T22:59:00.254000Z","2026-12-10T2 |
| E10 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-10 23:00:12' AND exch_ts < '2026-12-10 23:00:16' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","cnt"],"rows":[["BTC-USDT",412],["ETH-USDT",129]],"row_count":2,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":5.5} |
| E11 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, detected_at, updated_at FROM gaps FINAL WHERE detected_at >= '2026-12-10 22:50:00' AND detected_at < '2026-12-11 00:30:00' ORDER BY inst_id, detected_at"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","filled_rows","detected_at","updated_at"],"rows":[["BTC-USDT",1105204367,1105207897,"filled","rest",3531,"2026-12-10T23:00:15.721000Z","2 |
| E12 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT trade_date, inst_id, completeness, passed, ws_count, archive_count, db_count FROM reconcile_daily WHERE trade_date = '2026-12-10' ORDER BY inst_id"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["reconcile_daily"],"elapsed_ms":7.5} |
| E13 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, status, count() AS gaps FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status ORDER BY inst_id, status"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":4.4} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
