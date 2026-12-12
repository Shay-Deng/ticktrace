# 值班报告 case2-run2

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-12T02:07:19Z
- 模型：qwen3.7-flash；模型调用 4 次；token 输入 48,407、输出 7,818；费用 0.0159 元；耗时 74.2 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09（UTC+8）整日数据缺失：trades 表无任何成交，reconcile_daily 无对账记录，日报不存在。原因是实时采集于 2026-12-10 17:50 UTC 才开始，2026-12-09 在采集启动之前，未被历史回补覆盖，也未被每日作业处理。需手动执行 reconcile 命令补齐。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 2026-12-09 天 |  |
| 缺失笔数 | 0 笔 | E5, E10 |
| 相邻日期数据状态 | 正常 | E11, E12, E13 |

## 发现

- 交易日 2026-12-09 在 trades 中无任何成交记录，对账和日报均不存在。 〔E1, E2, E5, E10〕
- 2026-12-10 的数据于 2026-12-11T02:19Z 由 archive 源导入，说明每日作业在处理 2026-12-10（即前一天），但 2026-12-09 未被处理。 〔E11〕
- 窗口内无主机睡眠、断线或延迟异常，排除采集中断原因。 〔E7, E8, E9〕
- 质量规则 trades_ts_disorder 和 trades_volume_jump 失败率为 warn 级（万分之几），属预期内提示，非事故。 〔E3〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 下载 OKX 官方归档并补齐 2026-12-09 的交易数据
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09` — 生成 K 线和运行质量规则
- `ticktrace report daily --day 2026-12-09 --out-dir reports/daily` — 生成日报

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":7.8} |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-08 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":6.5} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.6} |
| E8 | host_power_log（rule） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":0},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_trun |
| E9 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '20` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":200,"tables":["collector_events"],"elapsed_ms":4.2} |
| E10 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":200,"tables":["trades"],"elapsed_ms":10.6} |
| E11 | run_sql（model） | `{"sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, inst_id, count() AS cnt, min(ingested_at) AS first_ingested, max(ingested_at) AS last_ingested FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY trade_date, inst_id ORDER BY trade_date, inst` | ok | {"columns":["trade_date","inst_id","cnt","first_ingested","last_ingested"],"rows":[["2026-12-10","BTC-USDT",775407,"2026-12-11T02:19:08.748000Z","2026-12-11T02:19:13.462000Z"],["2026-12-10","ETH-USDT" |
| E12 | reconcile_status（model） | `{"start": "2026-12-09", "end": "2026-12-10"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-10","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E13 | run_sql（model） | `{"sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY trade_date ORDER BY trade_date", "max_rows": 10}` | ok | {"columns":["trade_date","cnt"],"rows":[["2026-12-10",1119793],["2026-12-11",177233]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":13.1} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
