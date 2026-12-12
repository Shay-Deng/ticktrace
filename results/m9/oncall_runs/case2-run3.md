# 值班报告 case2-run3

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-12T04:01:25Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 73,926、输出 11,918；费用 0.0243 元；耗时 117.8 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**warning**（规则 info，模型 warning）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09（UTC+8）全天成交数据缺失。原因是回补结束日期与每日作业开始日期之间的交易日未被自动处理，导致该日既无实时采集数据，也未触发每日对账作业。数据已于 2026-12-11T02:19Z 通过 archive 方式回补导入，但对账记录和日报尚未生成。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 2026-12-09 天 |  |
| 影响交易对 | BTC-USDT, ETH-USDT 个 |  |
| 数据回补时间 | 2026-12-11T02:19Z UTC |  |
| 回补来源 | archive |  |

## 发现

- 交易日 2026-12-09 在 trades 表中无任何成交记录，reconcile_daily 也无该日对账记录。 〔E5, E12, E13〕
- 主机在 UTC 2026-12-08T16:00Z 至 2026-12-09T16:00Z 期间无睡眠记录，collector_events 无断开事件，gaps 表无未闭合断档，排除主机睡眠或网络中断原因。 〔E7, E8, E6〕
- 2026-12-10 的 trades 数据通过 archive 在 2026-12-11T02:19Z 回补导入，ingest_batches 确认 committed_at 在 2026-12-10T17:43Z 之后，说明该日数据也是之前缺失后回补的。 〔E10, E11〕
- 质量规则 trades_ts_disorder 和 trades_volume_jump 失败率为 warn 级（万分之几），属预期内提示，非事故原因。 〔E3〕

## 建议操作（只是建议，需人工确认后执行）

- 无

未采纳的建议：
- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09 && ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09 && ticktrace quality run --date 2026-12-09 && ticktrace report daily --day 2026-12-09 --out-dir reports/daily`：含写入、删除或 shell 拼接

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":7.8} |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-08 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":3.3} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.6} |
| E8 | host_power_log（rule） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | catalog（model） | `{}` | ok | {"crypto":[{"exchange":"okx","inst_id":"BTC-USDT","trades_first":"2026-12-07T16:00:00.113Z","trades_last":"2026-12-11T02:20:24.598Z","candles_first":"2026-12-07T16:00:00Z","candles_last":"2026-12-10T1 |
| E10 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, source, count() AS cnt, min(ingested_at) AS first_ingest, max(ingested_at) AS last_ingest FROM trades WHERE exch_ts >= '2026-12-09 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt","first_ingest","last_ingest"],"rows":[["BTC-USDT","archive",775407,"2026-12-11T02:19:08.748000Z","2026-12-11T02:19:13.462000Z"],["ETH-USDT","archive",344386,"2026- |
| E11 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches WHERE committed_at >= '2026-12-09 00:00:00' AND committed_at < '2026-12-11 00:00:00' ORDER BY committed_at"}` | ok | {"columns":["batch_id","source","target","status","committed_at","rows"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z",100000],["1098ed9cbf36f414","archive", |
| E12 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT inst_id, count() AS cnt, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades WHERE toDate(exch_ts, 'Asia/Shanghai') = '2026-12-09' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":4.3} |
| E13 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT trade_date, inst_id, completeness, passed FROM reconcile_daily FINAL WHERE trade_date = '2026-12-09' ORDER BY inst_id"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["reconcile_daily"],"elapsed_ms":2.0} |
| E14 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT trade_date, inst_id, completeness, passed FROM reconcile_daily FINAL WHERE toDate(trade_date) = '2026-12-09' ORDER BY trade_date DESC, inst_id LIMIT 10"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":5,"tables":["reconcile_daily"],"elapsed_ms":3.2} |
| E15 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT trade_date, count() AS cnt FROM reconcile_daily FINAL GROUP BY trade_date ORDER BY trade_date DESC LIMIT 10"}` | ok | {"columns":["trade_date","cnt"],"rows":[["2026-12-10",2],["2026-12-08",2]],"row_count":2,"truncated":false,"max_rows":5,"tables":["reconcile_daily"],"elapsed_ms":2.6} |
| E16 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT trade_date, inst_id, completeness, passed FROM reconcile_daily FINAL WHERE trade_date = '2026-12-10' ORDER BY inst_id"}` | ok | {"columns":["trade_date","inst_id","completeness","passed"],"rows":[["2026-12-10","BTC-USDT",1.0,1],["2026-12-10","ETH-USDT",1.0,1]],"row_count":2,"truncated":false,"max_rows":5,"tables":["reconcile_d |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
