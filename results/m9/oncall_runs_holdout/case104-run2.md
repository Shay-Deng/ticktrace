# 值班报告 case104-run2

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T21:46:27Z
- 模型：qwen3.7-flash；模型调用 11 次；token 输入 165,951、输出 5,992；费用 0.0380 元；耗时 63.4 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：network_disconnect（网络或交易所连接中断）
- 严重度：**warning**（规则 info，模型 warning）
- 影响时段（UTC）：2026-12-11T00:00:00Z → 2026-12-11T00:30:00Z

ETH-USDT 在 2026-12-11 00:00–00:30 UTC 采集延迟 P99 高达 ~29 秒，根因是 WebSocket 连接 pong_timeout 导致的间歇性断线。断线从 2026-12-10T23:00:12Z 开始持续发生，00:00–00:30 期间连接处于断线/重连循环中，部分成交在重连后才被接收，导致 recv_ts - exch_ts 达到 22–30 秒。受影响时段为 00:00–00:30 UTC。此外主机在 00:38 进入 Clamshell Sleep 导致此后 ws 成交完全停止直至 15:21 唤醒。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| P99 延迟 | 29103 ms | E12 |
| 受影响时段 | 00:00–00:30 UTC | E12, E14 |
| pong_timeout 断线起始 | 2026-12-10T23:00:12Z | E6 |
| 主机睡眠起始 | 2026-12-11T00:38:04Z | E7 |

## 发现

- ETH-USDT 在 00:00–00:30 UTC 延迟 P99 高达 ~29 秒，其中 00:00–00:05 P99=22,610ms，00:10–00:15 P99=30,000ms。 〔E12, E14〕
- WebSocket 连接从 2026-12-10T23:00:12Z 开始持续出现 pong_timeout 断线，最后一次在 2026-12-11T00:22:43Z，期间有多次 disconnect/reconnect/recovered 循环。 〔E6, E16〕
- clock_offsets 正常（-1.8ms 到 +12.7ms），RTT 正常（172–195ms），排除时钟偏差或网络拥塞因素。 〔E15〕
- 主机在 00:38:04Z 进入 Clamshell Sleep，导致此后 ws 成交完全停止，直至 15:21:56Z 唤醒。 〔E7〕
- BTC-USDT 同样在 01:00–02:00 和 03:00–15:00 没有 ws 成交，与 ETH-USDT 同时段无数据一致，表明是主机级问题。 〔E4〕

## 建议操作（只是建议，需人工确认后执行）

- 检查 OKX WebSocket 连接的稳定性，排查 pong_timeout 的根本原因（可能是网络波动、OKX 服务端问题或采集进程配置不当）。（风险：低）
- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免主机睡眠导致采集进程暂停。（风险：低）
- 考虑增加 WebSocket 断线自动重连的退避策略和告警，以便更早发现连接异常。（风险：低）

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
| E8 | run_sql（model） | `{"sql": "SELECT trade_date, inst_id, hour, p50_ms, p90_ms, p99_ms, p999_ms, max_ms, offset_ms FROM latency_daily FINAL WHERE trade_date = '2026-12-11' AND inst_id = 'ETH-USDT' ORDER BY hour", "max_rows": 24}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":24,"tables":["latency_daily"],"elapsed_ms":4.0} |
| E9 | run_sql（model） | `{"sql": "SELECT hour, count() AS samples, quantileExactWeighted(0.99)(recv_ts - exch_ts) AS p99_ms FROM (SELECT toHour(exch_ts) AS hour, recv_ts, exch_ts FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00') GROUP BY hour O` | tool_error | [sql_error] NUMBER_OF_ARGUMENTS_DOESNT_MATCH：Aggregate function quantileExactWeighted requires two arguments. (NUMBER_OF_ARGUMENTS_DOESNT_MATCH)) |
| E10 | run_sql（model） | `{"sql": "SELECT toHour(exch_ts) AS hour, count() AS samples, quantileTiming(0.99)(recv_ts - exch_ts) AS p99_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY hour ORDER BY hour", "max_rows": 24}` | tool_error | [sql_error] ILLEGAL_TYPE_OF_ARGUMENT：Illegal type Decimal(18, 6) of argument for aggregate function quantileTiming. (ILLEGAL_TYPE_OF_ARGUMENT)) |
| E11 | run_sql（model） | `{"sql": "SELECT toHour(exch_ts) AS hour, count() AS samples, quantileTiming(0.99)(toFloat64(recv_ts - exch_ts)) AS p99_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY hour ORDER BY hour", "max_rows": 24}` | ok | {"columns":["hour","samples","p99_ms"],"rows":[[0,3605,29.0],[2,3757,30000.0],[15,16145,1.0],[17,739,0.0],[18,7340,1.0],[19,7750,1.0],[20,7977,0.0],[21,6352,0.0],[22,7832,1.0],[23,11934,0.0]],"row_cou |
| E12 | run_sql（model） | `{"sql": "SELECT toHour(exch_ts) AS hour, count() AS samples, quantileTiming(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY hour ORDER BY hour", "max_` | ok | {"columns":["hour","samples","p99_ms"],"rows":[[0,3605,29103.0],[2,3757,30000.0],[15,16145,1742.0],[17,739,415.0],[18,7340,1616.0],[19,7750,1307.0],[20,7977,785.0],[21,6352,576.0],[22,7832,1235.0],[23 |
| E13 | run_sql（model） | `{"sql": "SELECT inst_id, toStartOfMinute(exch_ts) AS minute, count() AS trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 00:40:00' GROUP BY inst_id, minute ORDER BY inst_id, minute LIMIT 50", "max_rows": 50}` | ok | {"columns":["inst_id","minute","trades"],"rows":[["BTC-USDT","2026-12-11T00:00:00Z",649],["BTC-USDT","2026-12-11T00:01:00Z",278],["BTC-USDT","2026-12-11T00:02:00Z",260],["BTC-USDT","2026-12-11T00:03:0 |
| E14 | run_sql（model） | `{"sql": "SELECT toStartOfFiveMinutes(exch_ts) AS five_min, count() AS samples, quantileTiming(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 00:40:00' GROUP BY five_min` | ok | {"columns":["five_min","samples","p99_ms"],"rows":[["2026-12-11T00:00:00Z",582,22610.0],["2026-12-11T00:05:00Z",567,317.0],["2026-12-11T00:10:00Z",381,30000.0],["2026-12-11T00:15:00Z",234,190.0],["202 |
| E15 | run_sql（model） | `{"sql": "SELECT ts, offset_ms, rtt_ms FROM clock_offsets WHERE ts >= '2026-12-11 00:00:00' AND ts < '2026-12-11 00:40:00' ORDER BY ts LIMIT 20", "max_rows": 20}` | ok | {"columns":["ts","offset_ms","rtt_ms"],"rows":[["2026-12-11T00:00:15.800000Z",-1.843017578125,174.205836],["2026-12-11T00:05:32.330000Z",4.8671875,174.871716],["2026-12-11T00:10:34.313000Z",4.97070312 |
| E16 | run_sql（model） | `{"sql": "SELECT ts, kind, detail FROM collector_events WHERE ts >= '2026-12-11 00:00:00' AND ts < '2026-12-11 00:30:00' ORDER BY ts", "max_rows": 30}` | ok | {"columns":["ts","kind","detail"],"rows":[["2026-12-11T00:18:34.997000Z","disconnect","pong_timeout"],["2026-12-11T00:18:36.096000Z","connect","wss://ws.okx.com/ws/v5/business"],["2026-12-11T00:18:36. |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
