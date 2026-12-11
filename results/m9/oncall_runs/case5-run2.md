# 值班报告 case5-run2

- 触发：daily；交易日（UTC+8）：2026-12-08；时间：2026-12-11T21:43:59Z
- 模型：qwen3.7-flash；模型调用 7 次；token 输入 110,570、输出 3,291；费用 0.0247 元；耗时 42.2 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

交易日 2026-12-08 的数据完整，对账通过（completeness=1.0）。质量规则 trades_volume_jump 为 warn 级提示规则，日报中报告的 42,023 笔失败是多次运行失败行的累加值。其中前两次运行（22:27:35 和 22:27:44）因 quarantine_truncated 机制报告了 20443 笔失败（虚高），后续运行失败率恢复正常至约 0.03%-0.04%，属于 warn 级规则的正常提示范围，不构成事故。

## 发现

- 对账通过，数据完整。BTC-USDT 和 ETH-USDT 的 completeness 均为 1.0，passed 为 true。 〔E1, E2〕
- 所有成交来自 archive，ws_count 为 0，符合采集进程启动前的预期。 〔E5〕
- 前两次 trades_volume_jump 运行因 quarantine_truncated 报告 20443 笔失败（虚高），后续运行失败率降至约 0.03%-0.04%。 〔E10, E11〕
- BTC-USDT 成交量分布：P50=0.00021, P99=0.2645, P999=0.9475, max=15.78，极端值存在但属正常市场现象。 〔E13〕
- 当前无告警触发。 〔E4〕

## 观察项

- 采集进程于 2026-12-10T17:50 UTC 启动，2026-12-08 只有归档数据是预期的。
- 主机在 2026-12-08 期间无睡眠记录。
- trades_ts_disorder 失败率约 0.0001%，属于 warn 级规则的正常提示。

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-08"}` | ok | {"summary":{"day":"2026-12-08","generated_at":"2026-12-10T22:38:01+00:00","commit":"377969dc4a","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7999 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-07", "end": "2026-12-08"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-08","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",799987,"2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z"],["ETH-USDT","archive",346911,"2026-12-07 |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-07 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":4.9} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-07 16:00:00' AND ts < '2026-12-08 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":3.1} |
| E8 | host_power_log（rule） | `{"start": "2026-12-07T16:00:00Z", "end": "2026-12-08T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-07T16:00:00Z","end":"2026-12-08T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | quality_results（model） | `{"start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 100}` | ok | {"query":{"target":null,"rule":null,"passed":null,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":100,"failed_rows":3,"failed_rules":["trades.trades_ts_disorder","trades.trade |
| E10 | quality_results（model） | `{"end": "2026-12-10T22:38:30Z", "max_rows": 200, "start": "2026-12-07T16:00:00Z", "rule": "trades_volume_jump"}` | ok | {"query":{"target":null,"rule":"trades_volume_jump","passed":null,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":7,"failed_rows":7,"failed_rules":["trades.trades_volume_jump" |
| E11 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT started_at, rule, scope, checked_rows, failed_rows, passed, duration_ms, detail FROM dq_results WHERE started_at >= '2026-12-10 22:27:00' AND started_at < '2026-12-10 22:38:30' AND rule = 'trades_volume_jump' ORDER BY started_at"}` | ok | {"columns":["started_at","rule","scope","checked_rows","failed_rows","passed","duration_ms","detail"],"rows":[["2026-12-10T22:27:35.847000Z","trades_volume_jump","2026-12-08 [BTC-USDT]",799987,20443,0 |
| E12 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, size FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND inst_id = 'BTC-USDT' ORDER BY size DESC LIMIT 50"}` | ok | {"columns":["inst_id","size"],"rows":[["BTC-USDT","15.78313000"],["BTC-USDT","15.75154000"],["BTC-USDT","14.85253216"],["BTC-USDT","14.24369365"],["BTC-USDT","12.78720000"],["BTC-USDT","12.74482914"], |
| E13 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, quantileExact(0.5)(size) AS p50, quantileExact(0.99)(size) AS p99, quantileExact(0.999)(size) AS p999, max(size) AS max_size FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND inst_id = 'BTC-USDT' GROUP BY inst_id"}` | ok | {"columns":["inst_id","p50","p99","p999","max_size"],"rows":[["BTC-USDT","0.00021000","0.26453713","0.94751075","15.78313000"]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elaps |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
