# 值班报告 case4-run1

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T21:40:43Z
- 模型：qwen3.7-flash；模型调用 7 次；token 输入 89,461、输出 3,047；费用 0.0203 元；耗时 33.9 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：latency（延迟超标）
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-10T22:20:57Z → 2026-12-11T00:30:00Z

ETH-USDT 采集延迟 P99 超过 1,000 ms 告警正在触发（当前值 1,214 ms）。原因是 2026-12-10T22:20Z 之后 ETH-USDT WebSocket 连接频繁断开（ConnectionClosedError 和 6 次 pong_timeout），加上 00:03-00:22 UTC 期间主机多次合盖睡眠（Clamshell Sleep），导致采集进程中断和重连，延迟显著升高。trades 数据显示 00:00 UTC 时段 P99 延迟升至 47.9 ms（23:00 时段仅 ~1 ms），数据量也从 11,934 笔降至 2,415 笔。对账尚未运行（每日作业未触发），但无未补齐断档，预计次日对账后可恢复完整率 1。质量规则 failures 为 warn 级，属正常范围。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 告警触发时间 | 2026-12-11T00:10:00Z UTC |  |
| 当前 P99 延迟 | 1214 ms |  |
| 断线起始时间 | 2026-12-10T22:20:57Z UTC |  |
| pong_timeout 断线次数 | 6 次 |  |
| 主机睡眠时段 | 00:03-00:22 UTC UTC |  |
| 00:00 UTC 时段 P99 延迟 | 47.9 ms |  |
| 23:00 UTC 时段 P99 延迟 | 0.994 ms |  |

## 发现

- ETH-USDT 延迟 P99 超过 1,000 ms 告警正在触发，当前值 1,214 ms。 〔E3〕
- 2026-12-10T22:20Z 起 ETH-USDT 发生 ConnectionClosedError 断开，随后 23:00Z 起出现 6 次 pong_timeout 断开，持续至 00:22Z。 〔E6〕
- 00:03-00:22 UTC 期间主机多次合盖睡眠（Clamshell Sleep），每段 1-3 分钟，采集进程在此期间暂停。 〔E7〕
- trades 数据显示 ETH-USDT 在 00:00 UTC 时段 P99 延迟升至 47.9 ms（相比 23:00 时段的 ~1 ms），成交笔数从 11,934 降至 2,415。 〔E12, E4〕
- clock_offsets 显示时钟偏差在 ±20ms 以内，rtt 约 170-205ms，无异常。 〔E13〕
- gaps 表无未补齐断档，对账尚未运行（reconcile_status 为空）。 〔E5, E1〕
- 质量规则 trades_ts_disorder 和 trades_volume_jump 失败率为 warn 级，属正常提示。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程因主机睡眠而暂停。（风险：低）
- 检查 ETH-USDT WebSocket 连接的稳定性，确认 pong_timeout 是否由网络波动或 OKX 侧推送策略引起。如持续发生，联系 OKX 支持或调整心跳间隔。（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"ETH-USDT"},"value":1214.0,"threshold":{"op":">","value":1000},"for_s":900,"active_at |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.3} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT trade_date, inst_id, hour, p99_ms, samples FROM latency_daily WHERE trade_date = '2026-12-10' AND inst_id = 'ETH-USDT' ORDER BY hour"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["latency_daily"],"elapsed_ms":3.6} |
| E9 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, hour, count() AS n, quantileExactWeighted(0.99)(recv_ts - exch_ts) / 1000 AS p99_ms FROM (SELECT inst_id, toStartOfHour(exch_ts) AS hour, dateDiff('millisecond', exch_ts, recv_ts) AS latency FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression or function identifier `recv_ts` in scope SELECT inst_id, hour, count() AS n, quantileExactWeighted(0.99)(recv_ts - exch_ts) / 1000 AS p99_ms FROM (SE |
| E10 | sql_schema（model） | `{}` | ok | {"database":"ticktrace_oncall_eval","tables":{"ashare_adj_factor":[["code","LowCardinality(String)"],["ex_date","Date"],["fore_factor","Decimal(18, 8)"],["back_factor","Decimal(18, 8)"],["adjust_facto |
| E11 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS n, quantileExactWeighted(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) / 1000 AS p99_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10 23:00:00' AND exch_ts < '2026-12-11 00:30` | tool_error | [sql_error] NUMBER_OF_ARGUMENTS_DOESNT_MATCH：Aggregate function quantileExactWeighted requires two arguments. (NUMBER_OF_ARGUMENTS_DOESNT_MATCH)) |
| E12 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS n, quantileExactWeighted(0.99)(dateDiff('millisecond', exch_ts, recv_ts), 1) / 1000 AS p99_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10 23:00:00' AND exch_ts < '2026-12-11 00` | ok | {"columns":["inst_id","hour","n","p99_ms"],"rows":[["ETH-USDT","2026-12-10T23:00:00Z",11934,0.994],["ETH-USDT","2026-12-11T00:00:00Z",2415,47.903]],"row_count":2,"truncated":false,"max_rows":50,"table |
| E13 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT ts, offset_ms, rtt_ms FROM clock_offsets WHERE ts >= '2026-12-10 22:00:00' AND ts < '2026-12-11 00:30:00' ORDER BY ts"}` | ok | {"columns":["ts","offset_ms","rtt_ms"],"rows":[["2026-12-10T22:00:02.931000Z",3.37841796875,187.660791],["2026-12-10T22:05:04.911000Z",10.423095703125,181.756663],["2026-12-10T22:10:06.993000Z",5.5493 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
