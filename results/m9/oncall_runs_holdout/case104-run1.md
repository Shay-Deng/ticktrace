# 值班报告 case104-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T21:45:24Z
- 模型：qwen3.7-flash；模型调用 15 次；token 输入 228,588、输出 4,977；费用 0.0497 元；耗时 62.9 秒；结束原因：forced:max_tokens

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 info，模型 warning）
- 影响时段（UTC）：2026-12-10T23:00:12Z → 2026-12-11T00:38:04Z

2026-12-11T00:00:00Z 到 00:30:00Z（UTC）ETH-USDT 采集延迟 P99 偏高，根因是主机合盖睡眠导致采集进程暂停。主机在 00:38:04Z 进入 Clamshell Sleep 并持续睡眠至 15:21:56Z；但在 00:00-00:38 期间，主机经历了多次短暂唤醒（darkwake），每次仅几秒到 1 分钟，不足以让采集进程完全恢复 WebSocket 连接。E6 显示 pong_timeout 断线从 2026-12-10T23:00:12Z 持续到 2026-12-11T00:22:43Z，期间网络不可用或连接反复断开。E11 复算显示 00:00-01:00 UTC 这一小时内 ETH-USDT P99 延迟达 29103ms、BTC-USDT 达 51161ms；E18 明细显示部分成交 exch_ts 在 00:11-00:12 UTC 但 recv_ts 在 00:13:15 UTC，延迟约 79 秒，对应主机短暂唤醒后未能稳定重连。受影响的时段为 2026-12-10T23:00:12Z（pong_timeout 首次出现）到 2026-12-11T00:38:04Z（主机正式进入长时间睡眠），其中 00:00-00:30 UTC 是问题被关注的子集。后续主机从 00:38:04Z 起持续睡眠至 15:21:56Z，该时段无实时数据，由次日对账归档补齐。建议保持接电源并关闭合盖睡眠以避免此类中断。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| P99 延迟 (ETH-USDT, 00:00-01:00 UTC) | 29103 ms | E11 |
| P99 延迟 (BTC-USDT, 00:00-01:00 UTC) | 51161 ms | E11 |
| 最大单笔延迟 (ETH-USDT) | 79099 ms | E18 |
| pong_timeout 断线起始 | 2026-12-10T23:00:12Z | E6 |
| 主机合盖睡眠起始 | 2026-12-11T00:38:04Z | E7 |

## 发现

- 2026-12-11T00:00:00Z 到 01:00:00Z UTC 小时内，ETH-USDT ws 成交 P99 延迟为 29103ms，BTC-USDT 为 51161ms，显著高于正常水平（前一小时 ETH-USDT P99 仅 994ms） 〔E11, E16〕
- 高延迟成交的 exch_ts 集中在 00:11-00:12 UTC，recv_ts 集中在 00:13:15 UTC，延迟约 65-79 秒，对应主机短暂维护唤醒时段（00:11:51 入睡 → 00:13:15 唤醒），采集进程未能在短暂唤醒中完成重连 〔E18, E7〕
- collector_events 显示 pong_timeout 断线从 2026-12-10T23:00:12Z 持续到 2026-12-11T00:22:43Z，表明此期间 WebSocket 连接不稳定 〔E6〕
- 主机在 00:38:04Z 进入 Clamshell Sleep 并持续至 15:21:56Z，睡眠期间所有进程暂停，不采集也不记录断线事件 〔E7〕
- 当前无活跃告警（E3/E8），说明 Prometheus 评估可能因主机睡眠或未触发阈值而未报警 〔E3, E8〕

## 观察项

- BTC-USDT 和 ETH-USDT 在 2026-12-11T01:00:00Z 到 02:00:00Z 以及 03:00:00Z 到 15:00:00Z 之间均无 ws 成交，这是主机睡眠导致的预期结果，将由次日对账归档补齐
- BTC-USDT 有 2 个未补齐断档：1 个 open/error（缺 35665 编号）和 1 个 partial/rest（缺 284914 编号，已补 200000 笔），这些断档将在每日对账后用归档兜底补齐
- 质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率极低（万分之几），属于正常提示，不构成事故
- reconcile_daily 显示 2026-12-10 交易日 BTC-USDT 和 ETH-USDT 完整率均为 1.0，对账通过，归档数据已补齐缺失

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），确保采集进程在交易时段持续运行（风险：低；需调整系统电源管理设置）
- 检查并优化 WebSocket 断线重连逻辑，缩短 pong_timeout 检测时间或在检测到连续 pong_timeout 时更早触发告警（风险：中；需代码变更和测试）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","error",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 16:00:00' AND ts < '2026-12-11 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",10,"2026-12-10T17:50:10.991000Z","2026-12-11T15:22:00.616000Z"],["connect","wss://ws.okx.com/ws |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z","min_minutes":10},"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:38:04Z","end":"2026-1 |
| E8 | active_alerts（model） | `{"include_rules": false}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, hour, p99_ms, samples FROM latency_daily WHERE trade_date = '2026-12-11' AND inst_id IN ('ETH-USDT', 'BTC-USDT') ORDER BY inst_id, hour", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["latency_daily"],"elapsed_ms":2.8} |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS samples, quantileExact(0.99)(recv_ts - exch_ts) AS p99_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 01:00:00' AND inst_id IN ('ETH-USDT', 'BTC-USDT') GROUP BY inst_id, hour ORDER ` | ok | {"columns":["inst_id","hour","samples","p99_ms"],"rows":[["BTC-USDT","2026-12-11T00:00:00Z",12692,"51.161421"],["ETH-USDT","2026-12-11T00:00:00Z",3605,"29.103759"]],"row_count":2,"truncated":false,"ma |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS samples, quantileExact(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 01:00:00' AND inst_id IN ('ETH-USDT', 'BTC-USDT') GROUP` | ok | {"columns":["inst_id","hour","samples","p99_ms"],"rows":[["BTC-USDT","2026-12-11T00:00:00Z",12692,51161],["ETH-USDT","2026-12-11T00:00:00Z",3605,29103]],"row_count":2,"truncated":false,"max_rows":20," |
| E12 | run_sql（model） | `{"sql": "SELECT inst_id, toStartOfMinute(exch_ts) AS minute, count() AS trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 01:00:00' AND inst_id = 'ETH-USDT' GROUP BY minute ORDER BY minute LIMIT 30", "max_rows": 60}` | tool_error | [sql_error] NOT_AN_AGGREGATE：Column 'ticktrace_oncall_eval.trades.inst_id' is not under aggregate function and not in GROUP BY keys. In query SELECT inst_id, toStartOfMinute(exch_ts) AS minute, count( |
| E13 | run_sql（model） | `{"sql": "SELECT toStartOfMinute(exch_ts) AS minute, count() AS trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 01:00:00' AND inst_id = 'ETH-USDT' GROUP BY minute ORDER BY minute LIMIT 30", "max_rows": 60}` | ok | {"columns":["minute","trades"],"rows":[["2026-12-11T00:00:00Z",230],["2026-12-11T00:01:00Z",50],["2026-12-11T00:02:00Z",57],["2026-12-11T00:03:00Z",97],["2026-12-11T00:04:00Z",148],["2026-12-11T00:05: |
| E14 | run_sql（model） | `{"sql": "SELECT inst_id, dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 01:00:00' AND inst_id = 'ETH-USDT' ORDER BY latency_ms DESC LIMIT 20", "max_rows": 20}` | ok | {"columns":["inst_id","latency_ms"],"rows":[["ETH-USDT",79099],["ETH-USDT",78098],["ETH-USDT",74351],["ETH-USDT",74344],["ETH-USDT",69042],["ETH-USDT",67859],["ETH-USDT",67857],["ETH-USDT",67179],["ET |
| E15 | run_sql（model） | `{"sql": "SELECT inst_id, exch_ts, recv_ts, dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 01:00:00' AND inst_id = 'ETH-USDT' ORDER BY latency_ms DESC LIMIT 10", "max_rows": 10}` | ok | {"columns":["inst_id","exch_ts","recv_ts","latency_ms"],"rows":[["ETH-USDT","2026-12-11T00:11:55.988000Z","2026-12-11T00:13:15.087495Z",79099],["ETH-USDT","2026-12-11T00:11:56.992000Z","2026-12-11T00: |
| E16 | run_sql（model） | `{"sql": "SELECT toStartOfHour(exch_ts) AS hour, count() AS trades, quantileExact(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 23:00:00' AND exch_ts < '2026-12-11 01:00:00' AND inst_id = 'ETH-USDT' GROUP BY hour ORDER BY hour", ` | ok | {"columns":["hour","trades","p99_ms"],"rows":[["2026-12-10T23:00:00Z",11934,994],["2026-12-11T00:00:00Z",3605,29103]],"row_count":2,"truncated":false,"max_rows":20,"tables":["trades"],"elapsed_ms":10. |
| E17 | run_sql（model） | `{"sql": "SELECT dateDiff('hour', exch_ts, '2026-12-11 00:00:00') AS hours_before, count() AS cnt FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10 23:00:00' AND exch_ts < '2026-12-11 01:00:00' AND dateDiff('millisecond', exch_ts, recv_ts) > 10000 GROUP BY hours_befo` | tool_error | [sql_error] ILLEGAL_TYPE_OF_ARGUMENT：A value of illegal type was provided as 3rd argument 'enddate' to function 'dateDiff'. Expected: Date[32] or DateTime[64], got: String: In scope SELECT dateDiff('h |
| E18 | run_sql（model） | `{"sql": "SELECT inst_id, exch_ts, recv_ts, dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10 23:00:00' AND exch_ts < '2026-12-11 01:00:00' AND dateDiff('millisecond', exch_ts, recv_ts) > 50000 ORDER BY latency_` | ok | {"columns":["inst_id","exch_ts","recv_ts","latency_ms"],"rows":[["ETH-USDT","2026-12-11T00:11:55.988000Z","2026-12-11T00:13:15.087495Z",79099],["ETH-USDT","2026-12-11T00:11:56.992000Z","2026-12-11T00: |
| E19 | run_sql（model） | `{"sql": "SELECT count() AS cnt FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND recv_ts >= '2026-12-11 00:00:00' AND recv_ts < '2026-12-11 01:00:00' AND exch_ts < '2026-12-11 00:00:00'", "max_rows": 10}` | ok | {"columns":["cnt"],"rows":[[0]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":17.8} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
