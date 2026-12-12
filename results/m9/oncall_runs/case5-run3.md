# 值班报告 case5-run3

- 触发：daily；交易日（UTC+8）：2026-12-08；时间：2026-12-12T02:27:35Z
- 模型：qwen3.7-flash；模型调用 7 次；token 输入 95,165、输出 10,871；费用 0.0277 元；耗时 119.5 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

交易日 2026-12-08 数据完整，对账通过（completeness=1.0），trades_volume_jump 和 trades_ts_disorder 均为 warn 级提示规则，失败率在正常范围内（最近一次运行 0.0330%），不构成事故。该日所有成交来自 archive（ws_count=0），因采集进程 2026-12-10T17:50 UTC 才上线，此前只有归档数据导入，属预期行为。

## 发现

- 2026-12-08 对账通过，BTC-USDT 和 ETH-USDT completeness 均为 1.0，archive_count = db_count 〔E1, E2, E11〕
- 该日所有成交 source=archive（BTC-USDT 799987 笔、ETH-USDT 346911 笔），ws_count=0，因采集进程尚未上线 〔E1, E2, E5, E11〕
- trades_volume_jump 为 warn 级规则，最近一次运行失败率 379/1146898 = 0.0330%，接近 warn 级预期的万分之几量级；早期运行 20443 失败因 quarantine_truncated 被截断，非真实值 〔E3, E14〕
- trades_ts_disorder 仅 1 笔失败（1/1146898 = 0.0001%），属正常范围 〔E3〕
- 主机窗口内无睡眠、无断线事件、无延迟尖峰 〔E8, E9, E10〕
- 无告警触发 〔E4〕

## 观察项

- 规则发现中 E10 称'交易日 2026-12-08 在 trades 里没有任何成交'，实为该日无 ws 成交（SQL 条件 source='ws'），archive 成交共 1146898 笔。
- trades_volume_jump 早期运行失败率偏高（2.55%）系 quarantine 截断所致，非真实分布。若后续运行仍持续高于万分之几，建议检查 quality.yaml 中阈值是否适配 archive 数据分布。
- BTC-USDT median_size=0.00021、p99_size=0.2645、p999_size=0.9475（E13），ETH-USDT median_size=0.00535、p99_size=4.966、p999_size=20.0（E13），size 分布与实时数据可能不同，影响 volume_jump 规则阈值校准。

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-08"}` | ok | {"summary":{"day":"2026-12-08","generated_at":"2026-12-10T22:38:01+00:00","commit":"377969dc4a","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7999 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-07", "end": "2026-12-08"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-08","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",799987,"2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z"],["ETH-USDT","archive",346911,"2026-12-07 |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-07 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":3.6} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-07 16:00:00' AND ts < '2026-12-08 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.8} |
| E8 | host_power_log（rule） | `{"start": "2026-12-07T16:00:00Z", "end": "2026-12-08T16:00:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-07T16:00:00Z","end":"2026-12-08T16:00:00Z","min_minutes":0},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_trun |
| E9 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-07 16:00:00' AND ts < '20` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":200,"tables":["collector_events"],"elapsed_ms":3.3} |
| E10 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":200,"tables":["trades"],"elapsed_ms":8.5} |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, source, count() AS trades FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","trades"],"rows":[["BTC-USDT","archive",799987],["ETH-USDT","archive",346911]],"row_count":2,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms":21.7} |
| E12 | reconcile_status（model） | `{"start": "2026-12-08", "end": "2026-12-08"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-08","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E13 | run_sql（model） | `{"sql": "SELECT inst_id, source, quantileExact(0.5)(size) AS median_size, quantileExact(0.99)(size) AS p99_size, quantileExact(0.999)(size) AS p999_size, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, s` | ok | {"columns":["inst_id","source","median_size","p99_size","p999_size","cnt"],"rows":[["BTC-USDT","archive","0.00021000","0.26453713","0.94751075",799987],["ETH-USDT","archive","0.00535000","4.96620000", |
| E14 | quality_results（model） | `{"rule": "trades_volume_jump", "start": "2026-12-10T22:27:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 10}` | ok | {"query":{"target":null,"rule":"trades_volume_jump","passed":null,"start":"2026-12-10T22:27:00Z","end":"2026-12-10T22:38:30Z"},"row_count":7,"failed_rows":7,"failed_rules":["trades.trades_volume_jump" |
| E15 | run_sql（model） | `{"sql": "SELECT inst_id, source, count() AS cnt, quantileExact(0.5)(size) AS median_size FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt","median_size"],"rows":[["BTC-USDT","archive",799987,"0.00021000"],["ETH-USDT","archive",346911,"0.00535000"]],"row_count":2,"truncated":false,"max_rows":100,"table |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
