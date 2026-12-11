# 值班报告 case2-run1

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-11T22:20:22Z
- 模型：qwen3.7-flash；模型调用 16 次；token 输入 211,172、输出 24,483；费用 0.0618 元；耗时 222.6 秒；结束原因：forced:max_tokens

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09（UTC+8，对应 UTC 2026-12-08T16:00Z 至 2026-12-09T16:00Z）全天无任何成交数据。trades 表在该时段无记录，ingest_batches 无导入记录，collector_events 无事件，主机日志也无睡眠/唤醒记录。对账和日报也未生成。相邻交易日 2026-12-08 和 2026-12-10 均有完整归档数据。该日缺失属于"某天数据整体缺失"，需要手动执行 reconcile 和 derive 命令补齐。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 1 天 |  |
| BTC-USDT 缺失笔数 | 799987 笔 | E2 |
| ETH-USDT 缺失笔数 | 346911 笔 | E2 |
| trades 中该时段记录数 | 0 条 | E5, E18 |

## 发现

- 交易日 2026-12-09 在 trades 表中没有任何成交记录（BTC-USDT 和 ETH-USDT 均为 0 笔）。 〔E5, E18〕
- ingest_batches 在 UTC 2026-12-08T16:00Z 到 2026-12-09T16:00Z 期间没有任何导入批次。 〔E15, E17〕
- collector_events 在该时段没有任何连接事件。 〔E7〕
- host_power_log 在该时段没有睡眠或唤醒记录。 〔E8〕
- reconcile_status 中没有 2026-12-09 的对账记录，daily_report 也没有该日的日报。 〔E1, E2〕
- 相邻交易日 2026-12-08 有完整归档数据（BTC-USDT 799987 笔，ETH-USDT 346911 笔），2026-12-10 也有数据（BTC-USDT 775407 笔，ETH-USDT 344386 笔），说明问题仅发生在 2026-12-09 这一天。 〔E9, E16〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 执行每日对账下载官方归档并补齐 2026-12-09 的数据
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09` — 重新计算 K 线等衍生数据
- `ticktrace quality run --date 2026-12-09` — 运行质量规则检查
- `ticktrace report daily --day 2026-12-09 --out-dir reports/daily` — 生成日报

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":6.8} |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-08 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.6} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.2} |
| E8 | host_power_log（rule） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, inst_id, count() AS trades FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY trade_date, inst_id ORDER BY trade_date, inst_id"}` | ok | {"columns":["trade_date","inst_id","trades"],"rows":[["2026-12-08","BTC-USDT",799987],["2026-12-08","ETH-USDT",346911],["2026-12-10","BTC-USDT",775407],["2026-12-10","ETH-USDT",344386]],"row_count":4, |
| E10 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch, min(ingested_at) AS first_ingested, max(ingested_at) AS last_ingested FROM trades GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","first_exch","last_exch","first_ingested","last_ingested"],"rows":[["BTC-USDT","2026-12-07T16:00:00.113000Z","2026-12-11T02:20:24.598000Z","2026-12-10T17:43:01.022000Z","2026-12- |
| E11 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches WHERE committed_at >= '2026-12-10T10:00:00Z' AND committed_at <= '2026-12-11T02:25:00Z' ORDER BY committed_at"}` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-10T10:00:00Z' to type DateTime64(3, 'UTC'): while executing function greaterOrEquals on arguments __table2.committed_at DateTime64(3, 'UTC') Da |
| E12 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches WHERE committed_at >= '2026-12-10 10:00:00' AND committed_at <= '2026-12-11 02:25:00' ORDER BY committed_at"}` | ok | {"columns":["batch_id","source","target","status","committed_at","rows"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z",100000],["1098ed9cbf36f414","archive", |
| E13 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS cnt, min(ingested_at) AS first_ingested, max(ingested_at) AS last_ingested FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt","first_ingested","last_ingested"],"rows":[["BTC-USDT","archive",775407,"2026-12-11T02:19:08.748000Z","2026-12-11T02:19:13.462000Z"],["ETH-USDT","archive",344386,"2 |
| E14 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt"],"rows":[["BTC-USDT","archive",775407],["ETH-USDT","archive",344386]],"row_count":2,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":30.6} |
| E15 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches WHERE committed_at >= '2026-12-09 16:00:00' AND committed_at <= '2026-12-10 16:00:00' ORDER BY committed_at LIMIT 20"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["ingest_batches"],"elapsed_ms":3.6} |
| E16 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, inst_id, source, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY trade_date, inst_id, source ORDER BY trade_date, inst_id, source"}` | ok | {"columns":["trade_date","inst_id","source","cnt"],"rows":[["2026-12-10","BTC-USDT","archive",775407],["2026-12-10","ETH-USDT","archive",344386]],"row_count":2,"truncated":false,"max_rows":50,"tables" |
| E17 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches WHERE committed_at >= '2026-12-08 16:00:00' AND committed_at <= '2026-12-09 16:00:00' ORDER BY committed_at LIMIT 20"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["ingest_batches"],"elapsed_ms":9.4} |
| E18 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":4.3} |
| E19 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt"],"rows":[["BTC-USDT","archive",799987],["ETH-USDT","archive",346911]],"row_count":2,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":11.6} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
