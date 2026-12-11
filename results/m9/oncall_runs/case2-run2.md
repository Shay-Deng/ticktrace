# 值班报告 case2-run2

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-11T18:45:21Z
- 模型：qwen3.7-flash；模型调用 12 次；token 输入 164,347、输出 5,266；费用 0.0371 元；耗时 63.5 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）

交易日 2026-12-09（UTC+8）完全缺失数据。trades 表、reconcile_daily、daily_report 均无该交易日记录。相邻交易日 2026-12-08 和 2026-12-10 均有 archive 来源的对账数据，2026-12-11 开始有 ws 实时采集数据。原因可能是回补结束日期与每日作业开始日期之间的间隙导致该交易日未被覆盖。需执行 reconcile 命令补齐。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 1 天 |  |
| 缺失 UTC 时段 | 2026-12-08T16:00:00Z 至 2026-12-09T16:00:00Z |  |
| 缺失交易对 | BTC-USDT, ETH-USDT |  |

## 发现

- 交易日 2026-12-09（UTC+8，对应 UTC 2026-12-08T16:00Z 到 2026-12-09T16:00Z）完全缺失数据：trades 表中无任何成交记录，reconcile_daily 中无对账记录，daily_report 不存在。相邻交易日 2026-12-08 和 2026-12-10 均有 archive 来源的数据，2026-12-11 有 ws/rest 实时数据。 〔E1, E2, E5, E10, E13, E15, E17〕
- 主机在 2026-12-08T16:00Z 到 2026-12-09T16:00Z 期间没有睡眠/唤醒记录，排除主机睡眠导致采集中断的可能。 〔E8〕
- collector_events 在该时段无任何事件，进一步确认采集进程未运行或数据未被写入。 〔E7〕
- 数据来源分布显示：2026-12-08 为 archive 导入（1,146,898 笔），2026-12-09 无数据，2026-12-10 为 archive 导入（1,119,793 笔），2026-12-11 为 ws（168,391 笔）+ rest（8,842 笔）。ws 实时采集从 2026-12-10T17:50Z 开始。 〔E17, E18〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 下载 OKX 官方归档并补齐 2026-12-09 交易日的断档
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09` — 生成 2026-12-09 的 1 分钟 K 线
- `ticktrace quality run --date 2026-12-09` — 运行质量规则检查
- `ticktrace report daily --day 2026-12-09 --out-dir reports/daily` — 生成日报

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":11.0} |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-08 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":4.4} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":3.5} |
| E8 | host_power_log（rule） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | catalog（model） | `{}` | ok | {"crypto":[{"exchange":"okx","inst_id":"BTC-USDT","trades_first":"2026-12-07T16:00:00.113Z","trades_last":"2026-12-11T02:20:24.598Z","candles_first":"2026-12-07T16:00:00Z","candles_last":"2026-12-10T1 |
| E10 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY trade_date ORDER BY trade_date"}` | ok | {"columns":["trade_date","cnt"],"rows":[["2026-12-08",1146898],["2026-12-10",1119793],["2026-12-11",177233]],"row_count":3,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":24.3} |
| E11 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT batch_id, source, target, status, rows, committed_at FROM ingest_batches WHERE committed_at >= '2026-12-07 16:00:00' AND committed_at < '2026-12-11 16:00:00' ORDER BY committed_at"}` | ok | {"columns":["batch_id","source","target","status","rows","committed_at"],"rows":[["a675f4a88528648a","archive","trades","committed",100000,"2026-12-10T17:43:01.146000Z"],["1098ed9cbf36f414","archive", |
| E12 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT source, count() AS cnt, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE ingested_at >= '2026-12-10T17:40:00' AND ingested_at < '2026-12-10T17:50:00' GROUP BY source"}` | ok | {"columns":["source","cnt","first_ts","last_ts"],"rows":[["archive",1146898,"2026-12-07T16:00:00.108000Z","2026-12-08T15:59:59.857000Z"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades |
| E13 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT inst_id, source, count() AS cnt, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":9.7} |
| E14 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, status, fill_method, from_id, to_id, detected_at, updated_at, filled_rows FROM gaps FINAL WHERE detected_at >= '2026-12-07 16:00:00' AND detected_at < '2026-12-11 16:00:00' ORDER BY detected_at"}` | ok | {"columns":["inst_id","status","fill_method","from_id","to_id","detected_at","updated_at","filled_rows"],"rows":[["BTC-USDT","filled","rest",1105126598,1105127069,"2026-12-10T17:55:19.813000Z","2026-1 |
| E15 | reconcile_status（model） | `{"end": "2026-12-10", "max_rows": 10, "start": "2026-12-07"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-10","inst_id":null,"passed":null},"row_count":4,"passed":4,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E16 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT source, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY source"}` | ok | {"columns":["source","cnt"],"rows":[["ws",168391],["rest",8842],["archive",2266691]],"row_count":3,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":13.4} |
| E17 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, source, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY trade_date, source ORDER BY trade_date, source"}` | ok | {"columns":["trade_date","source","cnt"],"rows":[["2026-12-08","archive",1146898],["2026-12-10","archive",1119793],["2026-12-11","ws",168391],["2026-12-11","rest",8842]],"row_count":4,"truncated":fals |
| E18 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT min(exch_ts) AS first_ws, max(exch_ts) AS last_ws FROM trades WHERE source = 'ws'"}` | ok | {"columns":["first_ws","last_ws"],"rows":[["2026-12-10T17:50:09.689000Z","2026-12-11T02:20:24.598000Z"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":12.9} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
