# 值班报告 case4-run2

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T21:41:17Z
- 模型：qwen3.7-flash；模型调用 17 次；token 输入 228,525、输出 6,179；费用 0.0506 元；耗时 72.4 秒；结束原因：forced:max_tokens

## 结论

- 状态：**incident**；类别：latency（延迟超标）
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:00:00Z → 2026-12-11T00:30:00Z

ETH-USDT 采集延迟 P99 超过 1,000 ms 告警真实触发。根因为：(1) 2026-12-10 23:00:12Z 起 ETH-USDT WebSocket 出现 pong_timeout disconnect，连接不稳定；(2) 2026-12-11 00:03:01Z 起主机进入 Clamshell Sleep，采集进程暂停，唤醒后成交 recv_ts 严重滞后。00:00~00:30 UTC 时段 ETH-USDT P99 延迟达 47,667 ms，BTC-USDT 达 58,301 ms。质量规则 trades_volume_jump 和 trades_ts_disorder 失败率为万分之几（warn 级），属正常观察项，非事故。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 告警触发时间 | 2026-12-11T00:10:00Z |  |
| ETH-USDT P99 延迟 | 47667 ms |  |
| BTC-USDT P99 延迟 | 58301 ms |  |
| 主机睡眠开始 | 2026-12-11T00:03:01Z |  |
| pong_timeout 断开次数 | 6 |  |

## 发现

- 告警 LatencyP99High 对 ETH-USDT 真实触发，当前值 1214 ms，active_at 2026-12-11T00:10:00Z 〔E3〕
- 00:00~00:30 UTC 时段 ETH-USDT P99 延迟达 47,667 ms，BTC-USDT 达 58,301 ms 〔E13〕
- 23:00:12Z 起 ETH-USDT WebSocket 出现 pong_timeout disconnect，共 6 次，持续至 00:22:43Z 〔E6〕
- 2026-12-11 00:03:01Z 起主机进入 Clamshell Sleep，00:03:18Z 开盖唤醒，后续多次短暂睡眠/唤醒循环 〔E7〕
- 23:00~00:00 UTC 时段 P99 延迟正常（ETH 987 ms, BTC 781 ms），延迟在 00:00 后急剧上升，与主机睡眠时间点吻合 〔E12, E13〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率分别为 0.033% 和 0.0001%，属正常波动 〔E2〕
- 无未补齐的 gaps，reconcile_status 查询返回 0 行（每日作业尚未运行） 〔E5, E1〕

## 观察项

- trades_volume_jump 和 trades_ts_disorder 为 warn 级提示规则，每天万分之几的失败是预期内的，不构成事故
- reconcile_status 在 2026-12-09~11 期间返回 0 行，因每日作业通常在 02:00 UTC 后运行，当前 00:30 UTC 尚未执行
- collector_events 显示 fault_injected 和 fault_kill_ws 事件，为测试注入，不影响生产结论

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程被挂起导致延迟飙升（风险：低）
- 检查 ETH-USDT WebSocket pong_timeout 频繁断开的根因（网络稳定性或 OKX 侧推送策略），必要时调整 collector 的 keepalive 配置（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"ETH-USDT"},"value":1214.0,"threshold":{"op":">","value":1000},"for_s":900,"active_at |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.9} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades, quantileExactWeighted(0.99)(recv_ts - exch_ts) AS p99_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows":` | tool_error | [sql_error] NUMBER_OF_ARGUMENTS_DOESNT_MATCH：Aggregate function quantileExactWeighted requires two arguments. (NUMBER_OF_ARGUMENTS_DOESNT_MATCH)) |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades, quantile(0.99)(recv_ts - exch_ts) AS p99_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 50}` | ok | {"columns":["inst_id","hour","ws_trades","p99_ms"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569,"0.417101"],["BTC-USDT","2026-12-10T18:00:00Z",13573,"1.039764"],["BTC-USDT","2026-12-10T19:00:00Z",1 |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades, quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", ` | ok | {"columns":["inst_id","hour","ws_trades","p99_ms"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569,417.0],["BTC-USDT","2026-12-10T18:00:00Z",13573,1039.2700000000004],["BTC-USDT","2026-12-10T19:00:00Z |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS total_trades, quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id", "max_rows": 10}` | ok | {"columns":["inst_id","total_trades","p99_ms"],"rows":[["ETH-USDT",52339,1193.7200000000012],["BTC-USDT",110574,1694.0]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms": |
| E12 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS total_trades, quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 23:00:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id", "max_rows": 10}` | ok | {"columns":["inst_id","total_trades","p99_ms"],"rows":[["ETH-USDT",14349,1018.630000000001],["BTC-USDT",32933,36132.78000000001]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"ela |
| E13 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS total_trades, quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id", "max_rows": 10}` | ok | {"columns":["inst_id","total_trades","p99_ms"],"rows":[["ETH-USDT",2415,47666.96000000021],["BTC-USDT",9255,58301.24000000008]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elaps |
| E14 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS total_trades, quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 23:00:00' AND exch_ts < '2026-12-11 00:00:00' GROUP BY inst_id", "max_rows": 10}` | ok | {"columns":["inst_id","total_trades","p99_ms"],"rows":[["ETH-USDT",11934,987.0900000000001],["BTC-USDT",23678,781.2700000000004]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"ela |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
