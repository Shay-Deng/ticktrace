# 值班报告 case2-run3

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-11T21:21:18Z
- 模型：qwen3.7-flash；模型调用 12 次；token 输入 158,462、输出 4,739；费用 0.0355 元；耗时 57.2 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09（UTC+8）整日数据缺失。trades 表中无任何成交记录，reconcile_daily 中无对账记录，daily_report 中无日报。archive 数据覆盖范围为 2026-12-07T16:00Z ~ 2026-12-10T15:59Z，跳过了 2026-12-08T16:00Z ~ 2026-12-09T16:00Z 整个区间。两个交易对 BTC-USDT 和 ETH-USDT 均受影响，分别缺失约 35,665 笔和 17,975 笔成交（open gaps）。需要手动执行 reconcile 命令下载官方归档并补齐。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 2026-12-09 day |  |
| 缺失时段 | 2026-12-08T16:00:00Z ~ 2026-12-09T16:00:00Z UTC |  |
| BTC-USDT 缺失笔数 | 35665 trades |  |
| ETH-USDT 缺失笔数 | 17975 trades |  |
| 受影响交易对数量 | 2 inst_id |  |

## 发现

- 2026-12-09 交易日在 trades 表中没有任何成交数据 〔E5, E11〕
- 2026-12-09 交易日没有对账记录（reconcile_daily 中无这一天） 〔E2, E21〕
- 2026-12-09 没有日报 〔E1〕
- archive 数据覆盖范围为 2026-12-07T16:00Z ~ 2026-12-10T15:59Z，跳过了 2026-12-08T16:00Z ~ 2026-12-09T16:00Z 整个区间 〔E15, E20〕
- 存在两个 open 状态的 gaps，BTC-USDT 缺失 35,665 笔，ETH-USDT 缺失 17,975 笔，detected_at 均为 2026-12-11T02:19:03Z 〔E16, E17〕
- 主机在缺失时段内没有睡眠记录，collector_events 也无事件，排除主机睡眠导致的中断 〔E8, E7〕
- 当前无告警触发 〔E4〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率极低（万分之几），属于预期之内的提示，不构成事故 〔E3〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 执行 reconcile 命令下载 OKX 官方归档并补齐 2026-12-09 交易日数据
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09` — 补齐后生成 K 线和日报
- `ticktrace quality run --date 2026-12-09` — 运行质量规则检查
- `ticktrace report daily --day 2026-12-09 --out-dir reports/daily` — 生成日报

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":15.0} |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-08 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":5.4} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":3.4} |
| E8 | host_power_log（rule） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT trade_date, inst_id, count() AS trades FROM trades WHERE toDate(exch_ts, 'Asia/Shanghai') IN ('2026-12-08', '2026-12-09', '2026-12-10') GROUP BY trade_date, inst_id ORDER BY trade_date, inst_id"}` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier `trade_date` in scope SELECT trade_date, inst_id, count() AS trades FROM trades WHERE toDate(exch_ts, 'Asia/Shanghai') IN ('2026-12-08', '2 |
| E10 | reconcile_status（model） | `{"end": "2026-12-10", "max_rows": 20, "start": "2026-12-07"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-10","inst_id":null,"passed":null},"row_count":4,"passed":4,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E11 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":8.4} |
| E12 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, inst_id, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY trade_date, inst_id ORDER BY trade_date, inst_id"}` | ok | {"columns":["trade_date","inst_id","cnt"],"rows":[["2026-12-08","BTC-USDT",799987],["2026-12-08","ETH-USDT",346911],["2026-12-10","BTC-USDT",775407],["2026-12-10","ETH-USDT",344386],["2026-12-11","BTC |
| E13 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT batch_id, source, target, status, rows, committed_at FROM ingest_batches WHERE committed_at >= '2026-12-08 16:00:00' AND committed_at < '2026-12-10 04:00:00' ORDER BY committed_at"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["ingest_batches"],"elapsed_ms":4.4} |
| E14 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, min(ingested_at) AS first_ingested, max(ingested_at) AS last_ingested, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","first_ingested","last_ingested","cnt"],"rows":[["BTC-USDT","ws","2026-12-10T17:50:12.366000Z","2026-12-11T02:20:06.383000Z",114475],["BTC-USDT","rest","2026-12-10T17:55 |
| E15 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS cnt, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt","first_exch","last_exch"],"rows":[["BTC-USDT","ws",114475,"2026-12-10T17:50:10.985000Z","2026-12-11T02:20:24.598000Z"],["BTC-USDT","rest",6066,"2026-12-10T17:52:10 |
| E16 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids FROM gaps FINAL WHERE detected_at >= '2026-12-07 16:00:00' AND detected_at < '2026-12-11 04:00:00' GROUP BY inst_id, status, fill_method ORDER BY inst_id, status"}` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids"],"rows":[["BTC-USDT","open","",1,35665],["BTC-USDT","filled","rest",6,6066],["ETH-USDT","open","",1,17975],["ETH-USDT","filled","rest" |
| E17 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, detected_at, updated_at FROM gaps FINAL WHERE status = 'open' AND detected_at >= '2026-12-07 16:00:00' ORDER BY inst_id, detected_at"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","detected_at","updated_at"],"rows":[["BTC-USDT",1105246138,1105281802,"open","","2026-12-11T02:19:03.404000Z","2026-12-11T02:19:03.404000 |
| E18 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, from_id, to_id, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades FINAL WHERE (inst_id = 'BTC-USDT' AND trade_id >= 1105246138 AND trade_id <= 1105281802) OR (inst_id = 'ETH-USDT' AND trade_id >= 905753744 AND trade_id <= 905771718) GROUP BY i` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier `from_id` in scope SELECT inst_id, from_id, to_id, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades FINAL WHERE ((inst_id  |
| E19 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades FINAL WHERE (inst_id = 'BTC-USDT' AND trade_id >= 1105246138 AND trade_id <= 1105281802) OR (inst_id = 'ETH-USDT' AND trade_id >= 905753744 AND trade_id <= 905771718) GROUP BY inst_id"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":7.7} |
| E20 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch, count() AS cnt FROM trades FINAL WHERE source = 'archive' GROUP BY inst_id"}` | ok | {"columns":["inst_id","first_exch","last_exch","cnt"],"rows":[["ETH-USDT","2026-12-07T16:00:00.108000Z","2026-12-10T15:59:59.708000Z",691297],["BTC-USDT","2026-12-07T16:00:00.113000Z","2026-12-10T15:5 |
| E21 | reconcile_status（model） | `{"end": "2026-12-11", "max_rows": 30, "start": "2026-12-08"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-11","inst_id":null,"passed":null},"row_count":4,"passed":4,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
