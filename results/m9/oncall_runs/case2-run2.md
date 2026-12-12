# 值班报告 case2-run2

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-12T04:00:00Z
- 模型：qwen3.7-flash；模型调用 7 次；token 输入 96,808、输出 8,507；费用 0.0262 元；耗时 84.6 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09（UTC+8）全天数据缺失。trades 表中该日无任何成交记录，reconcile_daily 无对账记录，也无日报。根因是历史数据回补结束与每日作业开始之间存在空白期，导致该交易日未被覆盖。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 2026-12-09 天 |  |
| 缺失时长 | 24 小时 (UTC+8) |  |
| BTC-USDT 预期笔数 | ~800000 笔 (参考相邻日) | E2 |
| ETH-USDT 预期笔数 | ~350000 笔 (参考相邻日) | E2 |
| 实际入库笔数 | 0 笔 | E5 |

## 发现

- 交易日 2026-12-09 在 trades 表中没有任何成交记录 〔E5〕
- reconcile_status 无该交易日记录，说明每日作业未处理该日 〔E2〕
- daily_report 无该交易日文件 〔E1〕
- 2026-12-10T17:43:01Z 开始有 archive 来源的 ingest_batches 导入，但这些数据经 exch_ts 按 UTC+8 划分后属于 2026-12-08 和 2026-12-11 两个交易日，不包含 2026-12-09 〔E9, E16〕
- 主机在目标时段无睡眠记录，collector_events 也无任何事件，排除主机睡眠或网络中断导致的采集问题 〔E7, E8〕
- gaps 表在目标时段无未处理断档，说明不是断档未补齐问题 〔E6〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率极低（约万分之三和十万分之一），属正常范围提示 〔E3〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 下载 OKX 官方归档并补齐 2026-12-09 的交易数据
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09` — 生成该日 1 分钟 K 线
- `ticktrace quality run --date 2026-12-09` — 运行质量规则检查
- `ticktrace report daily --day 2026-12-09 --out-dir reports/daily` — 生成日报

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":10.5} |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-08 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":6.0} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":3.3} |
| E8 | host_power_log（rule） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, toDate(ingested_at) AS d, min(ingested_at) AS first_ingest, max(ingested_at) AS last_ingest, count() AS cnt FROM trades FINAL WHERE ingested_at >= '2026-12-08 00:00:00' AND ingested_at < '2026-12-11 00:00:00' GROUP BY inst_id, d ORDER BY d, inst_id", "max_rows": 50}` | ok | {"columns":["inst_id","d","first_ingest","last_ingest","cnt"],"rows":[["BTC-USDT","2026-12-10","2026-12-10T17:43:01.022000Z","2026-12-10T23:59:59.890000Z",905500],["ETH-USDT","2026-12-10","2026-12-10T |
| E10 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches WHERE committed_at >= '2026-12-08 00:00:00' AND committed_at < '2026-12-11 00:00:00' ORDER BY committed_at", "max_rows": 50}` | ok | {"columns":["batch_id","source","target","status","committed_at","rows"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z",100000],["1098ed9cbf36f414","archive", |
| E11 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches WHERE committed_at >= '2026-12-08 00:00:00' AND committed_at < '2026-12-11 00:00:00' ORDER BY committed_at LIMIT 50 OFFSET 50", "max_rows": 50}` | ok | {"columns":["batch_id","source","target","status","committed_at","rows"],"rows":[["1dc4c44da9fcf287","archive","trades","committed","2026-12-10T17:44:36.905000Z",100000],["f1d97c7bfbaee8a9","archive", |
| E12 | run_sql（model） | `{"sql": "SELECT source, count() AS cnt FROM ingest_batches WHERE committed_at >= '2026-12-08 00:00:00' AND committed_at < '2026-12-11 00:00:00' GROUP BY source", "max_rows": 10}` | ok | {"columns":["source","cnt"],"rows":[["archive",151],["baostock",20]],"row_count":2,"truncated":false,"max_rows":10,"tables":["ingest_batches"],"elapsed_ms":13.9} |
| E13 | run_sql（model） | `{"sql": "SELECT inst_id, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch, count() AS cnt FROM trades FINAL WHERE ingested_at >= '2026-12-10T17:43:01Z' AND ingested_at < '2026-12-11T00:00:00Z' GROUP BY inst_id", "max_rows": 10}` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-10T17:43:01Z' to type DateTime64(3, 'UTC'): while executing function greaterOrEquals on arguments __table2.ingested_at DateTime64(3, 'UTC') Dat |
| E14 | run_sql（model） | `{"sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, count() AS cnt FROM trades FINAL WHERE ingested_at >= '2026-12-10T17:43:01Z' AND ingested_at < '2026-12-11T00:00:00Z' GROUP BY trade_date ORDER BY trade_date", "max_rows": 10}` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-10T17:43:01Z' to type DateTime64(3, 'UTC'): while executing function greaterOrEquals on arguments __table2.ingested_at DateTime64(3, 'UTC') Dat |
| E15 | run_sql（model） | `{"sql": "SELECT inst_id, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch, count() AS cnt FROM trades FINAL WHERE ingested_at >= '2026-12-10 17:43:01' AND ingested_at < '2026-12-11 00:00:00' GROUP BY inst_id", "max_rows": 10}` | ok | {"columns":["inst_id","first_exch","last_exch","cnt"],"rows":[["ETH-USDT","2026-12-07T16:00:00.108000Z","2026-12-10T23:59:56.440000Z",398833],["BTC-USDT","2026-12-07T16:00:00.113000Z","2026-12-10T23:5 |
| E16 | run_sql（model） | `{"sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, count() AS cnt FROM trades FINAL WHERE ingested_at >= '2026-12-10 17:43:01' AND ingested_at < '2026-12-11 00:00:00' GROUP BY trade_date ORDER BY trade_date", "max_rows": 10}` | ok | {"columns":["trade_date","cnt"],"rows":[["2026-12-08",1146898],["2026-12-11",157435]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":25.8} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
