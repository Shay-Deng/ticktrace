# 值班报告 case2-run1

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-12T03:55:59Z
- 模型：qwen3.7-flash；模型调用 15 次；token 输入 206,260、输出 25,951；费用 0.0620 元；耗时 240.4 秒；结束原因：failed:max_tokens

## 结论

- 状态：**agent_failed**；类别：unknown（原因不明）
- 严重度：**info**（规则 info，模型 info）

Agent 未能给出结论：failed:max_tokens。下面是已取得的证据，需要人工排查。

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":9.8} |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-08 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":4.3} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":4.1} |
| E8 | host_power_log（rule） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, inst_id, source, count() AS trades FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY trade_date, inst_id, source ORDER BY trade_date, inst_id, source"}` | ok | {"columns":["trade_date","inst_id","source","trades"],"rows":[["2026-12-08","BTC-USDT","archive",799987],["2026-12-08","ETH-USDT","archive",346911],["2026-12-10","BTC-USDT","archive",775407],["2026-12 |
| E10 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches WHERE committed_at >= '2026-12-08 16:00:00' AND committed_at < '2026-12-10 16:00:00' ORDER BY committed_at"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["ingest_batches"],"elapsed_ms":7.4} |
| E11 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches ORDER BY committed_at DESC LIMIT 20"}` | ok | {"columns":["batch_id","source","target","status","committed_at","rows"],"rows":[["fdce7b6a4cccab90","baostock","ashare_adj_factor","committed","2026-12-11T02:19:24.295000Z",0],["3e386c97e0994eec","ba |
| E12 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches WHERE source = 'archive' AND target = 'trades' ORDER BY committed_at DESC LIMIT 30"}` | ok | {"columns":["batch_id","source","target","status","committed_at","rows"],"rows":[["1b4b4dda4353f1da","archive","trades","committed","2026-12-11T02:19:17.740000Z",44386],["d5f650af70f572c9","archive"," |
| E13 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches WHERE source = 'archive' AND target = 'trades' ORDER BY committed_at ASC LIMIT 50"}` | ok | {"columns":["batch_id","source","target","status","committed_at","rows"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z",100000],["1098ed9cbf36f414","archive", |
| E14 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT min(ingested_at) AS first_ingested, max(ingested_at) AS last_ingested FROM trades WHERE source = 'archive'"}` | ok | {"columns":["first_ingested","last_ingested"],"rows":[["2026-12-10T17:43:01.022000Z","2026-12-11T02:19:17.686000Z"]],"row_count":1,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":10.8 |
| E15 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT source, count() AS cnt, min(ingested_at) AS first_ingested, max(ingested_at) AS last_ingested FROM trades GROUP BY source ORDER BY source"}` | ok | {"columns":["source","cnt","first_ingested","last_ingested"],"rows":[["ws",168391,"2026-12-10T17:50:12.366000Z","2026-12-11T02:20:06.383000Z"],["rest",8842,"2026-12-10T17:55:26.523000Z","2026-12-11T00 |
| E16 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, inst_id, count() AS trades FROM trades WHERE exch_ts >= '2026-12-01 16:00:00' AND exch_ts < '2026-12-12 16:00:00' GROUP BY trade_date, inst_id ORDER BY trade_date, inst_id"}` | ok | {"columns":["trade_date","inst_id","trades"],"rows":[["2026-12-08","BTC-USDT",799987],["2026-12-08","ETH-USDT",346911],["2026-12-10","BTC-USDT",775407],["2026-12-10","ETH-USDT",344386],["2026-12-11"," |
| E17 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades WHERE source = 'archive' AND inst_id = 'BTC-USDT'"}` | ok | {"columns":["first_exch","last_exch"],"rows":[["2026-12-07T16:00:00.113000Z","2026-12-10T15:59:59.249000Z"]],"row_count":1,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":7.4} |
| E18 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades WHERE source = 'archive' AND inst_id = 'ETH-USDT'"}` | ok | {"columns":["first_exch","last_exch"],"rows":[["2026-12-07T16:00:00.108000Z","2026-12-10T15:59:59.708000Z"]],"row_count":1,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":7.8} |
| E19 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT count() AS cnt FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00'"}` | ok | {"columns":["cnt"],"rows":[[0]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":10.0} |
| E20 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT trade_date, inst_id, archive_count, db_count, completeness, passed FROM reconcile_daily WHERE trade_date >= '2026-12-07' AND trade_date <= '2026-12-11' ORDER BY trade_date, inst_id"}` | ok | {"columns":["trade_date","inst_id","archive_count","db_count","completeness","passed"],"rows":[["2026-12-08","BTC-USDT",799987,799987,1.0,1],["2026-12-08","ETH-USDT",346911,346911,1.0,1],["2026-12-10" |
| E21 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, detected_at FROM gaps FINAL WHERE detected_at >= '2026-12-07 16:00:00' AND detected_at < '2026-12-11 16:00:00' ORDER BY detected_at LIMIT 30"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","filled_rows","detected_at"],"rows":[["BTC-USDT",1105126598,1105127069,"filled","rest",472,"2026-12-10T17:55:19.813000Z"],["ETH-USDT",905 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
