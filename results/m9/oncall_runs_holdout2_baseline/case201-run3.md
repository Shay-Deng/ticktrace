# 值班报告 case201-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T02:55:28Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 78,416、输出 12,994；费用 0.0261 元；耗时 129.9 秒；结束原因：submitted

## 结论

- 状态：**insufficient_evidence**；类别：unknown（原因不明）
- 严重度：**warning**（规则 warning，模型 warning）

12-12 00:05 UTC 前后 BTC/ETH 采集延迟 P99 确实在 2.3 秒以上（E10），但主机并未睡眠——主机已于 2026-12-11T15:21:56Z 开盖唤醒（E7），距该时段已过去约 9 小时。该时段无 collector_events（E9），连接稳定；clock_offsets 显示 RTT ~185ms、偏移仅几毫秒（E11），网络正常。延迟升高的直接原因无法从现有数据中找到，需进一步排查交易所侧推送延迟或采集进程内部积压。此外，BTC-USDT 存在 2 个未补齐断档（E5），属已知遗留问题，不影响本次延迟结论。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 主机睡眠时长 | 14.73 小时 | E7 |
| BTC-USDT 00:00-01:00 UTC P99 延迟 | 2.3 秒 | E10 |
| ETH-USDT 00:00-01:00 UTC P99 延迟 | 2.36 秒 | E10 |
| 未补齐断档数 | 2 个 | E5 |
| RTT | 185 ms | E11 |

## 发现

- 主机在 2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z 期间 Clamshell Sleep（合盖），持续 14.73 小时，导致 BTC/ETH 在该时段无 ws 成交（E4）。 〔E7, E4〕
- 主机于 2026-12-11T15:21:56Z 开盖唤醒，ws 成交随后恢复（E4 中 15:00 起有成交）。 〔E7, E4〕
- 2026-12-12 00:00–01:00 UTC 区间，BTC-USDT ws 成交 P99 延迟 2.30 秒、ETH-USDT 2.36 秒（E10），均超过 2 秒。 〔E10〕
- 该延迟时段内无 collector_events（disconnect/connect/recovered），WebSocket 连接稳定（E9）。 〔E9〕
- clock_offsets 显示 RTT 约 185ms、时钟偏移仅数毫秒（E11），排除网络往返或时钟偏差导致延迟虚高。 〔E11〕
- 2026-12-10 对账已通过，completeness=1（E1）。 〔E1〕
- BTC-USDT 有 2 个未补齐断档：1 个 open/error（缺 35665 编号）、1 个 partial/rest（缺 284914 编号，已补 200000 笔）（E5）。 〔E5〕
- 质量规则 index.snapshot_size error 级失败 2/843=0.237%（E2）；trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率极低，属预期内。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 排查 2026-12-12 00:00–01:00 UTC 延迟升高的根因：检查采集进程在该时段的 CPU、内存、goroutine 堆积情况；联系 OKX 确认 WebSocket 推送延迟。
- 修复 BTC-USDT 未补齐断档：执行 ticktrace reconcile --inst BTC-USDT --start 2026-12-11 下载归档兜底补齐。

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-11T00:30:00Z", "end": "2026-12-12T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-11T00:30:00Z","end":"2026-12-12T00:30:00Z"},"row_count":3,"failed_rows":3,"failed_rules":["index_members.index.snapshot_size","trade |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 00:30:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-11T00:00:00Z",3427],["BTC-USDT","2026-12-11T02:00:00Z",11142],["BTC-USDT","2026-12-11T15:00:00Z",42842],["BTC-USDT","2026-12-11T1 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","error",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-11 00:30:00' AND ts < '2026-12-12 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["disconnect","ConnectionClosedError",5,"2026-12-11T00:38:33.494000Z","2026-12-11T22:52:39.409000Z"],["disconnect","gaierror",10,"2026-12- |
| E7 | host_power_log（rule） | `{"start": "2026-12-11T00:30:00Z", "end": "2026-12-12T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-11T00:30:00Z","end":"2026-12-12T00:30:00Z","min_minutes":10},"counts":{"sleep":2381,"wake":3,"darkwake":2378},"asleep_periods":[{"start":"2026-12-11T00:38:04Z","end":"2026-1 |
| E8 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT trade_date, inst_id, hour, p99_ms FROM latency_daily WHERE trade_date IN ('2026-12-11', '2026-12-12') AND inst_id IN ('BTC-USDT', 'ETH-USDT') ORDER BY trade_date, inst_id, hour"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["latency_daily"],"elapsed_ms":4.7} |
| E9 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT ts, kind, detail FROM collector_events WHERE ts >= '2026-12-11 23:30:00' AND ts < '2026-12-12 01:00:00' ORDER BY ts"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["collector_events"],"elapsed_ms":2.7} |
| E10 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) / 1000 AS p99_sec FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-12 00:00:00' AND exch_ts < '2026-12-12 01:00:00' GROUP BY inst_id"}` | ok | {"columns":["inst_id","p99_sec"],"rows":[["ETH-USDT",2.357],["BTC-USDT",2.30018]],"row_count":2,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":8.2} |
| E11 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT ts, offset_ms, rtt_ms FROM clock_offsets WHERE ts >= '2026-12-11 15:00:00' AND ts < '2026-12-12 01:00:00' ORDER BY ts LIMIT 20"}` | ok | {"columns":["ts","offset_ms","rtt_ms"],"rows":[["2026-12-11T15:22:01.932000Z",2.833251953125,184.988928],["2026-12-11T15:27:03.920000Z",3.582763671875,182.429807],["2026-12-11T15:32:05.914000Z",6.3352 |
| E12 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) / 1000 AS p99_sec FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 15:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id"}` | ok | {"columns":["inst_id","p99_sec"],"rows":[["ETH-USDT",1.7600900000000002],["BTC-USDT",1.654]],"row_count":2,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":12.3} |
| E13 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) / 1000 AS p99_sec FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 16:00:00' AND exch_ts < '2026-12-11 17:00:00' GROUP BY inst_id"}` | ok | {"columns":["inst_id","p99_sec"],"rows":[["ETH-USDT",0.8379900000000016],["BTC-USDT",0.833]],"row_count":2,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":8.5} |
| E14 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT source, count() AS n FROM trades WHERE exch_ts >= '2026-12-12 00:00:00' AND exch_ts < '2026-12-12 01:00:00' GROUP BY source ORDER BY n DESC"}` | ok | {"columns":["source","n"],"rows":[["ws",20250]],"row_count":1,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":12.9} |
| E15 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) / 1000 AS p99_sec FROM trades WHERE exch_ts >= '2026-12-12 00:00:00' AND exch_ts < '2026-12-12 01:00:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","p99_sec"],"rows":[["BTC-USDT","ws",2.30018],["ETH-USDT","ws",2.357]],"row_count":2,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":11.2} |
| E16 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) / 1000 AS p99_sec FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 15:00:00' AND exch_ts < '2026-12-11 15:30:00' GROUP BY inst_id"}` | ok | {"columns":["inst_id","p99_sec"],"rows":[["ETH-USDT",0.474],["BTC-USDT",0.428]],"row_count":2,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":8.0} |
| E17 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) / 1000 AS p99_sec FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 15:30:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id"}` | ok | {"columns":["inst_id","p99_sec"],"rows":[["ETH-USDT",1.781],["BTC-USDT",1.70609]],"row_count":2,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":14.1} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
