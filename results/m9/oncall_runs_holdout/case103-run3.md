# 值班报告 case103-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T23:03:16Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 70,027、输出 10,188；费用 0.0222 元；耗时 97.9 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

12-10 23:00 UTC 起的 pong_timeout 断线期间成交已全部补齐。三条断线分别发生在 23:00、00:18、00:22 UTC，每次断线后采集器自动重连并触发 REST 补档。gaps 表 6 条记录（BTC 3 条、ETH 3 条）状态均为 filled，累计补齐 9,936 笔成交。主机虽有 Clamshell Sleep 但未影响数据采集完整性。质量规则 warn 级失败属正常范围，无告警触发。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 断线次数 | 3 次 |  |
| 断线起止时间 | 2026-12-10T23:00:12Z 至 2026-12-11T00:22:45Z UTC |  |
| 补齐成交笔数 | 9936 笔 |  |
| BTC-USDT 补齐笔数 | 5401 笔 |  |
| ETH-USDT 补齐笔数 | 4535 笔 |  |

## 发现

- 23:00-00:22 UTC 期间发生 3 次 pong_timeout 断线，每次均在 1-2 分钟内恢复连接 〔E12〕
- 所有断档已通过 REST 补档补齐，gaps 表无 open/partial/error 状态记录 〔E10〕
- 断线期间成交数据完整，BTC-USDT 补齐 5,401 笔，ETH-USDT 补齐 4,535 笔，合计 9,936 笔 〔E10〕
- 主机在 00:03-00:22 UTC 有多次短时 Clamshell Sleep，但采集进程仍正常记录重连事件 〔E7〕
- 质量规则 trades_ts_disorder 和 trades_volume_jump 为 warn 级，失败率低于 0.03%，属正常波动 〔E2〕
- 当前无 firing 或 pending 告警 〔E3〕

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":5.8} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, count() AS trades_count FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10T23:00:00' AND exch_ts < '2026-12-11T00:30:00' GROUP BY inst_id"}` | ok | {"columns":["inst_id","trades_count"],"rows":[["ETH-USDT",14349],["BTC-USDT",32933]],"row_count":2,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":6.8} |
| E9 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-10T23:00:00' AND exch_ts < '2026-12-11T00:30:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt"],"rows":[["BTC-USDT","ws",32933],["BTC-USDT","rest",2473],["ETH-USDT","ws",14349],["ETH-USDT","rest",961]],"row_count":4,"truncated":false,"max_rows":50,"tables":[ |
| E10 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, status, fill_method, from_id, to_id, detected_at, updated_at, filled_rows, to_id - from_id + 1 AS missing_count FROM gaps FINAL WHERE detected_at >= '2026-12-10T22:00:00' ORDER BY inst_id, detected_at"}` | ok | {"columns":["inst_id","status","fill_method","from_id","to_id","detected_at","updated_at","filled_rows","missing_count"],"rows":[["BTC-USDT","filled","rest",1105204367,1105207897,"2026-12-10T23:00:15. |
| E11 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT trade_date, inst_id, completeness, passed, ws_count, archive_count, db_count, missing FROM reconcile_daily FINAL WHERE trade_date >= '2026-12-10' ORDER BY trade_date, inst_id"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["reconcile_daily"],"elapsed_ms":8.5} |
| E12 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT ts, kind, detail FROM collector_events WHERE ts >= '2026-12-10T22:50:00' AND ts < '2026-12-11T00:30:00' ORDER BY ts"}` | ok | {"columns":["ts","kind","detail"],"rows":[["2026-12-10T23:00:12.580000Z","disconnect","pong_timeout"],["2026-12-10T23:00:13.320000Z","disconnect","pong_timeout"],["2026-12-10T23:00:13.489000Z","connec |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
