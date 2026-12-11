# 值班报告 case6-run2

- 触发：daily；交易日（UTC+8）：2026-12-10；时间：2026-12-11T22:27:18Z
- 模型：qwen3.7-flash；模型调用 1 次；token 输入 11,046、输出 3,416；费用 0.0049 元；耗时 31.5 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

交易日 2026-12-10 数据完整，对账通过（BTC-USDT 和 ETH-USDT completeness=1.0）。ws_count=0 是预期的，因为实时采集从 2026-12-10 17:50 UTC 才开始，而该交易日 UTC 窗口为 2026-12-09T16:00Z 至 2026-12-10T16:00Z，完全在采集启动之前。质量规则 trades_volume_jump（319/1119793=0.0285%）和 trades_ts_disorder（1/1119793=0.0001%）均为 warn 级，失败率在万分之几的正常范围内，属于预期内的提示。无断档、无告警触发。

## 发现

- 对账通过，completeness=1.0，所有成交来自 archive 〔E1, E2〕
- ws_count=0 是预期的，因为实时采集尚未开始（2026-12-10 17:50 UTC 启动） 〔E1, E5〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 均为 warn 级，失败率极低（0.0285% 和 0.0001%），属于正常范围 〔E3〕
- 无未处理的断档 〔E6〕
- 无告警触发 〔E4〕

## 观察项

- trades_volume_jump 和 trades_ts_disorder 是 warn 级提示规则，每天有万分之几的失败是正常的（见手册常见问题 4）
- collector_events 在该时间段为空，因为实时采集尚未开始
- host_power_log 显示主机无睡眠记录

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-10"}` | ok | {"summary":{"day":"2026-12-10","generated_at":"2026-12-11T02:19:31+00:00","commit":"2418abb78b","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7754 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-10"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-10","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-09T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-09T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-09 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",775407,"2026-12-09T16:00:00.082000Z","2026-12-10T15:59:59.249000Z"],["ETH-USDT","archive",344386,"2026-12-09 |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-09 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":4.2} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-09 16:00:00' AND ts < '2026-12-10 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.9} |
| E8 | host_power_log（rule） | `{"start": "2026-12-09T16:00:00Z", "end": "2026-12-10T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-09T16:00:00Z","end":"2026-12-10T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
