# 值班报告 case2-run1

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-12T02:05:22Z
- 模型：qwen3.7-flash；模型调用 7 次；token 输入 96,405、输出 12,355；费用 0.0292 元；耗时 116.6 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09（UTC 2026-12-08T16:00Z 至 2026-12-09T16:00Z）BTC-USDT 和 ETH-USDT 两个交易对全天无任何成交数据，对账记录和日报均缺失。原因是采集进程于 2026-12-10T17:50 UTC 才首次启动实时采集，而历史回补与每日作业尚未覆盖该交易日；该时段既无 ws/rest 实时数据，也无 archive 归档导入。需手动执行 reconcile 下载 OKX 官方归档并补齐。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 2026-12-09 天 |  |
| 缺失交易对 | BTC-USDT, ETH-USDT 个 |  |
| 缺失笔数（预期） | ~1146898 笔 | E14 |
| 实际库内笔数 | 0 笔 | E5 |

## 发现

- 交易日 2026-12-09 在 trades 表中没有任何成交记录，对账表和日报均不存在。 〔E1, E2, E5, E10〕
- 相邻交易日 2026-12-08 和 2026-12-10 均有完整 archive 数据且对账通过（completeness=1.0），唯独 2026-12-09 缺失。 〔E13, E14, E15, E16〕
- 采集进程最早 ingested_at 为 2026-12-10T17:43~17:55 UTC（ws/rest/archive），远晚于 2026-12-09 的 UTC 时段，证实该日未被任何来源覆盖。 〔E12〕
- 窗口内无主机睡眠、断线或延迟尖峰事件，排除采集中断导致的局部缺失。 〔E6, E7, E8, E9, E10〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 失败率为 warn 级别（约万分之几），属正常提示，不构成事故。 〔E3〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 下载 OKX 官方归档并补齐交易日 2026-12-09 的数据缺口
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09` — 生成该日的 1 分钟 K 线
- `ticktrace quality run --date 2026-12-09` — 运行质量规则检查
- `ticktrace report daily --day 2026-12-09 --out-dir reports/daily` — 生成日报

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":8.1} |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-08 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.5} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.4} |
| E8 | host_power_log（rule） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":0},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_trun |
| E9 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '20` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":200,"tables":["collector_events"],"elapsed_ms":2.6} |
| E10 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":200,"tables":["trades"],"elapsed_ms":5.3} |
| E11 | catalog（model） | `{}` | ok | {"crypto":[{"exchange":"okx","inst_id":"BTC-USDT","trades_first":"2026-12-07T16:00:00.113Z","trades_last":"2026-12-11T02:20:24.598Z","candles_first":"2026-12-07T16:00:00Z","candles_last":"2026-12-10T1 |
| E12 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS trades, min(ingested_at) AS first_ingested, max(ingested_at) AS last_ingested FROM trades GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","trades","first_ingested","last_ingested"],"rows":[["BTC-USDT","ws",114475,"2026-12-10T17:50:12.366000Z","2026-12-11T02:20:06.383000Z"],["BTC-USDT","rest",6066,"2026-12- |
| E13 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT trade_date, inst_id, archive_count, db_count, ws_count, completeness, passed FROM reconcile_daily FINAL WHERE trade_date IN ('2026-12-07', '2026-12-08', '2026-12-09') ORDER BY trade_date, inst_id"}` | ok | {"columns":["trade_date","inst_id","archive_count","db_count","ws_count","completeness","passed"],"rows":[["2026-12-08","BTC-USDT",799987,799987,0,1.0,1],["2026-12-08","ETH-USDT",346911,346911,0,1.0,1 |
| E14 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",799987,"2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z"],["ETH-USDT","archive",346911,"2026-12-07 |
| E15 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-09 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",775407,"2026-12-09T16:00:00.082000Z","2026-12-10T15:59:59.249000Z"],["ETH-USDT","archive",344386,"2026-12-09 |
| E16 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT trade_date, inst_id, archive_count, db_count, ws_count, completeness, passed FROM reconcile_daily FINAL WHERE trade_date = '2026-12-10' ORDER BY inst_id"}` | ok | {"columns":["trade_date","inst_id","archive_count","db_count","ws_count","completeness","passed"],"rows":[["2026-12-10","BTC-USDT",775407,775407,0,1.0,1],["2026-12-10","ETH-USDT",344386,344386,0,1.0,1 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
