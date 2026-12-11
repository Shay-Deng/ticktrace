# 值班报告 case103-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T21:55:04Z
- 模型：qwen3.7-flash；模型调用 9 次；token 输入 135,638、输出 4,174；费用 0.0305 元；耗时 48.1 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

12-10 23:00 UTC 附近采集器发生了 3 次 pong_timeout 导致的连接断开，但每次断线都非常短暂（几秒到十几秒），且都迅速恢复了。断线期间的成交通过 REST 补档已经完整覆盖，BTC-USDT 和 ETH-USDT 的 trade_id 均连续，没有数据缺失。gaps 表中没有未补齐的断档（status != 'filled' 的记录为 0）。质量规则中 trades_ts_disorder 和 trades_volume_jump 有少量失败，但均为 warn 级规则，属于正常提示。对账记录尚未生成是因为每日作业还未运行（当前时间 2026-12-11T00:30:00Z，每日作业在 UTC+8 的 10:00 即 UTC 02:00 才处理前一天）。

## 发现

- 2026-12-10T23:00:12Z 到 2026-12-11T00:22:45Z 期间发生了 3 次 pong_timeout 断线，每次持续几秒到十几秒，均迅速恢复。 〔E6, E8〕
- 所有断线时段的成交通过 REST 补档已完整覆盖，trade_id 连续无缺失。第一次断线（23:00:12-23:00:16）BTC-USDT 412 笔、ETH-USDT 129 笔；第二次断线（00:18:34-00:18:47）BTC-USDT 55 笔、ETH-USDT 28 笔；第三次断线（00:22:43-00:22:47）BTC-USDT 25 笔、ETH-USDT 1 笔。 〔E11, E12, E13, E14, E15〕
- gaps 表中没有未补齐的断档（status != 'filled' 的记录为 0）。 〔E5〕
- trades_ts_disorder 和 trades_volume_jump 为 warn 级规则，少量失败属正常提示，不构成事故。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":5.7} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT ts, kind, detail FROM collector_events WHERE ts >= '2026-12-10 22:50:00' AND ts < '2026-12-11 00:30:00' ORDER BY ts"}` | ok | {"columns":["ts","kind","detail"],"rows":[["2026-12-10T23:00:12.580000Z","disconnect","pong_timeout"],["2026-12-10T23:00:13.320000Z","disconnect","pong_timeout"],["2026-12-10T23:00:13.489000Z","connec |
| E9 | get_trades（model） | `{"end": "2026-12-11T00:23:00Z", "exchange": "okx", "inst_id": "BTC-USDT", "max_rows": 50, "start": "2026-12-10T22:59:00Z"}` | ok | {"query":{"inst_id":"BTC-USDT","exchange":"okx","start":"2026-12-10T22:59:00Z","end":"2026-12-11T00:23:00Z"},"rows":[{"trade_id":1105207058,"exch_ts":"2026-12-10T22:59:00.126Z","price":"46979.00000000 |
| E10 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-10T22:59:00' AND exch_ts < '2026-12-11T00:23:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt"],"rows":[["BTC-USDT","ws",29955],["BTC-USDT","rest",2710],["ETH-USDT","ws",13703],["ETH-USDT","rest",1091]],"row_count":4,"truncated":false,"max_rows":50,"tables": |
| E11 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-10T23:00:12' AND exch_ts < '2026-12-10T23:00:16' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt"],"rows":[["BTC-USDT","ws",9],["BTC-USDT","rest",403],["ETH-USDT","ws",36],["ETH-USDT","rest",93]],"row_count":4,"truncated":false,"max_rows":50,"tables":["trades"] |
| E12 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, min(trade_id) AS first_id, max(trade_id) AS last_id, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-10T23:00:12' AND exch_ts < '2026-12-10T23:00:16' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","first_id","last_id","cnt"],"rows":[["BTC-USDT",1105207495,1105207906,412],["ETH-USDT",905737334,905737462,129]],"row_count":2,"truncated":false,"max_rows":50,"tables":["trades"] |
| E13 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, count() AS cnt, max(trade_id) - min(trade_id) + 1 AS id_range FROM trades WHERE exch_ts >= '2026-12-10T23:00:12' AND exch_ts < '2026-12-10T23:00:16' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","cnt","id_range"],"rows":[["BTC-USDT",412,412],["ETH-USDT",129,129]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":14.7} |
| E14 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, count() AS cnt, max(trade_id) - min(trade_id) + 1 AS id_range FROM trades WHERE exch_ts >= '2026-12-11T00:18:34' AND exch_ts < '2026-12-11T00:18:47' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","cnt","id_range"],"rows":[["BTC-USDT",55,55],["ETH-USDT",28,28]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":6.8} |
| E15 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, count() AS cnt, max(trade_id) - min(trade_id) + 1 AS id_range FROM trades WHERE exch_ts >= '2026-12-11T00:22:43' AND exch_ts < '2026-12-11T00:22:47' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","cnt","id_range"],"rows":[["BTC-USDT",25,25],["ETH-USDT",1,1]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":11.3} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
