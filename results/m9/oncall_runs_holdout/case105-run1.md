# 值班报告 case105-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T21:50:34Z
- 模型：qwen3.7-flash；模型调用 15 次；token 输入 242,825、输出 4,991；费用 0.0526 元；耗时 62.6 秒；结束原因：failed:max_tokens

## 结论

- 状态：**agent_failed**；类别：unknown（原因不明）
- 严重度：**info**（规则 info，模型 info）

Agent 未能给出结论：failed:max_tokens。下面是已取得的证据，需要人工排查。

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T02:25:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T02:25:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 02:25:00' AND exch_ts < '2026-12-11 02:25:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T02:19 |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 02:25:00' AND ts < '2026-12-11 02:25:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",9,"2026-12-10T17:50:10.991000Z","2026-12-11T02:19:41.531000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T02:25:00Z", "end": "2026-12-11T02:25:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T02:25:00Z","end":"2026-12-11T02:25:00Z","min_minutes":10},"counts":{"sleep":37,"wake":6,"darkwake":31},"asleep_periods":[{"start":"2026-12-11T00:38:04Z","end":null,"hours |
| E8 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, count() AS trade_count, min(exch_ts) AS first_exch_ts, max(exch_ts) AS last_exch_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":10.3} |
| E9 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, toDate(exch_ts) AS trade_date_utc, count() AS trade_count, min(exch_ts) AS first_exch_ts, max(exch_ts) AS last_exch_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY inst_id, toDate(exch_ts) ORDER BY inst_id, t` | ok | {"columns":["inst_id","trade_date_utc","trade_count","first_exch_ts","last_exch_ts"],"rows":[["BTC-USDT","2026-12-07",296731,"2026-12-07T16:00:00.113000Z","2026-12-07T23:59:59.993000Z"],["BTC-USDT","2 |
| E10 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, exch_ts, recv_ts, source, ingested_at FROM trades WHERE (exch_ts >= '2026-12-08 15:59:50' AND exch_ts <= '2026-12-08 16:00:10') OR (exch_ts >= '2026-12-09 15:59:50' AND exch_ts <= '2026-12-09 16:00:10') ORDER BY inst_id, exch_ts LIMIT 20"}` | ok | {"columns":["inst_id","exch_ts","recv_ts","source","ingested_at"],"rows":[["BTC-USDT","2026-12-08T15:59:50.065000Z","2026-12-10T17:40:49.329939Z","archive","2026-12-10T17:43:05.683000Z"],["BTC-USDT"," |
| E11 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, exch_ts, recv_ts, source, ingested_at FROM trades WHERE (exch_ts >= '2026-12-09 15:59:50' AND exch_ts <= '2026-12-09 16:00:10') ORDER BY inst_id, exch_ts LIMIT 20"}` | ok | {"columns":["inst_id","exch_ts","recv_ts","source","ingested_at"],"rows":[["BTC-USDT","2026-12-09T16:00:00.082000Z","2026-12-11T02:19:04.702113Z","archive","2026-12-11T02:19:08.748000Z"],["BTC-USDT"," |
| E12 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, source, count() AS cnt, min(ingested_at) AS first_ingested, max(ingested_at) AS last_ingested FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":3.4} |
| E13 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT batch_id, source, target, status, committed_at FROM ingest_batches WHERE committed_at >= '2026-12-10 00:00:00' AND committed_at < '2026-12-11 00:00:00' ORDER BY committed_at LIMIT 20"}` | ok | {"columns":["batch_id","source","target","status","committed_at"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z"],["1098ed9cbf36f414","archive","trades","comm |
| E14 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT source, count() AS cnt, min(ingested_at) AS first_ingested, max(ingested_at) AS last_ingested FROM trades WHERE ingested_at < '2026-12-10T17:50:00' GROUP BY source"}` | ok | {"columns":["source","cnt","first_ingested","last_ingested"],"rows":[["archive",1146898,"2026-12-10T17:43:01.022000Z","2026-12-10T17:45:44.367000Z"]],"row_count":1,"truncated":false,"max_rows":10,"tab |
| E15 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, source, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch, count() AS cnt FROM trades WHERE ingested_at < '2026-12-10T17:50:00' GROUP BY inst_id, source ORDER BY inst_id"}` | ok | {"columns":["inst_id","source","first_exch","last_exch","cnt"],"rows":[["BTC-USDT","archive","2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z",799987],["ETH-USDT","archive","2026-12-07T16:00 |
| E16 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, source, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch, count() AS cnt FROM trades WHERE ingested_at >= '2026-12-10T17:50:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","first_exch","last_exch","cnt"],"rows":[["BTC-USDT","ws","2026-12-10T17:50:10.985000Z","2026-12-11T02:20:24.598000Z",114475],["BTC-USDT","rest","2026-12-10T17:52:10.6270 |
| E17 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, count() AS candle_count, min(ts) AS first_ts, max(ts) AS last_ts FROM candles_1m WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY inst_id"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["candles_1m"],"elapsed_ms":9.6} |
| E18 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, count() AS candle_count, min(ts) AS first_ts, max(ts) AS last_ts FROM candles_1m GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","candle_count","first_ts","last_ts"],"rows":[["BTC-USDT",2880,"2026-12-07T16:00:00Z","2026-12-10T15:59:00Z"],["ETH-USDT",2880,"2026-12-07T16:00:00Z","2026-12-10T15:59:00Z"]],"row |
| E19 | daily_report（model） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E20 | daily_report（model） | `{"day": "2026-12-10"}` | ok | {"summary":{"day":"2026-12-10","generated_at":"2026-12-11T02:19:31+00:00","commit":"2418abb78b","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7754 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
