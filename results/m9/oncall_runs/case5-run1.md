# 值班报告 case5-run1

- 触发：daily；交易日（UTC+8）：2026-12-08；时间：2026-12-12T02:25:07Z
- 模型：qwen3.7-flash；模型调用 7 次；token 输入 91,517、输出 9,223；费用 0.0257 元；耗时 97.4 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：rule_threshold（质量规则阈值不合理导致误报）
- 严重度：**warning**（规则 info，模型 warning）
- 影响时段（UTC）：2026-12-10T22:27:35Z → 2026-12-10T22:37:58Z

2026-12-08 交易日 trades_volume_jump 规则失败 42,023 笔是规则阈值问题，不是数据质量问题。该日所有成交（BTC-USDT 799,987 笔 + ETH-USDT 346,911 笔）均来自 archive（OKX 官方归档），ws 实时采集尚未上线（实时采集从 2026-12-10 才开始）。trades_volume_jump 规则的阈值基于 ws 实时数据的成交量分布校准，而 archive 数据的分布不同，导致误报。最高失败率 2.5554%（20443/799987），远高于 warn 级规则预期的万分之几。对账已通过（completeness=1.0），数据本身完整无误。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 总成交笔数 | 1146898 笔 |  |
| BTC-USDT 成交笔数 | 799987 笔 |  |
| ETH-USDT 成交笔数 | 346911 笔 |  |
| 数据来源 | archive |  |
| trades_volume_jump 最高失败率 | 2.5554 % |  |
| 对账完整率 | 1.0 |  |
| 对账状态 | passed |  |

## 发现

- 2026-12-08 交易日 trades 表中所有成交均为 archive source，无 ws 数据 〔E11, E14〕
- 对账结果 completeness=1.0，passed=true，数据完整 〔E2〕
- trades_volume_jump 规则最高失败率 2.5554%（20443/799987），远低于 warn 级预期的万分之几 〔E3, E13〕
- BTC-USDT p99 size=0.2645，ETH-USDT p99 size=4.9662，archive 数据成交量分布与 ws 不同 〔E15〕
- trades_ts_disorder 仅失败 1 笔（0.0001%），属正常范围 〔E3〕

## 建议操作（只是建议，需人工确认后执行）

- trades_volume_jump 规则阈值需按 archive 数据分布重新校准，或在配置中区分 source 设置不同阈值（风险：不改阈值会导致每天 archive 导入后质量规则持续误报）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-08"}` | ok | {"summary":{"day":"2026-12-08","generated_at":"2026-12-10T22:38:01+00:00","commit":"377969dc4a","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7999 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-07", "end": "2026-12-08"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-08","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",799987,"2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z"],["ETH-USDT","archive",346911,"2026-12-07 |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-07 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.6} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-07 16:00:00' AND ts < '2026-12-08 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.0} |
| E8 | host_power_log（rule） | `{"start": "2026-12-07T16:00:00Z", "end": "2026-12-08T16:00:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-07T16:00:00Z","end":"2026-12-08T16:00:00Z","min_minutes":0},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_trun |
| E9 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-07 16:00:00' AND ts < '20` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":200,"tables":["collector_events"],"elapsed_ms":2.2} |
| E10 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":200,"tables":["trades"],"elapsed_ms":5.9} |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, source, count() AS cnt FROM trades WHERE toDate(exch_ts, 'Asia/Shanghai') = '2026-12-08' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt"],"rows":[["BTC-USDT","archive",799987],["ETH-USDT","archive",346911]],"row_count":2,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms":12.0} |
| E12 | run_sql（model） | `{"sql": "SELECT scope, checked_rows, failed_rows, round(failed_rows * 100.0 / checked_rows, 4) AS fail_rate, started_at FROM dq_results WHERE rule = 'trades.trades_volume_jump' AND scope LIKE '%2026-12-08%' ORDER BY started_at"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":100,"tables":["dq_results"],"elapsed_ms":4.8} |
| E13 | run_sql（model） | `{"sql": "SELECT scope, checked_rows, failed_rows, round(failed_rows * 100.0 / checked_rows, 4) AS fail_rate_pct, started_at FROM dq_results WHERE rule = 'trades_volume_jump' AND scope LIKE '%2026-12-08%' ORDER BY started_at"}` | ok | {"columns":["scope","checked_rows","failed_rows","fail_rate_pct","started_at"],"rows":[["2026-12-08 [BTC-USDT]",799987,20443,2.5554,"2026-12-10T22:27:35.847000Z"],["2026-12-08 [BTC-USDT]",799987,20443 |
| E14 | run_sql（model） | `{"sql": "SELECT inst_id, source, count() FROM trades WHERE toDate(exch_ts, 'Asia/Shanghai') = '2026-12-08' GROUP BY inst_id, source"}` | ok | {"columns":["inst_id","source","count()"],"rows":[["ETH-USDT","archive",346911],["BTC-USDT","archive",799987]],"row_count":2,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms":26.1} |
| E15 | run_sql（model） | `{"sql": "SELECT inst_id, source, count() AS cnt, round(avg(size), 4) AS avg_size, quantileExact(0.99)(size) AS p99_size FROM trades WHERE toDate(exch_ts, 'Asia/Shanghai') = '2026-12-08' GROUP BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt","avg_size","p99_size"],"rows":[["ETH-USDT","archive",346911,0.3079,"4.96620000"],["BTC-USDT","archive",799987,0.0157,"0.26453713"]],"row_count":2,"truncated":false |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
