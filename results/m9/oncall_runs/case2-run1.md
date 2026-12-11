# 值班报告 case2-run1

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-11T18:44:12Z
- 模型：qwen3.7-flash；模型调用 14 次；token 输入 205,512、输出 5,637；费用 0.0456 元；耗时 69.4 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）

交易日 2026-12-09（UTC+8）完全缺失数据。原因是采集进程从 2026-12-10T17:50 UTC 才开始实时采集，历史数据由一次性回补导入，但回补只覆盖了 2026-12-08 和 2026-12-10 的数据，跳过了 2026-12-09。每日作业从上线当天起只处理"前一天"，不会自动补上线前漏掉的日期。这是一个需要补数据的事故。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 1 天 | E5, E9 |
| open 状态断档笔数 | 53640 笔 | E18 |
| archive 回补批次 | 163 个 | E13 |

## 发现

- 交易日 2026-12-09（UTC+8）完全缺失数据：trades 中无任何成交，reconcile_status 无对账记录，daily_report 不存在。 〔E5, E9, E1〕
- 采集进程从 2026-12-10T17:50 UTC 才开始运行，在此之前没有实时采集数据。 〔E17〕
- 所有 ingest_batches 都是 archive 来源，从 2026-12-10T17:43:01Z 开始导入，共 163 个批次、15,588,986 行。回补覆盖了 2026-12-08 和 2026-12-10 的数据，但跳过了 2026-12-09。 〔E13〕
- gaps 表中有 open 状态的断档未补齐：BTC-USDT 35,665 笔，ETH-USDT 17,975 笔，需要靠次日对账用归档兜底。 〔E18〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 的失败是 warn 级提示，失败率在万分之三左右，属于预期之内的正常现象。 〔E19〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 下载 OKX 官方归档并补齐 2026-12-09 的交易数据
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09` — 生成 2026-12-09 的 1 分钟 K 线
- `ticktrace quality run --date 2026-12-09` — 运行质量规则检查 2026-12-09 的数据质量
- `ticktrace report daily --day 2026-12-09 --out-dir reports/daily` — 生成 2026-12-09 的日报

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":6.8} |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-08 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.6} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.1} |
| E8 | host_power_log（rule） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | reconcile_status（model） | `{"end": "2026-12-11", "max_rows": 10, "start": "2026-12-07"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-11","inst_id":null,"passed":null},"row_count":4,"passed":4,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E10 | catalog（model） | `{}` | ok | {"crypto":[{"exchange":"okx","inst_id":"BTC-USDT","trades_first":"2026-12-07T16:00:00.113Z","trades_last":"2026-12-11T02:20:24.598Z","candles_first":"2026-12-07T16:00:00Z","candles_last":"2026-12-10T1 |
| E11 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY trade_date ORDER BY trade_date"}` | ok | {"columns":["trade_date","cnt"],"rows":[["2026-12-08",1146898],["2026-12-10",1119793],["2026-12-11",177233]],"row_count":3,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":14.5} |
| E12 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches WHERE target = 'trades' AND committed_at >= '2026-12-07 16:00:00' AND committed_at < '2026-12-11 16:00:00' ORDER BY committed_at"}` | ok | {"columns":["batch_id","source","target","status","committed_at","rows"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z",100000],["1098ed9cbf36f414","archive", |
| E13 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT source, count() AS batches, sum(rows) AS total_rows, min(committed_at) AS first_committed, max(committed_at) AS last_committed FROM ingest_batches WHERE target = 'trades' AND committed_at >= '2026-12-07 16:00:00' AND committed_at < '2026-12-11 16:00:00' GROUP BY source` | ok | {"columns":["source","batches","total_rows","first_committed","last_committed"],"rows":[["archive",163,15588986,"2026-12-10T17:43:01.146000Z","2026-12-11T02:19:17.740000Z"]],"row_count":1,"truncated": |
| E14 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY trade_date ORDER BY trade_date"}` | ok | {"columns":["trade_date","cnt"],"rows":[["2026-12-08",1146898],["2026-12-10",1119793],["2026-12-11",177233]],"row_count":3,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":14.8} |
| E15 | reconcile_status（model） | `{"end": "2026-12-10", "max_rows": 10, "start": "2026-12-07"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-10","inst_id":null,"passed":null},"row_count":4,"passed":4,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E16 | host_power_log（model） | `{"end": "2026-12-10T16:00:00Z", "max_events": 20, "start": "2026-12-07T16:00:00Z"}` | ok | {"query":{"start":"2026-12-07T16:00:00Z","end":"2026-12-10T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E17 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 17:00:00' AND ts < '2026-12-11 02:30:00' GROUP BY kind, detail ORDER BY first_ts"}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",9,"2026-12-10T17:50:10.991000Z","2026-12-11T02:19:41.531000Z"],["connect","wss://ws.okx.com/ws/ |
| E18 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows FROM gaps FINAL WHERE detected_at >= '2026-12-07 16:00:00' AND detected_at < '2026-12-11 16:00:00' GROUP BY inst_id, status, fill_method ORDER BY in` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows"],"rows":[["BTC-USDT","open","",1,35665,0],["BTC-USDT","filled","rest",6,6066,6066],["ETH-USDT","open","",1,17975,0],["ET |
| E19 | quality_results（model） | `{"end": "2026-12-11T02:25:00Z", "max_rows": 10, "passed": false, "start": "2026-12-08T16:00:00Z"}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
