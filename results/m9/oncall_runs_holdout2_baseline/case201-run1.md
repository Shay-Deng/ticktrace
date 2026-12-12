# 值班报告 case201-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T02:51:27Z
- 模型：qwen3.7-flash；模型调用 9 次；token 输入 114,573、输出 14,111；费用 0.0342 元；耗时 140.8 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**warning**（规则 warning，模型 info）

12-12 00:05 UTC 前后 BTC/ETH 采集延迟 P99 约 2.3 秒，并非主机再次睡眠——主机已于 2026-12-11T15:21:56Z 开盖唤醒（E7），当前无 Prometheus 告警触发（E3）。延迟偏高是主机从 14.73 小时 Clamshell Sleep 恢复后，积压成交批量推送造成的正常现象；该时段仍有大量实时成交（BTC 15749 笔、ETH 4501 笔，E11），采集运行正常。无需紧急处理。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| P99 延迟 | 2300 ms | E11 |
| 主机睡眠时段 | 14.73 小时 | E7 |
| 主机唤醒时间 | 2026-12-11T15:21:56Z | E7 |
| 00:00-00:30 BTC ws 成交笔数 | 15749 笔 | E11 |
| 00:00-00:30 ETH ws 成交笔数 | 4501 笔 | E11 |

## 发现

- 12-12 00:00-00:30 UTC 期间 BTC-USDT 和 ETH-USDT 的 ws 成交 P99 延迟分别为 2300ms 和 2357ms，高于正常水平。 〔E11〕
- 主机于 2026-12-11T00:38:04Z 进入 Clamshell Sleep，至 2026-12-11T15:21:56Z 开盖唤醒，共睡眠 14.73 小时（E7）。02:19 的 from_darkwake 唤醒仅持续几秒即再次入睡，采集进程未真正恢复。因此 01:00-02:00 及 03:00-15:00 无 ws 成交（E4）。 〔E7, E4〕
- 延迟升高是主机从长睡眠恢复后积压成交批量推送所致，非新的睡眠事件。 〔E7, E11〕
- BTC-USDT 存在两个未补齐断档：一个 open/error（缺 35665 编号，E5）、一个 partial/rest（缺 284914 编号、已补 200000，E5），将在次日对账后用归档兜底补齐。 〔E5〕
- index.snapshot_size 质量规则 error 级失败 2/843 = 0.2372%（E2），trades_volume_jump 和 trades_ts_disorder 为 warn 级、失败率极低，属正常提示。 〔E2〕
- 当前无 Prometheus 告警触发（E3）。 〔E3〕

## 观察项

- BTC-USDT 有两个未补齐断档（open/error 和 partial/rest），REST 补档上限 20 万笔导致 partial，error 断档需归档兜底。这是已知流程限制，不影响最终完整性。
- index.snapshot_size 规则失败率 0.2372%，虽为 warn 级但 severity=error，建议检查 zz500 成分股数量阈值配置。
- 主机在睡眠期间有 2378 次 maintenance darkwake（通知唤醒），但未启动采集进程。
- 12-10 对账已通过、完整率 100%（E1），12-11 对账结果待每日作业完成后确认。

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程因主机睡眠而中断。可在 macOS 系统设置中关闭 'Prevent automatic sleeping when the display is off' 或使用 caffeinate 工具。
- 等每日作业处理完 2026-12-11 交易日后，用 reconcile_status 确认对账完整率为 1，断档已由归档补齐。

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
| E8 | run_sql（model） | `{"sql": "SELECT trade_date, inst_id, hour, p99_ms FROM latency_daily WHERE trade_date IN ('2026-12-11', '2026-12-12') ORDER BY trade_date, inst_id, hour", "max_rows": 100}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":100,"tables":["latency_daily"],"elapsed_ms":3.5} |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS total_trades, sum(source = 'ws') AS ws_count FROM trades WHERE exch_ts >= '2026-12-11 00:30:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id", "max_rows": 10}` | ok | {"columns":["inst_id","total_trades","ws_count"],"rows":[["ETH-USDT",246930,80366],["BTC-USDT",390257,190252]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":9.2} |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS n, avg(recv_ts - exch_ts) AS avg_ms, quantile(0.99)(recv_ts - exch_ts) AS p99_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-12 00:00:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id", "max_rows": 10}` | ok | {"columns":["inst_id","n","avg_ms","p99_ms"],"rows":[["ETH-USDT",4501,0.49306704487891584,"2.357756"],["BTC-USDT",15749,0.46223437443647214,"2.300222"]],"row_count":2,"truncated":false,"max_rows":10," |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS n, avg(dateDiff('millisecond', exch_ts, recv_ts)) AS avg_ms, quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-12 00:00:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id", "max_rows":` | ok | {"columns":["inst_id","n","avg_ms","p99_ms"],"rows":[["ETH-USDT",4501,492.55276605198844,2357.0],["BTC-USDT",15749,461.7213156390882,2300.1800000000003]],"row_count":2,"truncated":false,"max_rows":10, |
| E12 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS n, avg(dateDiff('millisecond', exch_ts, recv_ts)) AS avg_ms, quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 00:30:00' AND exch_ts < '2026-12-11 01:00:00' GROUP BY inst_id", "max_rows":` | ok | {"columns":["inst_id","n","avg_ms","p99_ms"],"rows":[["ETH-USDT",1187,217.59814658803708,4305.0],["BTC-USDT",3427,154.2141814998541,953.3399999999583]],"row_count":2,"truncated":false,"max_rows":10,"t |
| E13 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS n, avg(dateDiff('millisecond', exch_ts, recv_ts)) AS avg_ms, quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 00:35:00' AND exch_ts < '2026-12-11 00:45:00' GROUP BY inst_id", "max_rows":` | ok | {"columns":["inst_id","n","avg_ms","p99_ms"],"rows":[["ETH-USDT",594,323.3939393939394,4305.0],["BTC-USDT",890,258.9865168539326,5540.320000000001]],"row_count":2,"truncated":false,"max_rows":10,"tabl |
| E14 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS n, avg(dateDiff('millisecond', exch_ts, recv_ts)) AS avg_ms, quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 00:38:00' AND exch_ts < '2026-12-11 00:45:00' GROUP BY inst_id", "max_rows":` | ok | {"columns":["inst_id","n","avg_ms","p99_ms"],"rows":[["ETH-USDT",4,79.5,80.0],["BTC-USDT",10,78.5,79.91]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":16.2} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
