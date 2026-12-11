# 值班报告 case5-run2

- 触发：daily；交易日（UTC+8）：2026-12-08；时间：2026-12-11T19:16:36Z
- 模型：qwen3.7-flash；模型调用 5 次；token 输入 71,773、输出 2,612；费用 0.0164 元；耗时 30.4 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

2026-12-08 数据完整，对账通过。trades_volume_jump 和 trades_ts_disorder 均为 warn 级提示规则，最新运行失败率分别为 0.03% 和 0.0001%，属预期范围。日报中 42,023 是 7 次运行失败行累加之和（含 2 次 quarantine_truncated 导致的临时高失败），非当日实际异常笔数。早期高失败率由 quarantine 截断引起，后续运行已恢复正常。

## 发现

- BTC-USDT 和 ETH-USDT 对账 completeness=1.0，passed=true，数据完整。 〔E1, E2〕
- trades_volume_jump 最新运行（T22:37:58）失败率 379/1146898=0.03%，BTC 单次 238/799987=0.03%，ETH 141/346911=0.04%，均低于 1%，属 warn 级预期范围。 〔E10〕
- trades_ts_disorder 最新运行失败率 1/1146898=0.0001%，属 warn 级预期范围。 〔E3〕
- 日报 42023 = 20443+20443+238+238+141+141+379，是 7 次运行失败行累加，非实际异常笔数。 〔E10〕
- 两次运行（T22:27:35, T22:27:44）因 quarantine_truncated 导致失败率 2.5554%，后续运行恢复正常。 〔E10〕

## 观察项

- 该交易日所有数据来自 archive 源，ws_count=0 是预期的（采集进程 2026-12-10 才启动）。
- quarantine_truncated 表明 quarantine 表在处理大数据量时被截断，建议检查 quarantine 表的容量限制。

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
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-07 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.9} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-07 16:00:00' AND ts < '2026-12-08 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.4} |
| E8 | host_power_log（rule） | `{"start": "2026-12-07T16:00:00Z", "end": "2026-12-08T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-07T16:00:00Z","end":"2026-12-08T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | quality_results（model） | `{"start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 100}` | ok | {"query":{"target":null,"rule":null,"passed":null,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":100,"failed_rows":3,"failed_rules":["trades.trades_ts_disorder","trades.trade |
| E10 | quality_results（model） | `{"rule": "trades_volume_jump", "start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 100}` | ok | {"query":{"target":null,"rule":"trades_volume_jump","passed":null,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":7,"failed_rows":7,"failed_rules":["trades.trades_volume_jump" |
| E11 | run_sql（model） | `{"sql": "SELECT count() AS cnt FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND inst_id = 'BTC-USDT' AND source = 'archive'", "max_rows": 10}` | ok | {"columns":["cnt"],"rows":[[799987]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":6.5} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
