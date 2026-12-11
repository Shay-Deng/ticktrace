# 值班报告 case5-run2

- 触发：daily；交易日（UTC+8）：2026-12-08；时间：2026-12-11T21:29:01Z
- 模型：qwen3.7-flash；模型调用 9 次；token 输入 118,963、输出 3,526；费用 0.0266 元；耗时 41.0 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：rule_threshold（质量规则阈值不合理导致误报）
- 严重度：**warning**（规则 info，模型 warning）
- 影响时段（UTC）：2026-12-10T22:27:35Z → 2026-12-10T22:27:44Z

trades_volume_jump 规则在 2026-12-08 日报中显示 failed=42,023，实为规则阈值问题导致的误报。前两次运行（22:27:35 和 22:27:44 UTC）因 quarantine_truncated=true 使近期中位数计算异常，各误报 20,443 笔；后续运行恢复正常（BTC 238/799987=0.03%，ETH 141/346911=0.04%），属 warn 级规则预期内的低失败率。数据本身完整无误：对账通过 completeness=1.0，无断档，无主机睡眠或网络中断。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 日报累计失败笔数 | 42023 笔 |  |
| quarantine_truncated 误报笔数 | 40886 笔 | E14, E15 |
| 正常失败笔数 | 1114 笔 | E15 |
| BTC-USDT 正常失败率 | 0.03 % |  |
| ETH-USDT 正常失败率 | 0.04 % |  |

## 发现

- 日报 failed=42,023 是 7 次运行失败数之和，其中前两次因 quarantine_truncated 产生大量误报 〔E1, E3, E15〕
- quarantine_truncated=true 时 failed_rows 从 238 跳至 20,443，说明中位数计算窗口被截断导致阈值过低 〔E14〕
- 后续运行恢复正常，BTC 238/799987=0.03%，ETH 141/346911=0.04%，符合 warn 级规则万分之几失败的预期 〔E3, E15〕
- 对账通过 completeness=1.0，ws_count=0 因实时链路未上线（2026-12-10 才启动），所有数据来自 archive，无断档 〔E1, E2, E5, E6〕
- trades_ts_disorder 仅 1 笔失败，warn 级，属正常波动 〔E1, E3〕
- 当前无告警触发，主机无睡眠记录，无 collector_events 断线事件 〔E4, E7, E8〕

## 建议操作（只是建议，需人工确认后执行）

- 修复 trades_volume_jump 规则中 quarantine 窗口截断逻辑，确保中位数计算基于足够样本；或提高 quarantine 最小样本量阈值（风险：修改规则需评审 config/quality.yaml，避免过度放宽导致漏报真实 volume jump）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-08"}` | ok | {"summary":{"day":"2026-12-08","generated_at":"2026-12-10T22:38:01+00:00","commit":"377969dc4a","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7999 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-07", "end": "2026-12-08"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-08","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",799987,"2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z"],["ETH-USDT","archive",346911,"2026-12-07 |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-07 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":4.0} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-07 16:00:00' AND ts < '2026-12-08 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":4.0} |
| E8 | host_power_log（rule） | `{"start": "2026-12-07T16:00:00Z", "end": "2026-12-08T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-07T16:00:00Z","end":"2026-12-08T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, size FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND inst_id = 'BTC-USDT' ORDER BY size DESC LIMIT 20", "max_rows": 20}` | ok | {"columns":["inst_id","size"],"rows":[["BTC-USDT","15.78313000"],["BTC-USDT","15.75154000"],["BTC-USDT","14.85253216"],["BTC-USDT","14.24369365"],["BTC-USDT","12.78720000"],["BTC-USDT","12.74482914"], |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, quantileExact(0.5)(size) AS p50, quantileExact(0.99)(size) AS p99, quantileExact(0.999)(size) AS p999, quantileExact(1)(size) AS max_size FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND inst_id = 'BTC-USDT'", "max_rows": 10}` | tool_error | [sql_error] NOT_AN_AGGREGATE：Column 'ticktrace_oncall_eval.trades.inst_id' is not under aggregate function and not in GROUP BY keys. In query SELECT inst_id, quantileExact(0.5)(size) AS p50, quantileE |
| E11 | run_sql（model） | `{"sql": "SELECT quantileExact(0.5)(size) AS p50, quantileExact(0.99)(size) AS p99, quantileExact(0.999)(size) AS p999, quantileExact(1)(size) AS max_size FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND inst_id = 'BTC-USDT'", "max_rows": 10}` | ok | {"columns":["p50","p99","p999","max_size"],"rows":[["0.00021000","0.26453713","0.94751075","15.78313000"]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":35.9} |
| E12 | run_sql（model） | `{"sql": "SELECT quantileExact(0.5)(size) AS p50, quantileExact(0.99)(size) AS p99, quantileExact(0.999)(size) AS p999, quantileExact(1)(size) AS max_size FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND inst_id = 'ETH-USDT'", "max_rows": 10}` | ok | {"columns":["p50","p99","p999","max_size"],"rows":[["0.00535000","4.96620000","20.00000000","263.11870000"]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":13.7} |
| E13 | run_sql（model） | `{"sql": "SELECT rule, scope, checked_rows, failed_rows, started_at FROM dq_results WHERE rule = 'trades_volume_jump' AND scope LIKE '%2026-12-08%' ORDER BY started_at DESC LIMIT 10", "max_rows": 10}` | ok | {"columns":["rule","scope","checked_rows","failed_rows","started_at"],"rows":[["trades_volume_jump","2026-12-08",1146898,379,"2026-12-10T22:37:58.613000Z"],["trades_volume_jump","2026-12-08 [ETH-USDT] |
| E14 | run_sql（model） | `{"sql": "SELECT started_at, scope, checked_rows, failed_rows, detail FROM dq_results WHERE rule = 'trades_volume_jump' AND scope LIKE '%2026-12-08 [BTC-USDT]%' ORDER BY started_at DESC LIMIT 5", "max_rows": 5}` | ok | {"columns":["started_at","scope","checked_rows","failed_rows","detail"],"rows":[["2026-12-10T22:28:43.807000Z","2026-12-08 [BTC-USDT]",799987,238,"{}"],["2026-12-10T22:28:00.748000Z","2026-12-08 [BTC- |
| E15 | run_sql（model） | `{"sql": "SELECT started_at, scope, checked_rows, failed_rows FROM dq_results WHERE rule = 'trades_volume_jump' AND scope LIKE '%2026-12-08%' ORDER BY started_at ASC", "max_rows": 20}` | ok | {"columns":["started_at","scope","checked_rows","failed_rows"],"rows":[["2026-12-10T22:27:35.847000Z","2026-12-08 [BTC-USDT]",799987,20443],["2026-12-10T22:27:44.692000Z","2026-12-08 [BTC-USDT]",79998 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
