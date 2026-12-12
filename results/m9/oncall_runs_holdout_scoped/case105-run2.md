# 值班报告 case105-run2

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T04:20:53Z
- 模型：qwen3.7-flash；模型调用 4 次；token 输入 52,232、输出 4,718；费用 0.0142 元；耗时 46.0 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09 全天无交易数据，导致 1 分钟 K 线为空。原因是实时采集进程于 2026-12-10T17:50 UTC 才开始运行，历史回补导入也仅从该时间点起，导致回补结束与每日作业启动之间的交易日（含 2026-12-09）未被覆盖。对账未覆盖该日，K 线自然无法生成。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 2026-12-09 天 |  |
| trades 最早导入时间 | 2026-12-10T17:43:01Z UTC |  |
| open 断档数 | 2 个 |  |
| BTC-USDT 断档笔数 | 35665 笔 |  |
| ETH-USDT 断档笔数 | 17975 笔 |  |

## 发现

- 交易日 2026-12-09 的 trades 表和 candles_1m 表均为空，确认该日无任何数据。 〔E8, E9〕
- trades 表最早的 ingested_at 为 2026-12-10T17:43:01Z，说明所有数据都是在此之后导入的，2026-12-09 的数据从未被导入。 〔E10〕
- reconcile_status 只返回了 2026-12-08 和 2026-12-10 两天的对账结果，2026-12-09 完全缺失，证明该日从未被每日作业处理。 〔E11〕
- 当前存在 2 个 open 状态断档（BTC-USDT 缺 35665 笔、ETH-USDT 缺 17975 笔），REST 补档未能补齐，需依赖次日归档对账兜底。 〔E5〕

## 建议操作（只是建议，需人工确认后执行）

- 保持主机接电源并关闭合盖睡眠，避免后续采集中断。（风险：低）

未采纳的建议：
- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09 && ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09 && ticktrace quality run --date 2026-12-09 && ticktrace report daily --day 2026-12-09 --out-dir reports/daily`：含写入、删除或 shell 拼接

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
| E8 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, toDate(ts) AS candle_date, count() AS cnt FROM candles_1m WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY inst_id, candle_date ORDER BY inst_id, candle_date"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":20,"tables":["candles_1m"],"elapsed_ms":10.2} |
| E9 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, toDate(exch_ts, 'Asia/Shanghai') AS trade_date, count() AS trade_cnt FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, trade_date ORDER BY inst_id, trade_date"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":20,"tables":["trades"],"elapsed_ms":6.4} |
| E10 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT min(ingested_at) AS earliest_ingest, max(ingested_at) AS latest_ingest FROM trades"}` | ok | {"columns":["earliest_ingest","latest_ingest"],"rows":[["2026-12-10T17:43:01.022000Z","2026-12-11T02:20:06.383000Z"]],"row_count":1,"truncated":false,"max_rows":20,"tables":["trades"],"elapsed_ms":8.4 |
| E11 | reconcile_status（model） | `{"end": "2026-12-11", "start": "2026-12-01"}` | ok | {"query":{"start":"2026-12-01","end":"2026-12-11","inst_id":null,"passed":null},"row_count":4,"passed":4,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
