# 值班报告 case105-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T21:52:57Z
- 模型：qwen3.7-flash；模型调用 14 次；token 输入 216,553、输出 4,748；费用 0.0471 元；耗时 60.2 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09 全天无成交数据（trades 表为空），导致该日 1 分钟 K 线为 0 根。原因是系统上线前的回补（archive）最早于 2026-12-10T17:43:01Z 才开始导入，而实时采集进程从 2026-12-10T17:50:12Z 才启动，每日作业也只处理了前一天（2026-12-10 UTC+8），均未覆盖到 2026-12-09 这个交易日。回补结束与每日作业开始之间存在一个交易日（2026-12-09）的完整数据缺口，属于已知流程漏洞导致的缺失数据事故。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 2026-12-09 天 |  |
| 缺失笔数 | 0 笔 | E14 |
| K 线根数 | 0 根 | E8, E9 |
| 回补开始时间 | 2026-12-10T17:43:01Z UTC | E18, E19 |
| 采集启动时间 | 2026-12-10T17:50:12Z UTC | E18 |

## 发现

- 交易日 2026-12-09（UTC 2026-12-08 16:00 至 2026-12-09 16:00）在 trades 表中没有任何成交记录，BTC-USDT 和 ETH-USDT 的 1 分钟 K 线均为 0 根 〔E8, E9, E14〕
- reconcile_status 只返回了 2026-12-08 和 2026-12-10 的对账记录，没有 2026-12-09 的记录，说明每日作业从未处理过这一天 〔E1, E13〕
- 所有 trades 数据的最早 ingested_at 为 2026-12-10T17:43:01Z（archive 导入），在此之前无任何数据被写入 〔E18〕
- ingest_batches 中最早的 committed_at 为 2026-12-10T17:43:01Z，确认回补在此时才开始 〔E19〕
- BTC-USDT 有 1 个 open 状态的未补齐断档（缺 35665 个编号，已补 0 笔），ETH-USDT 有 1 个 open 状态的未补齐断档（缺 17975 个编号，已补 0 笔），这些断档将在次日对账后用归档兜底补齐 〔E5〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 失败率为 warn 级别（分别为 319/1119793 ≈ 0.029% 和 1/1119793 ≈ 0.00009%），属于预期之内的提示，不构成事故 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 下载 OKX 官方归档并补齐 2026-12-09 交易日的缺失数据
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09` — 基于补齐后的成交数据生成 1 分钟 K 线
- `ticktrace quality run --date 2026-12-09` — 运行质量规则检查补齐后的数据
- `ticktrace report daily --day 2026-12-09 --out-dir reports/daily` — 生成 2026-12-09 的日报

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
| E8 | get_candles（model） | `{"inst_id": "BTC-USDT", "start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "max_rows": 5}` | ok | {"query":{"inst_id":"BTC-USDT","exchange":"okx","start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z"},"summary":{"bars":0},"rows":[],"row_count":0,"truncated":false} |
| E9 | get_candles（model） | `{"inst_id": "ETH-USDT", "start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "max_rows": 5}` | ok | {"query":{"inst_id":"ETH-USDT","exchange":"okx","start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z"},"summary":{"bars":0},"rows":[],"row_count":0,"truncated":false} |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, source, count() AS cnt, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 20}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":20,"tables":["trades"],"elapsed_ms":8.0} |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, toDate(exch_ts) AS d, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY inst_id, d ORDER BY d, inst_id", "max_rows": 20}` | ok | {"columns":["inst_id","d","cnt"],"rows":[["BTC-USDT","2026-12-07",296731],["ETH-USDT","2026-12-07",118341],["BTC-USDT","2026-12-08",503256],["ETH-USDT","2026-12-08",228570],["BTC-USDT","2026-12-09",31 |
| E12 | run_sql（model） | `{"sql": "SELECT inst_id, toDate(exch_ts, 'Asia/Shanghai') AS trade_date, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY inst_id, trade_date ORDER BY trade_date, inst_id", "max_rows": 20}` | ok | {"columns":["inst_id","trade_date","cnt"],"rows":[["BTC-USDT","2026-12-08",799987],["ETH-USDT","2026-12-08",346911],["BTC-USDT","2026-12-10",775407],["ETH-USDT","2026-12-10",344386]],"row_count":4,"tr |
| E13 | reconcile_status（model） | `{"start": "2026-12-08", "end": "2026-12-10"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-10","inst_id":null,"passed":null},"row_count":4,"passed":4,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E14 | run_sql（model） | `{"sql": "SELECT inst_id, source, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source", "max_rows": 10}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":3.9} |
| E15 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, committed_at FROM ingest_batches WHERE committed_at >= '2026-12-07 00:00:00' AND committed_at <= '2026-12-11 06:00:00' ORDER BY committed_at LIMIT 30", "max_rows": 30}` | ok | {"columns":["batch_id","source","target","status","committed_at"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z"],["1098ed9cbf36f414","archive","trades","comm |
| E16 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, committed_at FROM ingest_batches WHERE committed_at >= '2026-12-09 00:00:00' AND committed_at <= '2026-12-10 00:00:00' ORDER BY committed_at LIMIT 30", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["ingest_batches"],"elapsed_ms":3.3} |
| E17 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, committed_at FROM ingest_batches WHERE committed_at >= '2026-12-08 00:00:00' AND committed_at <= '2026-12-11 06:00:00' ORDER BY committed_at LIMIT 50", "max_rows": 50}` | ok | {"columns":["batch_id","source","target","status","committed_at"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z"],["1098ed9cbf36f414","archive","trades","comm |
| E18 | run_sql（model） | `{"sql": "SELECT inst_id, source, min(ingested_at) AS first_ingested, count() AS cnt FROM trades GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 10}` | ok | {"columns":["inst_id","source","first_ingested","cnt"],"rows":[["BTC-USDT","ws","2026-12-10T17:50:12.366000Z",114475],["BTC-USDT","rest","2026-12-10T17:55:26.523000Z",6066],["BTC-USDT","archive","2026 |
| E19 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, committed_at FROM ingest_batches ORDER BY committed_at LIMIT 10", "max_rows": 10}` | ok | {"columns":["batch_id","source","target","status","committed_at"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z"],["1098ed9cbf36f414","archive","trades","comm |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
