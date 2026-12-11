# 值班报告 case2-run1

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-11T21:35:01Z
- 模型：qwen3.7-flash；模型调用 15 次；token 输入 231,268、输出 7,069；费用 0.0519 元；耗时 79.9 秒；结束原因：forced:max_tokens

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09（UTC+8）全天数据缺失。根因是回补导入遗漏了这一天：archive 批次在 2026-12-10T17:43 UTC 导入时只覆盖了 2026-12-08（UTC+8）的数据，2026-12-09 未被包含。每日作业不会自动补上线前漏掉的日期。需要手动执行 reconcile 命令补回数据。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 1 天 |  |
| 缺失 UTC 时段 | 2026-12-08T16:00Z 至 2026-12-09T16:00Z |  |
| 缺失交易对 | BTC-USDT, ETH-USDT |  |

## 发现

- 交易日 2026-12-09（UTC+8）对应 UTC 2026-12-08T16:00Z 到 2026-12-09T16:00Z，trades 表中该时段零行成交。 〔E5, E17〕
- 没有 2026-12-09 的日报。 〔E1〕
- reconcile_status 只有 2026-12-08 和 2026-12-10 的对账记录，没有 2026-12-09 的记录。 〔E2, E12, E21〕
- catalog 显示 trades_first 为 2026-12-07T16:00Z（UTC+8 2026-12-08 开始），中间跳过了 2026-12-08T16:00Z 到 2026-12-09T16:00Z 这一天。 〔E9〕
- ingest_batches 显示 archive 导入发生在 2026-12-10T17:43-17:45 UTC，共 1,146,898 行，正好对应 2026-12-08（BTC-USDT 799,987 + ETH-USDT 346,911）。2026-12-09 的数据未被导入。 〔E13, E14, E16〕

## 观察项

- 质量规则 trades_volume_jump 和 trades_ts_disorder 在 2026-12-08 和 2026-12-10 有少量失败（warn 级），属于正常范围。
- 实时采集从 2026-12-10T17:50 UTC 开始，ws_count=0 在所有日期都是预期的。

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 下载 OKX 官方归档并补齐 2026-12-09 的交易数据
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09` — 生成 2026-12-09 的 1 分钟 K 线
- `ticktrace quality run --date 2026-12-09` — 运行质量规则检查
- `ticktrace report daily --day 2026-12-09 --out-dir reports/daily` — 生成 2026-12-09 的日报

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":8.1} |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-08 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.5} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.2} |
| E8 | host_power_log（rule） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | catalog（model） | `{}` | ok | {"crypto":[{"exchange":"okx","inst_id":"BTC-USDT","trades_first":"2026-12-07T16:00:00.113Z","trades_last":"2026-12-11T02:20:24.598Z","candles_first":"2026-12-07T16:00:00Z","candles_last":"2026-12-10T1 |
| E10 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-09 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",775407,"2026-12-09T16:00:00.082000Z","2026-12-10T15:59:59.249000Z"],["ETH-USDT","archive",344386,"2026-12-09 |
| E11 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",799987,"2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z"],["ETH-USDT","archive",346911,"2026-12-07 |
| E12 | reconcile_status（model） | `{"end": "2026-12-10", "start": "2026-12-07"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-10","inst_id":null,"passed":null},"row_count":4,"passed":4,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E13 | run_sql（model） | `{"max_rows": 30, "sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches WHERE target = 'trades' AND committed_at >= '2026-12-08 00:00:00' AND committed_at < '2026-12-11 00:00:00' ORDER BY committed_at"}` | ok | {"columns":["batch_id","source","target","status","committed_at","rows"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z",100000],["1098ed9cbf36f414","archive", |
| E14 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT source, count() AS batches, sum(rows) AS total_rows FROM ingest_batches WHERE target = 'trades' AND committed_at >= '2026-12-10 17:00:00' AND committed_at < '2026-12-10 18:00:00' GROUP BY source"}` | ok | {"columns":["source","batches","total_rows"],"rows":[["archive",151,14469193]],"row_count":1,"truncated":false,"max_rows":5,"tables":["ingest_batches"],"elapsed_ms":8.4} |
| E15 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT batch_id, source FROM ingest_batches WHERE target = 'trades' AND committed_at >= '2026-12-10 17:00:00' AND committed_at < '2026-12-10 18:00:00' LIMIT 5"}` | ok | {"columns":["batch_id","source"],"rows":[["0036a84b36fd8188","archive"],["0182e0fde1f49b73","archive"],["029e2fb2ef9e442d","archive"],["04fe5eeaab5439d0","archive"],["07a3e663467615e0","archive"]],"ro |
| E16 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT source, count() AS cnt, min(ingested_at) AS first_ingest, max(ingested_at) AS last_ingest FROM trades WHERE ingested_at >= '2026-12-10 17:00:00' AND ingested_at < '2026-12-10 18:00:00' GROUP BY source"}` | ok | {"columns":["source","cnt","first_ingest","last_ingest"],"rows":[["ws",2308,"2026-12-10T17:50:12.366000Z","2026-12-10T17:59:59.036000Z"],["rest",906,"2026-12-10T17:55:26.523000Z","2026-12-10T17:58:34. |
| E17 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT count() FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00'"}` | ok | {"columns":["count()"],"rows":[[0]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":6.4} |
| E18 | reconcile_status（model） | `{"end": "2026-12-10", "start": "2026-12-10"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-10","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E19 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, status, fill_method, from_id, to_id, detected_at, updated_at FROM gaps FINAL WHERE detected_at >= '2026-12-07 16:00:00' AND detected_at < '2026-12-11 00:00:00' ORDER BY detected_at LIMIT 20"}` | ok | {"columns":["inst_id","status","fill_method","from_id","to_id","detected_at","updated_at"],"rows":[["BTC-USDT","filled","rest",1105126598,1105127069,"2026-12-10T17:55:19.813000Z","2026-12-10T17:55:26. |
| E20 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 17:40:00' AND ts < '2026-12-10 18:00:00' GROUP BY kind, detail ORDER BY first_ts"}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",4,"2026-12-10T17:50:10.991000Z","2026-12-10T17:58:22.881000Z"],["connect","wss://ws.okx.com/ws/ |
| E21 | reconcile_status（model） | `{"end": "2026-12-11", "start": "2026-12-07"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-11","inst_id":null,"passed":null},"row_count":4,"passed":4,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
