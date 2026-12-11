# 值班报告 case105-run2

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T21:51:37Z
- 模型：qwen3.7-flash；模型调用 14 次；token 输入 231,711、输出 7,513；费用 0.0524 元；耗时 80.3 秒；结束原因：forced:max_tokens

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）

交易日 2026-12-09（UTC+8）整天的交易数据完全缺失，导致该日的 1 分钟 K 线无法生成。原因是历史回补导入的 archive 数据中缺少该交易日（回补覆盖的 UTC 时间范围内无此交易日数据），且每日作业从未对该交易日执行对账和 K 线生成（reconcile_daily 中无记录）。实时采集从 2026-12-10T17:50 UTC 才开始，无法弥补此缺口。需手动执行 reconcile 命令补数据。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 2026-12-09 UTC+8 |  |
| 缺失时段 | 2026-12-08 16:00:00Z 至 2026-12-09 16:00:00Z UTC |  |
| 缺失笔数 | 0 笔（全天无数据） |  |
| affected_instruments | BTC-USDT, ETH-USDT 交易对 |  |

## 发现

- 交易日 2026-12-09（UTC+8，对应 UTC 2026-12-08 16:00 至 2026-12-09 16:00）在 trades 表中没有任何成交数据 〔E8〕
- candles_1m 表中 2026-12-09 这个时间段也没有任何 K 线记录 〔E9〕
- reconcile_daily 表中没有 2026-12-09 的对账记录，只有 2026-12-08 和 2026-12-10 的记录 〔E16〕
- archive 回补导入的 trades 数据中，source='archive' 的记录在 2026-12-09（UTC+8）这个交易日同样为空 〔E19〕
- ws 实时采集从 2026-12-10T17:50 UTC 才开始，远晚于 2026-12-09 交易日 〔E15〕
- 相邻交易日 2026-12-08 和 2026-12-10 均有完整数据（对账通过，completeness=1.0） 〔E10, E16〕

## 观察项

- 当前存在两个未补齐的实时断档：BTC-USDT 缺 35665 笔、ETH-USDT 缺 17975 笔，status=open，由主机睡眠导致（E5、E7）
- 主机于 2026-12-11T00:38:04Z 进入 Clamshell Sleep 后持续睡眠至窗口结束，导致 2026-12-11T01:00:00Z 至 02:00:00Z 无 ws 成交（E4、E7）
- 质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率极低（万分之几），属正常提示（E2）
- 当前 Prometheus 无触发告警（E3）

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 手动执行 reconcile 下载 OKX 官方归档并补齐 2026-12-09 交易日数据
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09` — 重新生成该交易日的 1 分钟 K 线
- `ticktrace quality run --date 2026-12-09` — 运行质量规则检查
- `ticktrace report daily --day 2026-12-09 --out-dir reports/daily` — 生成日报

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
| E8 | run_sql（model） | `{"sql": "SELECT inst_id, toDate(exch_ts, 'Asia/Shanghai') AS trade_date, count() AS cnt FROM trades FINAL WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, trade_date ORDER BY inst_id, trade_date", "max_rows": 10}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":8.9} |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, ts, count() AS cnt FROM candles_1m FINAL WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY inst_id, ts ORDER BY inst_id, ts LIMIT 5", "max_rows": 10}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["candles_1m"],"elapsed_ms":8.5} |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, toDate(exch_ts, 'Asia/Shanghai') AS trade_date, count() AS cnt, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades FINAL WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY inst_id, trade_date ORDER BY trade_date, inst_id", "max` | ok | {"columns":["inst_id","trade_date","cnt","first_exch","last_exch"],"rows":[["BTC-USDT","2026-12-08",799987,"2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z"],["ETH-USDT","2026-12-08",346911, |
| E11 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches FINAL WHERE target = 'trades' AND committed_at >= '2026-12-07 16:00:00' AND committed_at < '2026-12-11 02:25:00' ORDER BY committed_at LIMIT 20", "max_rows": 20}` | tool_error | [sql_error] ILLEGAL_FINAL：Storage MergeTree doesn't support FINAL. (ILLEGAL_FINAL))。改法：只有 sql_schema 里 final 为 true 的表（ReplacingMergeTree）能加 FINAL，这张表去掉 FINAL。 |
| E12 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches WHERE target = 'trades' AND committed_at >= '2026-12-07 16:00:00' AND committed_at < '2026-12-11 02:25:00' ORDER BY committed_at LIMIT 20", "max_rows": 20}` | ok | {"columns":["batch_id","source","target","status","committed_at","rows"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z",100000],["1098ed9cbf36f414","archive", |
| E13 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches WHERE target = 'trades' AND committed_at >= '2026-12-10 17:50:00' AND committed_at < '2026-12-11 02:25:00' ORDER BY committed_at LIMIT 20", "max_rows": 20}` | ok | {"columns":["batch_id","source","target","status","committed_at","rows"],"rows":[["a14f1498bd5132ee","archive","trades","committed","2026-12-11T02:19:08.880000Z",100000],["8cfd7af3fc6a2664","archive", |
| E14 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches WHERE target = 'trades' AND source = 'ws' ORDER BY committed_at LIMIT 10", "max_rows": 10}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["ingest_batches"],"elapsed_ms":4.3} |
| E15 | run_sql（model） | `{"sql": "SELECT inst_id, source, count() AS cnt, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades FINAL WHERE source = 'ws' GROUP BY inst_id, source ORDER BY first_exch", "max_rows": 10}` | ok | {"columns":["inst_id","source","cnt","first_exch","last_exch"],"rows":[["ETH-USDT","ws",53916,"2026-12-10T17:50:09.689000Z","2026-12-11T02:20:23.686000Z"],["BTC-USDT","ws",114475,"2026-12-10T17:50:10. |
| E16 | run_sql（model） | `{"sql": "SELECT trade_date, inst_id, archive_count, db_count, completeness, passed FROM reconcile_daily FINAL WHERE trade_date >= '2026-12-08' AND trade_date <= '2026-12-10' ORDER BY trade_date, inst_id", "max_rows": 20}` | ok | {"columns":["trade_date","inst_id","archive_count","db_count","completeness","passed"],"rows":[["2026-12-08","BTC-USDT",799987,799987,1.0,1],["2026-12-08","ETH-USDT",346911,346911,1.0,1],["2026-12-10" |
| E17 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches WHERE target = 'trades' AND source = 'archive' ORDER BY committed_at LIMIT 5", "max_rows": 5}` | ok | {"columns":["batch_id","source","target","status","committed_at","rows"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z",100000],["1098ed9cbf36f414","archive", |
| E18 | run_sql（model） | `{"sql": "SELECT min(exch_ts), max(exch_ts), toDate(min(exch_ts), 'Asia/Shanghai') AS first_trade_date, toDate(max(exch_ts), 'Asia/Shanghai') AS last_trade_date FROM trades FINAL WHERE source = 'archive'", "max_rows": 5}` | ok | {"columns":["min(exch_ts)","max(exch_ts)","first_trade_date","last_trade_date"],"rows":[["2026-12-07T16:00:00.108000Z","2026-12-10T15:59:59.708000Z","2026-12-08","2026-12-10"]],"row_count":1,"truncate |
| E19 | run_sql（model） | `{"sql": "SELECT inst_id, toDate(exch_ts, 'Asia/Shanghai') AS trade_date, count() AS cnt FROM trades FINAL WHERE source = 'archive' AND exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, trade_date ORDER BY inst_id, trade_date", "max_rows": 10}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":7.5} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
