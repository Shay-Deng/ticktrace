# 值班报告 case104-run2

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T22:51:05Z
- 模型：qwen3.7-flash；模型调用 8 次；token 输入 117,610、输出 11,670；费用 0.0329 元；耗时 116.9 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：network_disconnect（网络或交易所连接中断）
- 严重度：**warning**（规则 info，模型 warning）
- 影响时段（UTC）：2026-12-11T00:00:00Z → 2026-12-11T00:30:00Z

2026-12-11 00:00~00:30 UTC ETH-USDT 采集延迟 P99 偏高，原因是 00:18~00:22 UTC 期间发生多次 pong_timeout 断连重连（E6、E12），WebSocket 连接不稳定导致部分成交消息积压，recv_ts 远大于 exch_ts（最高达 79 秒，E8）。受影响时段为 2026-12-11T00:00:00Z ~ 2026-12-11T00:30:00Z。00:38 起主机进入 Clamshell Sleep（E7），此后无实时数据，但该时段在 00:30 之后，不是本次延迟问题的直接原因。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 受影响时段 | 2026-12-11T00:00:00Z ~ 2026-12-11T00:30:00Z UTC |  |
| 最高延迟 | 79099 ms |  |
| pong_timeout 断连次数 | 3 次 | E12 |
| 断连重连窗口 | 2026-12-11T00:18:34Z ~ 2026-12-11T00:22:45Z UTC |  |

## 发现

- 00:00~00:30 UTC 期间 ETH-USDT 有 ws 成交，但部分成交延迟极高（最高 79 秒），P99 在 00:03/00:11/00:12 分钟分别达 27.5s/78.5s/74.3s 〔E8, E14〕
- 00:18~00:22 UTC 期间 collector_events 记录多次 pong_timeout 断连及重连恢复 〔E12〕
- 00:38 UTC 主机进入 Clamshell Sleep，采集进程暂停，但此事件发生在 00:30 之后 〔E7〕

## 建议操作（只是建议，需人工确认后执行）

- 排查网络稳定性，检查 00:18~00:22 期间的网络波动或 OKX WebSocket 服务异常（风险：低）
- 确认主机未接电源时合盖睡眠导致后续长时间无实时数据（00:38~15:21），建议保持接电并关闭合盖睡眠（风险：中）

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
| E8 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 00:30:00' ORDER BY latency_ms DESC LIMIT 20"}` | ok | {"columns":["inst_id","latency_ms"],"rows":[["ETH-USDT",79099],["ETH-USDT",78098],["ETH-USDT",74351],["ETH-USDT",74344],["ETH-USDT",69042],["ETH-USDT",67859],["ETH-USDT",67857],["ETH-USDT",67179],["ET |
| E9 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT count() AS cnt, toStartOfMinute(exch_ts) AS minute FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY minute ORDER BY minute"}` | ok | {"columns":["cnt","minute"],"rows":[[230,"2026-12-11T00:00:00Z"],[50,"2026-12-11T00:01:00Z"],[57,"2026-12-11T00:02:00Z"],[97,"2026-12-11T00:03:00Z"],[148,"2026-12-11T00:04:00Z"],[161,"2026-12-11T00:05 |
| E10 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT ts, offset_ms, rtt_ms FROM clock_offsets WHERE ts >= '2026-12-11 00:00:00' AND ts < '2026-12-11 01:00:00' ORDER BY ts DESC LIMIT 20"}` | ok | {"columns":["ts","offset_ms","rtt_ms"],"rows":[["2026-12-11T00:37:02.173000Z",7.17724609375,195.429813],["2026-12-11T00:31:53.717000Z",7.27392578125,175.117501],["2026-12-11T00:26:51.741000Z",12.68139 |
| E11 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT trade_date, inst_id, hour, p99_ms, offset_ms FROM latency_daily WHERE trade_date = '2026-12-11' AND inst_id IN ('ETH-USDT', 'BTC-USDT') ORDER BY inst_id, hour"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":20,"tables":["latency_daily"],"elapsed_ms":6.8} |
| E12 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT ts, kind, detail FROM collector_events WHERE ts >= '2026-12-11 00:00:00' AND ts < '2026-12-11 00:30:00' ORDER BY ts"}` | ok | {"columns":["ts","kind","detail"],"rows":[["2026-12-11T00:18:34.997000Z","disconnect","pong_timeout"],["2026-12-11T00:18:36.096000Z","connect","wss://ws.okx.com/ws/v5/business"],["2026-12-11T00:18:36. |
| E13 | run_sql（model） | `{"max_rows": 30, "sql": "SELECT toStartOfMinute(exch_ts) AS minute, count() AS cnt, quantile(0.99)(latency_ms) AS p99, max(latency_ms) AS max_lat FROM (SELECT inst_id, dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '202` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression or function identifier `exch_ts` in scope SELECT toStartOfMinute(exch_ts) AS minute, count() AS cnt, quantile(0.99)(latency_ms) AS p99, max(latency_ms |
| E14 | run_sql（model） | `{"max_rows": 30, "sql": "SELECT toStartOfMinute(exch_ts) AS minute, count() AS cnt, quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99, max(dateDiff('millisecond', exch_ts, recv_ts)) AS max_lat FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-11 00:00:00` | ok | {"columns":["minute","cnt","p99","max_lat"],"rows":[["2026-12-11T00:00:00Z",230,182.39000000000007,216],["2026-12-11T00:01:00Z",50,132.52999999999997,134],["2026-12-11T00:02:00Z",57,254.0,254],["2026- |
| E15 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT toStartOfMinute(exch_ts) AS minute, count() AS cnt FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-11 00:30:00' AND exch_ts < '2026-12-11 01:00:00' GROUP BY minute ORDER BY minute LIMIT 5"}` | ok | {"columns":["minute","cnt"],"rows":[["2026-12-11T00:30:00Z",163],["2026-12-11T00:31:00Z",165],["2026-12-11T00:32:00Z",57],["2026-12-11T00:33:00Z",59],["2026-12-11T00:34:00Z",149]],"row_count":5,"trunc |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
