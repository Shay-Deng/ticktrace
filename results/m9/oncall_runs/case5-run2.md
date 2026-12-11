# 值班报告 case5-run2

- 触发：daily；交易日（UTC+8）：2026-12-08；时间：2026-12-11T18:55:58Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 85,648、输出 4,046；费用 0.0204 元；耗时 47.7 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

2026-12-08 交易日数据完整，对账通过（完整率 1.0）。trades_volume_jump 规则失败 42,023 笔是 7 次运行失败行数之和，其中前 2 次运行因 quarantine_truncated 导致大量误报（各 20,443 笔，失败率 2.5554%），后续 5 次运行恢复正常（失败率约 0.03%-0.04%）。quarantine 截断是数据处理过程中的临时状态，非数据质量问题。trades_ts_disorder 仅失败 1 笔，完全正常。建议关注 quarantine 截断的触发条件，必要时调整 quarantine 大小限制。

## 发现

- 2026-12-08 交易日 BTC-USDT 和 ETH-USDT 对账均通过，完整率 1.0，所有数据来自 archive 〔E1, E2, E5〕
- trades_volume_jump 共运行 7 次，前 2 次因 quarantine_truncated 失败 20,443 笔（2.5554%），后续 5 次恢复正常（失败率约 0.03%-0.04%） 〔E9, E12〕
- 日报中的 42,023 是 7 次运行失败行数之和（20443×2 + 238×2 + 141×2 + 379 = 42023） 〔E9, E12〕
- trades_ts_disorder 仅失败 1 笔，失败率 0.0001%，完全正常 〔E3〕

## 观察项

- 采集进程从 2026-12-10 才开始，2026-12-08 只有归档数据，ws_count=0 是预期行为
- 主机在 2026-12-08 交易日期间无睡眠记录，无连接中断事件
- quarantine_truncated 只出现在前两次运行，后续运行自动恢复，可能是 quarantine 状态被清除
- 建议评估 quarantine 大小限制是否需要调整，避免未来出现类似截断

## 建议操作（只是建议，需人工确认后执行）

- 评估 quarantine 大小限制是否需要调整，避免 future 运行时出现 quarantine_truncated 导致的大量误报（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-08"}` | ok | {"summary":{"day":"2026-12-08","generated_at":"2026-12-10T22:38:01+00:00","commit":"377969dc4a","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7999 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-07", "end": "2026-12-08"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-08","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",799987,"2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z"],["ETH-USDT","archive",346911,"2026-12-07 |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-07 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":3.8} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-07 16:00:00' AND ts < '2026-12-08 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":3.0} |
| E8 | host_power_log（rule） | `{"start": "2026-12-07T16:00:00Z", "end": "2026-12-08T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-07T16:00:00Z","end":"2026-12-08T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | quality_results（model） | `{"end": "2026-12-10T22:38:30Z", "max_rows": 100, "rule": "trades_volume_jump", "start": "2026-12-07T16:00:00Z"}` | ok | {"query":{"target":null,"rule":"trades_volume_jump","passed":null,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":7,"failed_rows":7,"failed_rules":["trades.trades_volume_jump" |
| E10 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, quantileExact(0.5)(size) AS median_size, quantileExact(0.99)(size) AS p99_size, quantileExact(0.999)(size) AS p999_size, max(size) AS max_size FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' GROUP ` | ok | {"columns":["inst_id","median_size","p99_size","p999_size","max_size"],"rows":[["BTC-USDT","0.00021000","0.26453713","0.94751075","15.78313000"],["ETH-USDT","0.00535000","4.96620000","20.00000000","26 |
| E11 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, size, exch_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' AND inst_id = 'BTC-USDT' ORDER BY size DESC LIMIT 20"}` | ok | {"columns":["inst_id","size","exch_ts"],"rows":[["BTC-USDT","15.78313000","2026-12-08T00:11:32.948000Z"],["BTC-USDT","15.75154000","2026-12-08T13:57:33.331000Z"],["BTC-USDT","14.85253216","2026-12-08T |
| E12 | quality_results（model） | `{"end": "2026-12-10T22:38:30Z", "max_rows": 50, "rule": "trades_volume_jump", "start": "2026-12-01T00:00:00Z"}` | ok | {"query":{"target":null,"rule":"trades_volume_jump","passed":null,"start":"2026-12-01T00:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":7,"failed_rows":7,"failed_rules":["trades.trades_volume_jump" |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
