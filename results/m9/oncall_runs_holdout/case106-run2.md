# 值班报告 case106-run2

- 触发：daily；交易日（UTC+8）：2026-12-10；时间：2026-12-11T21:48:32Z
- 模型：qwen3.7-flash；模型调用 9 次；token 输入 140,284、输出 4,908；费用 0.0320 元；耗时 50.8 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

交易日 2026-12-10（UTC+8）数据完整，对账通过（completeness=1.0），质量规则失败为 warn 级且失败率极低（trades_volume_jump 0.0285%、trades_ts_disorder 0.0001%），属于正常现象。该交易日在实时采集开始时间（2026-12-10T17:50Z）之前，ws_count=0 为预期行为，数据由归档导入补齐。

## 发现

- 对账通过，BTC-USDT 和 ETH-USDT 的 completeness 均为 1.0，archive_count 与 db_count 一致 〔E1, E2〕
- 质量规则 trades_volume_jump 失败 319/1119793=0.0285%，trades_ts_disorder 失败 1/1119793=0.0001%，均为 warn 级，符合手册所述万分之几的正常范围 〔E3, E10〕
- 无未处理的断档发生在该交易日内；gaps 中的 open/partial 断档 detected_at 均在 2026-12-11T02:19Z 之后，超出检查窗口 〔E6, E13〕
- 主机无睡眠记录，采集进程未被挂起 〔E8〕
- 实时采集从 2026-12-10T17:50Z 开始，该交易日（UTC 2026-12-09T16:00Z~2026-12-10T16:00Z）在采集启动前，ws_count=0 为预期 〔E5, E9〕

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
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-09 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":4.5} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-09 16:00:00' AND ts < '2026-12-10 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":3.6} |
| E8 | host_power_log（rule） | `{"start": "2026-12-09T16:00:00Z", "end": "2026-12-10T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-09T16:00:00Z","end":"2026-12-10T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","ws",167995,"2026-12-10T17:50:10.985000Z","2026-12-11T15:59:59.149000Z"],["BTC-USDT","rest",206066,"2026-12-10T17:52:1 |
| E10 | quality_results（model） | `{"start": "2026-12-09T16:00:00Z", "end": "2026-12-11T16:00:00Z", "passed": false, "max_rows": 50}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-09T16:00:00Z","end":"2026-12-11T16:00:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E11 | run_sql（model） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-09 16:00:00' AND ts < '2026-12-11 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 50}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",10,"2026-12-10T17:50:10.991000Z","2026-12-11T15:22:00.616000Z"],["connect","wss://ws.okx.com/ws |
| E12 | run_sql（model） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows FROM gaps FINAL WHERE detected_at >= '2026-12-09 16:00:00' AND detected_at < '2026-12-11 16:00:00' GROUP BY inst_id, status, fill_method ORDER BY inst_id, status", ` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows"],"rows":[["BTC-USDT","open","error",1,35665,0],["BTC-USDT","filled","rest",6,6066,6066],["BTC-USDT","partial","rest",1,2 |
| E13 | run_sql（model） | `{"sql": "SELECT inst_id, status, fill_method, from_id, to_id, detected_at, updated_at FROM gaps FINAL WHERE detected_at >= '2026-12-09 16:00:00' AND detected_at < '2026-12-11 16:00:00' AND (status = 'open' OR status = 'partial') ORDER BY detected_at", "max_rows": 50}` | ok | {"columns":["inst_id","status","fill_method","from_id","to_id","detected_at","updated_at"],"rows":[["BTC-USDT","open","error",1105246138,1105281802,"2026-12-11T02:19:03.404000Z","2026-12-11T15:21:57.6 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
