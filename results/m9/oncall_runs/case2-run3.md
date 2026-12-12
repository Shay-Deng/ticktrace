# 值班报告 case2-run3

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-12T02:08:33Z
- 模型：qwen3.7-flash；模型调用 8 次；token 输入 107,341、输出 12,818；费用 0.0317 元；耗时 120.2 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09（UTC+8，对应 UTC 2026-12-08T16:00Z 至 2026-12-09T16:00Z）BTC-USDT 和 ETH-USDT 两个交易对的成交数据完全缺失。trades 表在该 UTC 区间无任何记录（E5、E10、E15、E16），因此也没有生成该日的日报（E1）和对账记录（E2）。

根因：历史回补仅覆盖了 2026-12-07 和 2026-12-08（UTC+8）的交易数据（E12，ingested_at 为 2026-12-10T17:43-17:45Z），而每日作业从上线当天起只处理"前一天"，未自动回补 2026-12-09 这一天的数据。采集进程于 2026-12-10T17:50Z 才开始实时采集，因此 2026-12-09 全天无 ws 数据，也无归档补齐。窗口内主机无睡眠（E8）、无断线事件（E7、E9），排除其他原因。

修复办法：执行 `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` 下载 OKX 官方归档并补齐，随后运行 `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09`、`ticktrace quality run --date 2026-12-09`、`ticktrace report daily --day 2026-12-09 --out-dir reports/daily`。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 2026-12-09 UTC+8 |  |
| 缺失 UTC 区间 | 2026-12-08T16:00:00Z 至 2026-12-09T16:00:00Z |  |
| 缺失交易对 | BTC-USDT, ETH-USDT |  |
| 缺失笔数 | 0 笔（trades 表为空） |  |

## 发现

- 交易日 2026-12-09 在 trades 表中无任何成交记录，导致无日报和对账。 〔E5, E10, E15, E16〕
- 历史回补仅覆盖 2026-12-07 和 2026-12-08（UTC+8），ingested_at 为 2026-12-10T17:43-17:45Z；2026-12-09 未被回补覆盖。 〔E12〕
- 窗口内主机无睡眠、无断线事件，排除采集进程暂停的可能。 〔E8, E7, E9〕
- 质量规则 failures 均为 warn 级（trades_volume_jump、trades_ts_disorder），失败率极低（~0.03% 和 ~0.0001%），属正常提示，非事故。 〔E3〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 下载 OKX 官方归档并补齐 2026-12-09 交易日的缺失数据

未采纳的建议：
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09 && ticktrace quality run --date 2026-12-09 && ticktrace report daily --day 2026-12-09 --out-dir reports/daily`：含写入、删除或 shell 拼接

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":16.4} |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-08 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":7.4} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":3.9} |
| E8 | host_power_log（rule） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":0},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_trun |
| E9 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '20` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":200,"tables":["collector_events"],"elapsed_ms":7.8} |
| E10 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":200,"tables":["trades"],"elapsed_ms":12.9} |
| E11 | catalog（model） | `{}` | ok | {"crypto":[{"exchange":"okx","inst_id":"BTC-USDT","trades_first":"2026-12-07T16:00:00.113Z","trades_last":"2026-12-11T02:20:24.598Z","candles_first":"2026-12-07T16:00:00Z","candles_last":"2026-12-10T1 |
| E12 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT toDate(exch_ts) AS trade_date_utc, count() AS cnt, min(ingested_at) AS first_ingest, max(ingested_at) AS last_ingest FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY trade_date_utc ORDER BY trade_date_utc"}` | ok | {"columns":["trade_date_utc","cnt","first_ingest","last_ingest"],"rows":[["2026-12-07",415072,"2026-12-10T17:43:01.022000Z","2026-12-10T17:45:43.320000Z"],["2026-12-08",731826,"2026-12-10T17:43:02.350 |
| E13 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, source, count() AS cnt, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades WHERE toDate(exch_ts) = '2026-12-09' GROUP BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt","first_exch","last_exch"],"rows":[["BTC-USDT","archive",318311,"2026-12-09T16:00:00.082000Z","2026-12-09T23:59:59.934000Z"],["ETH-USDT","archive",151335,"2026-12-0 |
| E14 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS cnt, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE toDate(exch_ts) = '2026-12-09' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt","first_ts","last_ts"],"rows":[["BTC-USDT","archive",318311,"2026-12-09T16:00:00.082000Z","2026-12-09T23:59:59.934000Z"],["ETH-USDT","archive",151335,"2026-12-09T16 |
| E15 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT toDate(exch_ts) AS d, count() FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY d"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":6.6} |
| E16 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, count() FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY trade_date"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":11.4} |
| E17 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT toDate(exch_ts) AS d, count() FROM trades WHERE exch_ts >= '2026-12-09 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY d"}` | ok | {"columns":["d","count()"],"rows":[["2026-12-09",469646],["2026-12-10",650147]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":6.5} |
| E18 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, source, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-09 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt"],"rows":[["BTC-USDT","archive",775407],["ETH-USDT","archive",344386]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":32.6} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
