# 值班报告 case4-run2

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T22:40:37Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 73,138、输出 5,639；费用 0.0191 元；耗时 57.0 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-10T17:50:00Z → 2026-12-11T00:30:00Z

ETH-USDT 采集延迟 P99 超过 1000ms 告警属实。主因是 2026-12-11T00:03:01Z 起主机进入 Clamshell Sleep（合盖睡眠），采集进程暂停，恢复后出现大量积压导致延迟飙升（00:00 小时 P99 达 47903ms）。此外 18:00-22:00 期间 P99 也普遍偏高（1324-1618ms），可能与网络波动有关。质量规则失败为 warn 级且失败率极低，属正常现象。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 延迟 P99 | 1215 ms |  |
| 00:00 小时 P99 | 47903 ms |  |
| 主机睡眠时间 | 2026-12-11T00:03:01Z 起多次 Clamshell Sleep |  |
| 质量规则失败率 (trades_ts_disorder) | 8.7e-05 % |  |
| 质量规则失败率 (trades_volume_jump) | 0.033 % |  |

## 发现

- 告警值 1214ms 与数据复算结果 1215ms 基本一致，确认延迟超标真实存在。 〔E3, E11〕
- 00:00 小时 P99 高达 47903ms，是拉高整体 P99 的主因；其他小时 P99 在 415-1618ms 之间，部分也超标。 〔E14〕
- 主机在 2026-12-11T00:03:01Z 后进入 Clamshell Sleep（合盖睡眠），每次持续十几秒到几分钟，导致采集进程暂停。 〔E7〕
- 质量规则 trades_ts_disorder 和 trades_volume_jump 失败，但均为 warn 级，失败率分别为 0.000087% 和 0.033%，属正常范围。 〔E2〕
- gaps 表无未补齐断档（status != 'filled' 记录为空），断档已处理。 〔E5〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠，避免采集进程因主机睡眠而暂停。（风险：低）
- 检查 18:00-22:00 期间的高延迟是否与网络波动或交易所推送延迟有关。（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"ETH-USDT"},"value":1214.0,"threshold":{"op":">","value":1000},"for_s":900,"active_at |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.5} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"sql": "SELECT trade_date, inst_id, hour, p99_ms, offset_ms FROM latency_daily WHERE inst_id = 'ETH-USDT' AND trade_date >= '2026-12-10' ORDER BY trade_date, hour", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["latency_daily"],"elapsed_ms":4.9} |
| E9 | run_sql（model） | `{"sql": "SELECT ts, offset_ms, rtt_ms FROM clock_offsets WHERE ts >= '2026-12-10T17:50:00' AND ts < '2026-12-11T00:30:00' ORDER BY ts LIMIT 20", "max_rows": 20}` | ok | {"columns":["ts","offset_ms","rtt_ms"],"rows":[["2026-12-10T17:50:10.696000Z",102.220458984375,368.907],["2026-12-10T17:55:21.250000Z",6.658447265625,198.465],["2026-12-10T17:58:24.304000Z",10.2006835 |
| E10 | run_sql（model） | `{"sql": "SELECT quantileExact(0.99)(recv_ts - exch_ts) AS p99_ms, count() AS samples FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND exch_ts >= '2026-12-10T17:50:00' AND exch_ts < '2026-12-11T00:30:00'", "max_rows": 5}` | ok | {"columns":["p99_ms","samples"],"rows":[["1.215340",52339]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":21.1} 注意：这条 SQL 把两个时间列直接相减，ClickHouse 给出的单位是秒（可带小数），不是毫秒；要毫秒请用 |
| E11 | run_sql（model） | `{"sql": "SELECT quantileExact(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms, count() AS samples FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND exch_ts >= '2026-12-10T17:50:00' AND exch_ts < '2026-12-11T00:30:00'", "max_rows": 5}` | ok | {"columns":["p99_ms","samples"],"rows":[[1215,52339]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":7.2} |
| E12 | run_sql（model） | `{"sql": "SELECT quantileExact(0.5)(dateDiff('millisecond', exch_ts, recv_ts)) AS p50_ms, quantileExact(0.9)(dateDiff('millisecond', exch_ts, recv_ts)) AS p90_ms, quantileExact(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms, quantileExact(0.999)(dateDiff('millisecond', exch_ts, recv_ts)) ` | ok | {"columns":["p50_ms","p90_ms","p99_ms","p999_ms","max_ms"],"rows":[[90,407,1215,18649,79099]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":6.8} |
| E13 | run_sql（model） | `{"sql": "SELECT hour, count() AS samples, quantileExact(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND exch_ts >= '2026-12-10T17:50:00' AND exch_ts < '2026-12-11T00:30:00' GROUP BY hour ORDER BY hour", "max_rows": 20}` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier `hour` in scope SELECT hour, count() AS samples, quantileExact(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE |
| E14 | run_sql（model） | `{"sql": "SELECT toStartOfHour(exch_ts) AS hour, count() AS samples, quantileExact(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND exch_ts >= '2026-12-10 17:50:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY hour ORDER BY hour",` | ok | {"columns":["hour","samples","p99_ms"],"rows":[["2026-12-10T17:00:00Z",739,415],["2026-12-10T18:00:00Z",7340,1618],["2026-12-10T19:00:00Z",7750,1324],["2026-12-10T20:00:00Z",7977,785],["2026-12-10T21: |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
