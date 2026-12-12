# 值班报告 case105-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T04:19:15Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 82,015、输出 10,344；费用 0.0247 元；耗时 97.9 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09 整日无交易数据，导致该日 1 分钟 K 线全部缺失。原因是历史回补结束与每日作业上线之间存在间隙：回补从 2026-12-07T16:00:00Z 开始[E14]，每日作业从 2026-12-10 起运行（reconcile_daily 最早记录为 2026-12-08）[E13]，ingest_batches 显示 archive 导入从 2026-12-10T17:43:01Z 才开始[E11][E12]。2026-12-09 交易日未被任何流程覆盖，trades、reconcile_daily、candles_1m 三张表均无该日数据[E8][E9][E10]。需手动执行 reconcile 命令补齐。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 2026-12-09 天 |  |
| 缺失数据范围 | 全天 UTC+8 交易日 |  |
| BTC-USDT 未补齐断档 | 35665 笔 |  |
| ETH-USDT 未补齐断档 | 17975 笔 |  |
| 主机睡眠起始 | 2026-12-11T00:38:04Z UTC |  |

## 发现

- 2026-12-09 交易日在 reconcile_daily 中无任何记录 〔E8〕
- 2026-12-09 交易日在 trades 表中无成交数据 〔E9〕
- 2026-12-09 交易日在 candles_1m 表中无 K 线数据 〔E10〕
- reconcile_daily 最早记录为 2026-12-08，缺失 2026-12-09 〔E13〕
- trades 数据从 2026-12-07T16:00:00Z 开始，但 2026-12-09 整日缺失 〔E14〕
- ingest_batches 显示 archive 导入从 2026-12-10T17:43:01Z 开始，回补与每日作业之间存在间隙 〔E11, E12〕
- BTC-USDT 和 ETH-USDT 各有 1 个 open 状态断档未补齐（分别缺 35665 和 17975 笔） 〔E5〕
- 主机自 2026-12-11T00:38:04Z 起 Clamshell Sleep 至今，导致 2026-12-11T01:00~02:00 无 ws 成交 〔E7, E4〕

## 建议操作（只是建议，需人工确认后执行）

- 保持主机接电源并关闭合盖睡眠，避免采集进程暂停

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
| E8 | run_sql（model） | `{"sql": "SELECT trade_date, inst_id, passed, completeness, ws_count, archive_count, db_count FROM reconcile_daily WHERE trade_date = '2026-12-09' ORDER BY inst_id", "max_rows": 10}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["reconcile_daily"],"elapsed_ms":6.5} |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS cnt FROM trades WHERE toDate(exch_ts, 'Asia/Shanghai') = '2026-12-09' GROUP BY inst_id", "max_rows": 10}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":6.2} |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, min(ts) AS first_ts, max(ts) AS last_ts, count() AS klines FROM candles_1m WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY inst_id", "max_rows": 10}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["candles_1m"],"elapsed_ms":11.8} |
| E11 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches WHERE target = 'trades' AND committed_at >= '2026-12-08 00:00:00' AND committed_at <= '2026-12-12 00:00:00' ORDER BY committed_at LIMIT 20", "max_rows": 20}` | ok | {"columns":["batch_id","source","target","status","committed_at","rows"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z",100000],["1098ed9cbf36f414","archive", |
| E12 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches WHERE target = 'trades' ORDER BY committed_at LIMIT 10", "max_rows": 10}` | ok | {"columns":["batch_id","source","target","status","committed_at","rows"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z",100000],["1098ed9cbf36f414","archive", |
| E13 | run_sql（model） | `{"sql": "SELECT trade_date, inst_id, passed, completeness, ws_count, archive_count, db_count FROM reconcile_daily ORDER BY trade_date DESC LIMIT 10", "max_rows": 10}` | ok | {"columns":["trade_date","inst_id","passed","completeness","ws_count","archive_count","db_count"],"rows":[["2026-12-10","BTC-USDT",1,1.0,0,775407,775407],["2026-12-10","ETH-USDT",1,1.0,0,344386,344386 |
| E14 | run_sql（model） | `{"sql": "SELECT inst_id, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch, count() AS cnt FROM trades GROUP BY inst_id ORDER BY inst_id", "max_rows": 10}` | ok | {"columns":["inst_id","first_exch","last_exch","cnt"],"rows":[["BTC-USDT","2026-12-07T16:00:00.113000Z","2026-12-11T02:20:24.598000Z",1695935],["ETH-USDT","2026-12-07T16:00:00.108000Z","2026-12-11T02: |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
