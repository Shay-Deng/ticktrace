# 值班报告 case4-run2

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T18:53:28Z
- 模型：qwen3.7-flash；模型调用 10 次；token 输入 137,056、输出 5,106；费用 0.0315 元；耗时 61.9 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-10T18:00:00Z → 2026-12-11T00:30:00Z

ETH-USDT 采集延迟 P99 超过 1000ms 告警正在触发。主因是主机频繁进入 Clamshell Sleep（合盖睡眠）导致采集进程暂停，以及 23:00 UTC 开始的 WebSocket pong_timeout 断开造成连接不稳定。00:00 UTC 小时 P99 达 30000ms，多小时前小时 P99 也持续超过 1000ms 阈值。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| P99 延迟峰值 | 30000 ms | E12 |
| 告警触发时长 | 900 s | E3 |
| 主机睡眠次数 | 4 次 | E7 |
| pong_timeout 断开次数 | 6 次 | E6 |

## 发现

- ETH-USDT P99 延迟在多个小时超过 1000ms 阈值，00:00 UTC 小时达 30000ms。 〔E12〕
- 主机在 00:03、00:11、00:15、00:19 UTC 多次进入 Clamshell Sleep，采集进程暂停。 〔E7〕
- 23:00 UTC 开始出现 6 次 pong_timeout 断开，WebSocket 连接不稳定。 〔E6〕
- clock_offsets 显示 RTT 约 200ms，offset 在 -2~102ms 之间，网络基础延迟偏高。 〔E13〕
- gaps 表无未补齐断档，对账尚未运行（每日作业未到时间）。 〔E5, E1〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 失败率为 warn 级预期内水平，非事故。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程因主机睡眠而暂停（风险：低）
- 检查 WebSocket 连接的 keepalive 配置，减少 pong_timeout 断开的频率（风险：低）
- 次日每日作业运行后，用 reconcile_status 确认对账完整率为 1，确保睡眠期间缺失的数据已通过归档补齐（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"ETH-USDT"},"value":1214.0,"threshold":{"op":">","value":1000},"for_s":900,"active_at |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":5.3} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"sql": "SELECT inst_id, hour, p99_ms FROM latency_daily WHERE trade_date = '2026-12-10' AND inst_id = 'ETH-USDT' ORDER BY hour", "max_rows": 24}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":24,"tables":["latency_daily"],"elapsed_ms":6.1} |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS n, quantileExactWeighted(0.99)(recv_ts - exch_ts) / 1000 AS p99_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10T17:00:00' AND exch_ts < '2026-12-11T00:30:00' GROUP BY inst_id, hour ORDER BY hou` | tool_error | [sql_error] NUMBER_OF_ARGUMENTS_DOESNT_MATCH：Aggregate function quantileExactWeighted requires two arguments. (NUMBER_OF_ARGUMENTS_DOESNT_MATCH)) |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS n, quantileTiming(0.99)(recv_ts - exch_ts) / 1000 AS p99_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10T17:00:00' AND exch_ts < '2026-12-11T00:30:00' GROUP BY inst_id, hour ORDER BY hour", "ma` | tool_error | [sql_error] ILLEGAL_TYPE_OF_ARGUMENT：Illegal type Decimal(18, 6) of argument for aggregate function quantileTiming. (ILLEGAL_TYPE_OF_ARGUMENT)) |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS n, quantileTiming(0.99)(toFloat64(recv_ts - exch_ts)) / 1000 AS p99_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10T17:00:00' AND exch_ts < '2026-12-11T00:30:00' GROUP BY inst_id, hour ORDER BY` | ok | {"columns":["inst_id","hour","n","p99_ms"],"rows":[["ETH-USDT","2026-12-10T17:00:00Z",739,0.0],["ETH-USDT","2026-12-10T18:00:00Z",7340,0.001],["ETH-USDT","2026-12-10T19:00:00Z",7750,0.001],["ETH-USDT" |
| E12 | run_sql（model） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS n, quantileTiming(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10T17:00:00' AND exch_ts < '2026-12-11T00:30:00' GROUP BY inst_id, hour OR` | ok | {"columns":["inst_id","hour","n","p99_ms"],"rows":[["ETH-USDT","2026-12-10T17:00:00Z",739,415.0],["ETH-USDT","2026-12-10T18:00:00Z",7340,1616.0],["ETH-USDT","2026-12-10T19:00:00Z",7750,1307.0],["ETH-U |
| E13 | run_sql（model） | `{"sql": "SELECT ts, offset_ms, rtt_ms FROM clock_offsets WHERE ts >= '2026-12-10T17:00:00' AND ts < '2026-12-11T00:30:00' ORDER BY ts LIMIT 20", "max_rows": 20}` | ok | {"columns":["ts","offset_ms","rtt_ms"],"rows":[["2026-12-10T17:50:10.696000Z",102.220458984375,368.907],["2026-12-10T17:55:21.250000Z",6.658447265625,198.465],["2026-12-10T17:58:24.304000Z",10.2006835 |
| E14 | run_sql（model） | `{"sql": "SELECT inst_id, dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND toStartOfHour(exch_ts) = '2026-12-11T00:00:00Z' ORDER BY latency_ms DESC LIMIT 10", "max_rows": 10}` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-11T00:00:00Z' to type DateTime('UTC'): while executing function equals on arguments toStartOfHour(__table2.exch_ts) DateTime('UTC') UInt32(size |
| E15 | run_sql（model） | `{"sql": "SELECT inst_id, dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND toStartOfHour(exch_ts) = '2026-12-11 00:00:00' ORDER BY latency_ms DESC LIMIT 10", "max_rows": 10}` | ok | {"columns":["inst_id","latency_ms"],"rows":[["ETH-USDT",79099],["ETH-USDT",78098],["ETH-USDT",74351],["ETH-USDT",74344],["ETH-USDT",69042],["ETH-USDT",67859],["ETH-USDT",67857],["ETH-USDT",67179],["ET |
| E16 | run_sql（model） | `{"sql": "SELECT inst_id, toStartOfMinute(exch_ts) AS minute, count() AS n FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND toStartOfHour(exch_ts) = '2026-12-11 00:00:00' GROUP BY inst_id, minute ORDER BY minute", "max_rows": 60}` | ok | {"columns":["inst_id","minute","n"],"rows":[["ETH-USDT","2026-12-11T00:00:00Z",230],["ETH-USDT","2026-12-11T00:01:00Z",50],["ETH-USDT","2026-12-11T00:02:00Z",57],["ETH-USDT","2026-12-11T00:03:00Z",97] |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
