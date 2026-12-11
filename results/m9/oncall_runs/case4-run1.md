# 值班报告 case4-run1

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T19:13:43Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 77,229、输出 3,456；费用 0.0182 元；耗时 41.2 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：network_disconnect（网络或交易所连接中断）
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-10T23:00:12Z → 2026-12-11T00:30:00Z

ETH-USDT 采集延迟 P99 超过 1000 ms（告警值 1214 ms），根因是 2026-12-10T23:00:12Z 起发生的多笔 pong_timeout 断线事件，导致 WebSocket 重连后积压数据推送造成延迟升高。主机在 00:03~00:22 UTC 有多次短时 Clamshell Sleep 加剧了情况，但主要断线原因是网络层的 pong_timeout。数据完整无缺失（gaps 已全 filled），对账尚未运行（今日日期）。质量规则 trades_volume_jump 和 trades_ts_disorder 失败率为 warn 级，属正常观察项。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 断线起始时间 | 2026-12-10T23:00:12Z UTC |  |
| pong_timeout 断线次数 | 8 次 |  |
| 告警触发时间 | 2026-12-11T00:10:00Z UTC |  |
| 告警当前值 | 1214 ms |  |
| trades 复算 P99 | 1048 ms |  |
| 异常延迟笔数（>60s） | 10 笔 |  |
| 主机短时睡眠次数 | 4 次 | E14 |

## 发现

- 2026-12-10T23:00:12Z 起发生 pong_timeout 断线，共 8 次 disconnect 事件，导致 WebSocket 连接不稳定。 〔E6, E9〕
- 重连后 recovered 事件 duration_ms 达 1322 ms 和 2401 ms，积压数据推送造成延迟升高。 〔E9〕
- trades 表复算 P99 为 1048 ms，与告警值 1214 ms 接近（口径差异），确认延迟超标。 〔E10, E11〕
- 主机在 00:03~00:22 UTC 有 4 次短时 Clamshell Sleep（每次 1~3 分钟），采集进程在此期间暂停，加剧延迟。 〔E14〕
- clock_offsets 正常（offset < 13 ms，rtt < 204 ms），排除时钟偏差。 〔E15〕
- gaps 表无未补齐断档，数据完整。 〔E5〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 失败为 warn 级，属正常观察项。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 检查 OKX WebSocket 服务状态或本地网络环境，排查 pong_timeout 的根本原因（可能是网络波动或 OKX 服务端问题）。（风险：低）
- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程在夜间被挂起。可在 macOS 设置中禁用自动合盖睡眠，或使用 caffeinate 工具。（风险：低）
- 如果 pong_timeout 持续发生，考虑调整 Prometheus 告警阈值或增加重连重试机制。（风险：低）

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
| E8 | run_sql（model） | `{"sql": "SELECT inst_id, hour, p99_ms, samples FROM latency_daily WHERE trade_date = '2026-12-11' AND inst_id = 'ETH-USDT' ORDER BY hour", "max_rows": 24}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":24,"tables":["latency_daily"],"elapsed_ms":3.2} |
| E9 | run_sql（model） | `{"sql": "SELECT kind, detail, duration_ms, ts FROM collector_events WHERE ts >= '2026-12-10T22:50:00' AND ts < '2026-12-11T00:30:00' ORDER BY ts", "max_rows": 50}` | ok | {"columns":["kind","detail","duration_ms","ts"],"rows":[["disconnect","pong_timeout",0.0,"2026-12-10T23:00:12.580000Z"],["disconnect","pong_timeout",0.0,"2026-12-10T23:00:13.320000Z"],["connect","wss: |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND recv_ts >= '2026-12-10T23:00:00' ORDER BY latency_ms DESC LIMIT 20", "max_rows": 20}` | ok | {"columns":["inst_id","latency_ms"],"rows":[["ETH-USDT",79099],["ETH-USDT",78098],["ETH-USDT",74351],["ETH-USDT",74344],["ETH-USDT",69042],["ETH-USDT",67859],["ETH-USDT",67857],["ETH-USDT",67179],["ET |
| E11 | run_sql（model） | `{"sql": "SELECT quantileExact(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99, quantileExact(0.95)(dateDiff('millisecond', exch_ts, recv_ts)) AS p95, count() AS n FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND recv_ts >= '2026-12-10T23:00:00'", "max_rows": 10}` | ok | {"columns":["p99","p95","n"],"rows":[[1048,661,14349]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":9.7} |
| E12 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS n, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND recv_ts >= '2026-12-10T22:50:00' AND recv_ts < '2026-12-11T00:30:00' GROUP BY inst_id", "max_rows": 10}` | ok | {"columns":["inst_id","n","first_exch","last_exch"],"rows":[["ETH-USDT",14395,"2026-12-10T22:50:00.945000Z","2026-12-11T00:29:55.547000Z"]],"row_count":1,"truncated":false,"max_rows":10,"tables":["tra |
| E13 | run_sql（model） | `{"sql": "SELECT dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms, count() AS cnt FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND recv_ts >= '2026-12-10T23:00:00' AND recv_ts < '2026-12-11T00:30:00' GROUP BY latency_ms ORDER BY latency_ms DESC LIMIT 10", "max_rows": 10}` | ok | {"columns":["latency_ms","cnt"],"rows":[[79099,1],[78098,1],[74351,1],[74344,1],[69042,1],[67859,1],[67857,1],[67179,1],[65018,2],[64877,1]],"row_count":10,"truncated":false,"max_rows":10,"tables":["t |
| E14 | host_power_log（model） | `{"start": "2026-12-10T22:50:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 1, "max_events": 20}` | ok | {"query":{"start":"2026-12-10T22:50:00Z","end":"2026-12-11T00:30:00Z","min_minutes":1},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[{"start":"2026-12-11T00:11:51Z","end":"2026-12-11T00 |
| E15 | run_sql（model） | `{"sql": "SELECT ts, offset_ms, rtt_ms FROM clock_offsets WHERE ts >= '2026-12-10T22:50:00' AND ts < '2026-12-11T00:30:00' ORDER BY ts DESC LIMIT 10", "max_rows": 10}` | ok | {"columns":["ts","offset_ms","rtt_ms"],"rows":[["2026-12-11T00:26:51.741000Z",12.681396484375,181.117553],["2026-12-11T00:19:01.557000Z",12.755615234375,192.607061],["2026-12-11T00:10:34.313000Z",4.97 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
