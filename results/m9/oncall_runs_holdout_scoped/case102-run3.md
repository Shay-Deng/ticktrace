# 值班报告 case102-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T04:28:49Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 69,117、输出 10,536；费用 0.0223 元；耗时 99.0 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

2026-12-10T22:20:57 UTC 采集器 public channel 发生短暂断连（ConnectionClosedError），持续约 1.755 秒后自动重连恢复。断连期间仅 ETH-USDT 有 3 笔成交（BTC-USDT 无），无数据缺失。当前无未补齐的断档（gaps 为空），后续成交数据正常。质量规则失败为 warn 级，属正常波动。

## 发现

- 22:20:57 UTC 发生 ConnectionClosedError 断连，1.755 秒后恢复 〔E6, E13〕
- 断连期间 ETH-USDT 有 3 笔成交，BTC-USDT 无成交 〔E11〕
- 22:20 之后到 22:38:30，BTC-USDT 2281 笔、ETH-USDT 1768 笔成交正常 〔E8〕
- 当前无未补齐的断档 〔E5, E14〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 失败率为 warn 级，属正常波动 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-09 22:38:30' AND exch_ts < '2026-12-10 22:38:30' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":4.4} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-09 22:38:30' AND ts < '2026-12-10 22:38:30' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",5,"2026-12-10T17:50:10.991000Z","2026-12-10T22:20:58.463000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E8 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, count() AS cnt FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 22:20:00' AND exch_ts < '2026-12-10 22:38:30' GROUP BY inst_id"}` | ok | {"columns":["inst_id","cnt"],"rows":[["ETH-USDT",1768],["BTC-USDT",2281]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":15.7} |
| E9 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT trade_date, inst_id, completeness, passed FROM reconcile_daily FINAL WHERE trade_date = '2026-12-10' ORDER BY inst_id"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["reconcile_daily"],"elapsed_ms":4.6} |
| E10 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT trade_date, count() AS cnt FROM reconcile_daily FINAL GROUP BY trade_date ORDER BY trade_date DESC LIMIT 10"}` | ok | {"columns":["trade_date","cnt"],"rows":[["2026-12-08",2]],"row_count":1,"truncated":false,"max_rows":20,"tables":["reconcile_daily"],"elapsed_ms":4.4} |
| E11 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, count() AS cnt FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 22:20:57' AND exch_ts < '2026-12-10 22:20:59' GROUP BY inst_id"}` | ok | {"columns":["inst_id","cnt"],"rows":[["ETH-USDT",3]],"row_count":1,"truncated":false,"max_rows":20,"tables":["trades"],"elapsed_ms":9.1} |
| E12 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, count() AS cnt, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 17:50:00' GROUP BY inst_id"}` | ok | {"columns":["inst_id","cnt","first_ts","last_ts"],"rows":[["ETH-USDT",33410,"2026-12-10T17:50:09.689000Z","2026-12-10T22:38:24.595000Z"],["BTC-USDT",68947,"2026-12-10T17:50:10.985000Z","2026-12-10T22: |
| E13 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT ts, kind, detail FROM collector_events WHERE ts >= '2026-12-10 22:20:00' AND ts < '2026-12-10 22:22:00' ORDER BY ts"}` | ok | {"columns":["ts","kind","detail"],"rows":[["2026-12-10T22:20:57.147000Z","disconnect","ConnectionClosedError"],["2026-12-10T22:20:58.463000Z","connect","wss://ws.okx.com/ws/v5/public"],["2026-12-10T22 |
| E14 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, detected_at FROM gaps FINAL WHERE inst_id IN ('BTC-USDT', 'ETH-USDT') AND status != 'filled' ORDER BY detected_at DESC LIMIT 10"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":20,"tables":["gaps"],"elapsed_ms":5.3} |
| E15 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, detected_at FROM gaps FINAL WHERE detected_at >= '2026-12-10 22:20:00' AND detected_at < '2026-12-10 22:22:00' ORDER BY detected_at"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":20,"tables":["gaps"],"elapsed_ms":2.3} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
