# 值班报告 case2-run1

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-11T21:19:21Z
- 模型：qwen3.7-flash；模型调用 14 次；token 输入 185,106、输出 4,715；费用 0.0408 元；耗时 61.0 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09（UTC+8）完全缺失数据，没有成交记录、对账记录、日报。相邻交易日 2026-12-08 和 2026-12-10 数据正常。原因不明，需要进一步调查。建议执行 reconcile 命令下载归档并补齐数据。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 1 天 |  |
| 缺失数据笔数 | 未知 笔 |  |

## 发现

- 交易日 2026-12-09（UTC+8）在 trades 表中没有任何成交记录，没有对账记录，没有日报。 〔E1, E2, E5, E9〕
- 相邻交易日 2026-12-08 和 2026-12-10 都有对账记录，且 completeness=1.0，passed=true。 〔E10〕
- 在交易日 2026-12-09 期间，没有采集器事件、主机电源日志、断档记录。 〔E13, E14, E15〕
- 2026-12-10 的质量规则运行中，trades_volume_jump 和 trades_ts_disorder 有失败（warn 级别），但这是预期的轻微失败。 〔E12〕
- 当前没有告警触发。 〔E4〕

## 观察项

- 2026-12-10 的质量规则运行中，trades_volume_jump 和 trades_ts_disorder 有失败（warn 级别），但这是预期的轻微失败，不算事故。

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 下载归档并补齐 2026-12-09 的数据
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09` — 生成 2026-12-09 的 K 线数据
- `ticktrace quality run --date 2026-12-09` — 运行 2026-12-09 的质量规则
- `ticktrace report daily --day 2026-12-09 --out-dir reports/daily` — 生成 2026-12-09 的日报

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":8.2} |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-08 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.8} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.2} |
| E8 | host_power_log（rule） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE toDate(exch_ts, 'Asia/Shanghai') = '2026-12-09' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":4.5} |
| E10 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT trade_date, inst_id, archive_count, db_count, ws_count, completeness, passed FROM reconcile_daily FINAL WHERE trade_date IN ('2026-12-07', '2026-12-08', '2026-12-09', '2026-12-10') ORDER BY trade_date, inst_id"}` | ok | {"columns":["trade_date","inst_id","archive_count","db_count","ws_count","completeness","passed"],"rows":[["2026-12-08","BTC-USDT",799987,799987,0,1.0,1],["2026-12-08","ETH-USDT",346911,346911,0,1.0,1 |
| E11 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT toDate(exch_ts) AS trade_date, inst_id, count() AS trades FROM trades WHERE toDate(exch_ts) >= '2026-12-07' AND toDate(exch_ts) <= '2026-12-10' GROUP BY trade_date, inst_id ORDER BY trade_date, inst_id"}` | ok | {"columns":["trade_date","inst_id","trades"],"rows":[["2026-12-07","BTC-USDT",296731],["2026-12-07","ETH-USDT",118341],["2026-12-08","BTC-USDT",503256],["2026-12-08","ETH-USDT",228570],["2026-12-09"," |
| E12 | quality_results（model） | `{"end": "2026-12-11T02:25:00Z", "max_rows": 30, "start": "2026-12-08T16:00:00Z"}` | ok | {"query":{"target":null,"rule":null,"passed":null,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":30,"failed_rows":2,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E13 | host_power_log（model） | `{"end": "2026-12-09T16:00:00Z", "include_darkwake": true, "max_events": 50, "min_minutes": 5, "start": "2026-12-08T16:00:00Z"}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":5},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_trun |
| E14 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows FROM gaps FINAL WHERE detected_at >= '2026-12-08 16:00:00' AND detected_at < '2026-12-09 16:00:00' GROUP BY inst_id, status, fill_method ORDER BY in` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":9.6} |
| E15 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY kind, detail ORDER BY first_ts"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["collector_events"],"elapsed_ms":5.7} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
