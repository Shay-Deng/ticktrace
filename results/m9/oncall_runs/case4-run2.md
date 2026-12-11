# 值班报告 case4-run2

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T21:26:27Z
- 模型：qwen3.7-flash；模型调用 12 次；token 输入 172,455、输出 5,614；费用 0.0390 元；耗时 68.2 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：latency（延迟超标）
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-10T23:00:00Z → 2026-12-11T00:30:00Z

ETH-USDT 采集延迟 P99 超过 1,000 ms 告警触发。根因是 2026-12-10 23:00 UTC 起 WebSocket 连接出现连续 pong_timeout 断线（[E6][E15]），加上主机频繁 Clamshell Sleep（[E7]）导致采集中断，成交接收延迟显著增加。00:00~00:10 UTC 时段 P99 延迟约 13,450 ms（[E14]），00:11~00:13 时段因主机睡眠延迟达 65~79 秒（[E13]）。告警值 1,214 ms 为 Prometheus 实时直方图计算结果（[E3]）。对账尚未运行（每日作业 02:00 UTC 才处理前一天），断档无未补齐记录（[E5]），质量规则 warn 级失败属正常现象（[E2]）。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 告警当前值 | 1214 ms | E3 |
| 00:00~00:10 UTC P99延迟 | 13450 ms | E14 |
| pong_timeout断线次数 | 6 次 | E6 |
| 主机ClamshellSleep次数 | 4 次 | E7 |
| 最长睡眠时长 | 115 秒 | E7 |

## 发现

- WebSocket 连接从 23:00 UTC 起出现连续 pong_timeout 断线，导致采集延迟升高 〔E6, E15〕
- 主机在 00:03~00:22 UTC 期间多次 Clamshell Sleep，采集进程暂停，成交积压到唤醒后才接收 〔E7, E13〕
- 00:00~00:10 UTC 时段 ETH-USDT ws 成交 P99 延迟约 13.5 秒，远超告警阈值 1 秒 〔E14〕
- 00:11~00:13 UTC 时段成交因主机睡眠延迟 65~79 秒才被接收 〔E13〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 失败率为 warn 级，属预期之内的提示，非事故 〔E2〕
- 无未补齐的断档记录 〔E5〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程被挂起（风险：低）
- 检查网络稳定性，pong_timeout 可能由网络波动引起（风险：低）
- 如延迟持续偏高，可考虑调整 Prometheus 告警阈值或增加 for_s 持续时间以减少误报（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"ETH-USDT"},"value":1214.0,"threshold":{"op":">","value":1000},"for_s":900,"active_at |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":4.0} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"sql": "SELECT inst_id, trade_date, hour, p99_ms, offset_ms FROM latency_daily WHERE inst_id = 'ETH-USDT' AND trade_date >= '2026-12-10' ORDER BY trade_date, hour LIMIT 50", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["latency_daily"],"elapsed_ms":2.7} |
| E9 | run_sql（model） | `{"sql": "SELECT ts, offset_ms, rtt_ms FROM clock_offsets WHERE ts >= '2026-12-10T22:00:00' AND ts < '2026-12-11T00:30:00' ORDER BY ts DESC LIMIT 20", "max_rows": 20}` | ok | {"columns":["ts","offset_ms","rtt_ms"],"rows":[["2026-12-11T00:26:51.741000Z",12.681396484375,181.117553],["2026-12-11T00:19:01.557000Z",12.755615234375,192.607061],["2026-12-11T00:10:34.313000Z",4.97 |
| E10 | run_sql（model） | `{"sql": "SELECT quantile(0.99)(recv_ts - exch_ts) / 1000 AS p99_s, count() AS n FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND recv_ts >= '2026-12-11T00:00:00' AND recv_ts < '2026-12-11T00:30:00'", "max_rows": 10}` | ok | {"columns":["p99_s","n"],"rows":[["0.047667",2415]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":17.3} 注意：这条 SQL 把两个时间列直接相减，ClickHouse 给出的单位是秒（可带小数），不是毫秒；要毫秒请用 dateDi |
| E11 | run_sql（model） | `{"sql": "SELECT quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms, count() AS n FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND recv_ts >= '2026-12-11T00:00:00' AND recv_ts < '2026-12-11T00:30:00'", "max_rows": 10}` | ok | {"columns":["p99_ms","n"],"rows":[[47666.96000000021,2415]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":8.5} |
| E12 | run_sql（model） | `{"sql": "SELECT inst_id, dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND recv_ts >= '2026-12-11T00:00:00' AND recv_ts < '2026-12-11T00:30:00' ORDER BY latency_ms DESC LIMIT 10", "max_rows": 10}` | ok | {"columns":["inst_id","latency_ms"],"rows":[["ETH-USDT",79099],["ETH-USDT",78098],["ETH-USDT",74351],["ETH-USDT",74344],["ETH-USDT",69042],["ETH-USDT",67859],["ETH-USDT",67857],["ETH-USDT",67179],["ET |
| E13 | run_sql（model） | `{"sql": "SELECT inst_id, exch_ts, recv_ts, dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND recv_ts >= '2026-12-11T00:00:00' AND recv_ts < '2026-12-11T00:30:00' ORDER BY latency_ms DESC LIMIT 5", "max_rows": 5}` | ok | {"columns":["inst_id","exch_ts","recv_ts","latency_ms"],"rows":[["ETH-USDT","2026-12-11T00:11:55.988000Z","2026-12-11T00:13:15.087495Z",79099],["ETH-USDT","2026-12-11T00:11:56.992000Z","2026-12-11T00: |
| E14 | run_sql（model） | `{"sql": "SELECT quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND recv_ts >= '2026-12-11T00:00:00' AND recv_ts < '2026-12-11T00:10:00'", "max_rows": 10}` | ok | {"columns":["p99_ms"],"rows":[[13450.6]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":11.9} |
| E15 | run_sql（model） | `{"sql": "SELECT ts, kind, detail FROM collector_events WHERE ts >= '2026-12-10T22:00:00' AND ts < '2026-12-11T00:30:00' ORDER BY ts", "max_rows": 50}` | ok | {"columns":["ts","kind","detail"],"rows":[["2026-12-10T22:20:57.147000Z","disconnect","ConnectionClosedError"],["2026-12-10T22:20:58.463000Z","connect","wss://ws.okx.com/ws/v5/public"],["2026-12-10T22 |
| E16 | reconcile_status（model） | `{"start": "2026-12-10", "end": "2026-12-10", "inst_id": "ETH-USDT"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-10","inst_id":"ETH-USDT","passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E17 | run_sql（model） | `{"sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, count() AS n FROM trades WHERE inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-09T16:00:00' AND exch_ts < '2026-12-11T16:00:00' GROUP BY trade_date ORDER BY trade_date", "max_rows": 10}` | ok | {"columns":["trade_date","n"],"rows":[["2026-12-11",55115]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":9.4} |
| E18 | run_sql（model） | `{"sql": "SELECT min(exch_ts), max(exch_ts), count() AS n FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws'", "max_rows": 5}` | ok | {"columns":["min(exch_ts)","max(exch_ts)","n"],"rows":[["2026-12-10T17:50:09.689000Z","2026-12-11T00:29:55.547000Z",52339]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms |
| E19 | run_sql（model） | `{"sql": "SELECT inst_id, source, count() AS n, min(exch_ts), max(exch_ts) FROM trades WHERE inst_id = 'ETH-USDT' GROUP BY inst_id, source ORDER BY source", "max_rows": 10}` | ok | {"columns":["inst_id","source","n","min(exch_ts)","max(exch_ts)"],"rows":[["ETH-USDT","ws",52339,"2026-12-10T17:50:09.689000Z","2026-12-11T00:29:55.547000Z"],["ETH-USDT","rest",2776,"2026-12-10T17:52: |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
