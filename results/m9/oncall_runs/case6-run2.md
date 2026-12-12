# 值班报告 case6-run2

- 触发：daily；交易日（UTC+8）：2026-12-10；时间：2026-12-12T02:11:18Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 24,838、输出 3,606；费用 0.0079 元；耗时 33.6 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

交易日 2026-12-10 数据完整（archive 来源共 1,119,793 笔），对账通过（completeness=1.0）。ws 成交为 0 是因为实时采集于 2026-12-10 17:50 UTC 才启动，该交易日窗口（UTC 2026-12-09T16:00Z–2026-12-10T16:00Z）全部在采集启动前，属预期行为。质量规则失败率为 warn 级正常范围内。

## 发现

- 对账通过，completeness=1.0，无缺失 〔E1, E2〕
- 质量规则失败率为 warn 级正常水平，不构成事故 〔E3〕

## 观察项

- 规则发现称'E10: 交易日 2026-12-10 在 trades 里没有任何成交'——E10 的 SQL 查询条件为 source='ws'，实际指 ws 来源成交为零。E5 确认有 archive 来源成交 BTC 775407 笔、ETH 344386 笔，总计 1,119,793 笔，数据完整。
- 实时采集从 2026-12-10 17:50 UTC 开始，该交易日窗口（UTC 2026-12-09T16:00Z–2026-12-10T16:00Z）全部在采集启动之前，ws_count=0 和 ws_completeness=0.0 是预期行为，非故障。
- trades_volume_jump 失败率 0.0285%、trades_ts_disorder 失败率 0.0001%，均为 warn 级提示规则，手册指出每日万分之几的失败属正常范围。

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-10"}` | ok | {"summary":{"day":"2026-12-10","generated_at":"2026-12-11T02:19:31+00:00","commit":"2418abb78b","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7754 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-10"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-10","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-09T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-09T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-09 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",775407,"2026-12-09T16:00:00.082000Z","2026-12-10T15:59:59.249000Z"],["ETH-USDT","archive",344386,"2026-12-09 |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-09 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":4.4} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-09 16:00:00' AND ts < '2026-12-10 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":3.5} |
| E8 | host_power_log（rule） | `{"start": "2026-12-09T16:00:00Z", "end": "2026-12-10T16:00:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-09T16:00:00Z","end":"2026-12-10T16:00:00Z","min_minutes":0},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_trun |
| E9 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-09 16:00:00' AND ts < '20` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":200,"tables":["collector_events"],"elapsed_ms":4.4} |
| E10 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-09 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":200,"tables":["trades"],"elapsed_ms":9.2} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
