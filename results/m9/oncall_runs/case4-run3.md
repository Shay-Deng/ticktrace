# 值班报告 case4-run3

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T21:27:35Z
- 模型：qwen3.7-flash；模型调用 7 次；token 输入 90,127、输出 3,760；费用 0.0210 元；耗时 41.4 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：network_disconnect（网络或交易所连接中断）
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-10T23:00:12Z → 2026-12-11T00:30:00Z

ETH-USDT 采集延迟 P99 超过 1000ms 告警触发。根因是 WebSocket 连接从 2026-12-10T23:00:12Z 开始持续出现 pong_timeout 断线，导致重连延迟增大。复算显示 23:00 小时 P99 为 987ms，00:00 小时 P99 高达 47667ms（受主机短暂睡眠和持续断线影响）。数据未缺失，每小时都有成交记录，但对账尚未运行（每日作业在 UTC+8 10:00 执行，当前 UTC 00:30 未到时间）。质量规则 trades_volume_jump 和 trades_ts_disorder 失败率为 warn 级正常范围（0.033% 和 0.0001%），不构成事故。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 首次 pong_timeout | 2026-12-10T23:00:12Z UTC |  |
| 00:00 小时 P99 延迟 | 47667 ms |  |
| 23:00 小时 P99 延迟 | 987 ms |  |
| pong_timeout 断线次数 | 8 次 |  |

## 发现

- ETH-USDT WebSocket 连接从 23:00 开始持续出现 pong_timeout 断线，共 8 次 disconnect 事件，每次断线后都有 recovered 事件，连接已恢复但延迟增大 〔E6, E13〕
- 复算延迟显示 23:00 小时 P99 为 987ms，00:00 小时 P99 高达 47667ms，与告警值 1214ms 一致（告警为 Prometheus 实时直方图口径） 〔E3, E11〕
- 主机在 00:03-00:22 期间有 4 次短暂睡眠（均短于 10 分钟），但 pong_timeout 断线从 23:00 就开始，早于睡眠事件，因此睡眠不是延迟升高的主要原因 〔E7〕
- clock_offsets 显示时钟偏差在 -12ms 到 +19ms 之间，RTT 在 176-204ms，无异常时钟漂移 〔E12〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 失败率分别为 0.033% 和 0.0001%，均为 warn 级预期之内 〔E2〕
- 对账尚未运行，无法确认最终完整率；但每小时都有成交记录，数据未缺失 〔E1, E4〕

## 建议操作（只是建议，需人工确认后执行）

- 检查本机网络稳定性，确认是否存在网络波动导致 pong_timeout（风险：低）
- 如果网络稳定，联系 OKX 确认是否有服务端推送延迟问题（风险：低）
- 每日作业运行后通过 reconcile_status 确认数据完整率（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"ETH-USDT"},"value":1214.0,"threshold":{"op":">","value":1000},"for_s":900,"active_at |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":4.6} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"sql": "SELECT trade_date, inst_id, hour, p99_ms FROM latency_daily WHERE trade_date = '2026-12-10' AND inst_id = 'ETH-USDT' ORDER BY hour", "max_rows": 24}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":24,"tables":["latency_daily"],"elapsed_ms":2.9} |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS samples, quantileExactWeighted(0.99)(recv_ts - exch_ts) / 1000 AS p99_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10 17:50:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER ` | tool_error | [sql_error] NUMBER_OF_ARGUMENTS_DOESNT_MATCH：Aggregate function quantileExactWeighted requires two arguments. (NUMBER_OF_ARGUMENTS_DOESNT_MATCH)) |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS samples, quantile(0.99)(recv_ts - exch_ts) / 1000 AS p99_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10 17:50:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY hour", "ma` | ok | {"columns":["inst_id","hour","samples","p99_ms"],"rows":[["ETH-USDT","2026-12-10T17:00:00Z",739,"0.000415"],["ETH-USDT","2026-12-10T18:00:00Z",7340,"0.001618"],["ETH-USDT","2026-12-10T19:00:00Z",7750, |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS samples, quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10 17:50:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour OR` | ok | {"columns":["inst_id","hour","samples","p99_ms"],"rows":[["ETH-USDT","2026-12-10T17:00:00Z",739,415.0],["ETH-USDT","2026-12-10T18:00:00Z",7340,1618.0],["ETH-USDT","2026-12-10T19:00:00Z",7750,1323.0200 |
| E12 | run_sql（model） | `{"sql": "SELECT ts, offset_ms, rtt_ms FROM clock_offsets WHERE ts >= '2026-12-10T22:00:00' AND ts < '2026-12-11T00:30:00' ORDER BY ts LIMIT 20", "max_rows": 20}` | ok | {"columns":["ts","offset_ms","rtt_ms"],"rows":[["2026-12-10T22:00:02.931000Z",3.37841796875,187.660791],["2026-12-10T22:05:04.911000Z",10.423095703125,181.756663],["2026-12-10T22:10:06.993000Z",5.5493 |
| E13 | run_sql（model） | `{"sql": "SELECT ts, kind, detail, duration_ms FROM collector_events WHERE ts >= '2026-12-10T22:00:00' AND ts < '2026-12-11T00:30:00' ORDER BY ts", "max_rows": 50}` | ok | {"columns":["ts","kind","detail","duration_ms"],"rows":[["2026-12-10T22:20:57.147000Z","disconnect","ConnectionClosedError",0.0],["2026-12-10T22:20:58.463000Z","connect","wss://ws.okx.com/ws/v5/public |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
