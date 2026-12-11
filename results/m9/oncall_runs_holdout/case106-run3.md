# 值班报告 case106-run3

- 触发：daily；交易日（UTC+8）：2026-12-10；时间：2026-12-11T21:49:23Z
- 模型：qwen3.7-flash；模型调用 10 次；token 输入 158,382、输出 6,923；费用 0.0372 元；耗时 69.4 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

交易日 2026-12-10 数据完整，对账通过。ws_count=0 是因为实时采集从 2026-12-10 17:50 UTC 才开始，而该交易日的 UTC 窗口（2026-12-09T16:00:00Z 到 2026-12-10T16:00:00Z）在实时采集开始前，属于预期情况。质量规则 trades_volume_jump 和 trades_ts_disorder 失败率为 warn 级别，失败率分别为 0.0285% 和 0.0001%，属于正常范围。

## 发现

- BTC-USDT 和 ETH-USDT 对账均通过，completeness 为 1.0 〔E1, E2〕
- 无实时采集数据（ws_count=0），因为实时采集从 2026-12-10 17:50 UTC 才开始 〔E1, E2, E5〕
- 质量规则 trades_volume_jump 失败率 0.0285%，trades_ts_disorder 失败率 0.0001%，均为 warn 级别，属于正常范围 〔E3〕
- 无未填充的断档 〔E6〕
- 无 collector_events 〔E7〕
- 无主机睡眠记录 〔E8〕

## 观察项

- 质量规则 trades_volume_jump 和 trades_ts_disorder 每天会有万分之几的失败，属于 warn 级提示，不是事故
- 2026-12-09（UTC+8）交易日没有数据，可能是回补结束日期和每日作业开始日期之间的问题，需要补数据

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-10"}` | ok | {"summary":{"day":"2026-12-10","generated_at":"2026-12-11T02:19:31+00:00","commit":"2418abb78b","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7754 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-10"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-10","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-09T16:00:00Z", "end": "2026-12-11T16:00:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-09T16:00:00Z","end":"2026-12-11T16:00:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-09 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",775407,"2026-12-09T16:00:00.082000Z","2026-12-10T15:59:59.249000Z"],["ETH-USDT","archive",344386,"2026-12-09 |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-09 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":3.6} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-09 16:00:00' AND ts < '2026-12-10 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.8} |
| E8 | host_power_log（rule） | `{"start": "2026-12-09T16:00:00Z", "end": "2026-12-10T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-09T16:00:00Z","end":"2026-12-10T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | reconcile_status（model） | `{"start": "2026-12-08", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-11","inst_id":null,"passed":null},"row_count":4,"passed":4,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E10 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, inst_id, source, count() AS trades FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY trade_date, inst_id, source ORDER BY trade_date, inst_id, source"}` | ok | {"columns":["trade_date","inst_id","source","trades"],"rows":[["2026-12-10","BTC-USDT","archive",775407],["2026-12-10","ETH-USDT","archive",344386],["2026-12-11","BTC-USDT","ws",167995],["2026-12-11", |
| E11 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, inst_id, source, count() AS trades FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY trade_date, inst_id, source ORDER BY trade_date, inst_id, source"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":4.0} |
| E12 | reconcile_status（model） | `{"start": "2026-12-09", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-09","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E13 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT batch_id, source, target, status, committed_at FROM ingest_batches WHERE committed_at >= '2026-12-08 16:00:00' AND committed_at < '2026-12-11 16:00:00' ORDER BY committed_at"}` | ok | {"columns":["batch_id","source","target","status","committed_at"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z"],["1098ed9cbf36f414","archive","trades","comm |
| E14 | reconcile_status（model） | `{"start": "2026-12-08", "end": "2026-12-08"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-08","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E15 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT count() FROM trades WHERE toDate(exch_ts, 'Asia/Shanghai') = '2026-12-09'"}` | ok | {"columns":["count()"],"rows":[[0]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":4.3} |
| E16 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT batch_id, source, target, status, committed_at FROM ingest_batches ORDER BY committed_at LIMIT 5"}` | ok | {"columns":["batch_id","source","target","status","committed_at"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z"],["1098ed9cbf36f414","archive","trades","comm |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
