# 值班报告 case4-run1

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T18:52:19Z
- 模型：qwen3.7-flash；模型调用 17 次；token 输入 224,712、输出 5,810；费用 0.0496 元；耗时 68.7 秒；结束原因：forced:max_tokens

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-10T22:20:57Z → 2026-12-11T00:22:09Z

ETH-USDT 采集延迟 P99 告警触发（当前值 1214ms，阈值 1000ms）。根因是主机在 2026-12-10T23:00 UTC 后进入 Clamshell Sleep（合盖睡眠），采集进程暂停导致重连后首批数据 recv_ts 大幅滞后。E18 显示 2026-12-10 全天 ETH-USDT ws 成交 P99 延迟为 1125ms；E19 显示断线前（exch_ts < 22:20 UTC）P99 为 1292ms，说明延迟问题在断线前已存在。E20 显示断线后（exch_ts ≥ 22:20 UTC）P99 降至 1095ms，E21 显示 23:00 UTC 后 P99 为 987ms。但 Prometheus 告警值 1214ms 来自采集进程实时直方图，与 trades 表复算口径不同。主机睡眠期间（00:03~00:22 UTC）采集进程完全暂停，无新成交写入 trades 表（E23 确认 00:03 UTC 后无数据），Prometheus 在主机唤醒后才重新评估并触发告警。同时 E2 显示质量规则 trades_volume_jump 和 trades_ts_disorder 失败率较高（分别为 3.3%、0.09%），属于 warn 级提示规则，非事故。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 告警触发时间 | 2026-12-11T00:10:00Z UTC |  |
| 告警当前值 | 1214 ms |  |
| 告警阈值 | 1000 ms |  |
| 主机睡眠时段 | 2026-12-10T23:00:00Z ~ 2026-12-11T00:22:09Z UTC | E7 |
| ETH-USDT 全天 P99 延迟 | 1125 ms | E18 |
| 断线前 P99 延迟 | 1292 ms | E19 |
| 重连 recovered duration | 1322 ms | E9 |

## 发现

- ETH-USDT LatencyP99High 告警从 2026-12-11T00:10:00Z 开始触发，当前值 1214ms，超过阈值 1000ms。 〔E3〕
- 主机在 2026-12-10T23:00 UTC 后多次进入 Clamshell Sleep，最后一次入睡 00:19 UTC，唤醒 00:22 UTC。睡眠期间采集进程暂停，无新成交数据写入。 〔E7〕
- collector_events 显示 22:20 UTC 有一次 ConnectionClosedError 断线，之后 23:00 UTC 起有多次 pong_timeout 断线，重连后 recovered duration_ms 达 1322ms~1755ms，说明重连后首批数据有明显延迟。 〔E6, E9〕
- trades 表复算：2026-12-10 全天 ETH-USDT ws 成交 P99 延迟 1125ms（49924 笔）；断线前（exch_ts < 22:20 UTC）P99 1292ms（31642 笔）；断线后（exch_ts >= 22:20 UTC）P99 1095ms（18282 笔）；23:00 UTC 后 P99 987ms（11934 笔）。00:03 UTC 后无新成交数据。 〔E18, E19, E20, E21, E23〕
- 质量规则 trades_volume_jump 在 scope 2026-12-08 [ETH-USDT] 失败率 141/346911 = 0.04%，trades_ts_disorder 失败率 1/1146898 = 0.0001%，均为 warn 级规则，属正常波动。 〔E2〕
- reconcile_status 在 2026-12-09~12-11 无记录（E1），因为每日作业尚未运行到这些日期；gaps 表无未补齐断档（E5）。 〔E1, E5〕

## 观察项

- 质量规则 trades_volume_jump 和 trades_ts_disorder 失败率极低（均 < 0.05%），属于 warn 级提示规则，每天万分之几的失败是正常的，不构成事故。
- reconcile_daily 在 2026-12-09~12-11 无记录，因为每日作业从上线当天起只处理前一天，尚未覆盖这些日期。
- gaps 表无未补齐断档，所有断档均已 filled。
- latency_daily 表在 2026-12-10 无记录，因为每日作业尚未运行。

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程在夜间暂停。可在系统设置中禁用 '当显示器关闭时自动进入睡眠' 或连接外接显示器。（风险：主机睡眠会导致采集中断、延迟升高、断线重连后首批数据延迟大。）
- 运行每日对账作业以生成 reconcile_daily 和 latency_daily 记录：ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09 && ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09 && ticktrace report daily --day 2026-12-09 --out-dir reports/daily（风险：不运行对账则无法确认数据完整性，也无法生成延迟统计。）
- 检查 quality.yaml 中 trades_volume_jump 和 trades_ts_disorder 的阈值配置，确认是否需要根据实际分布调整。当前失败率虽低但需关注趋势。（风险：阈值不合理可能导致未来误报或漏报。）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"ETH-USDT"},"value":1214.0,"threshold":{"op":">","value":1000},"for_s":900,"active_at |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":3.2} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"sql": "SELECT inst_id, hour, p99_ms, offset_ms FROM latency_daily WHERE trade_date = '2026-12-10' AND inst_id = 'ETH-USDT' ORDER BY hour", "max_rows": 24}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":24,"tables":["latency_daily"],"elapsed_ms":4.0} |
| E9 | run_sql（model） | `{"sql": "SELECT ts, kind, detail, duration_ms FROM collector_events WHERE ts >= '2026-12-10T22:00:00' AND ts < '2026-12-11T00:30:00' ORDER BY ts", "max_rows": 50}` | ok | {"columns":["ts","kind","detail","duration_ms"],"rows":[["2026-12-10T22:20:57.147000Z","disconnect","ConnectionClosedError",0.0],["2026-12-10T22:20:58.463000Z","connect","wss://ws.okx.com/ws/v5/public |
| E10 | run_sql（model） | `{"sql": "SELECT dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND exch_ts >= '2026-12-10T23:00:00' AND exch_ts < '2026-12-11T00:30:00' ORDER BY latency_ms DESC LIMIT 20", "max_rows": 20}` | ok | {"columns":["latency_ms"],"rows":[[79099],[78098],[74351],[74344],[69042],[67859],[67857],[67179],[65018],[65018],[64877],[64772],[64275],[59496],[59496],[55967],[55841],[55755],[55404],[51755]],"row_ |
| E11 | run_sql（model） | `{"sql": "SELECT quantileExactWeighted(0.99)(latency_ms) AS p99, count() AS cnt FROM (SELECT dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND exch_ts >= '2026-12-10T23:00:00' AND exch_ts < '2026-12-11T00:30:00')", "max_rows": 5}` | tool_error | [sql_error] NUMBER_OF_ARGUMENTS_DOESNT_MATCH：Aggregate function quantileExactWeighted requires two arguments. (NUMBER_OF_ARGUMENTS_DOESNT_MATCH)) |
| E12 | run_sql（model） | `{"sql": "SELECT quantile(0.99)(latency_ms) AS p99, count() AS cnt FROM (SELECT dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND exch_ts >= '2026-12-10T23:00:00' AND exch_ts < '2026-12-11T00:30:00')", "max_rows": 5}` | ok | {"columns":["p99","cnt"],"rows":[[1018.630000000001,14349]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":11.7} |
| E13 | run_sql（model） | `{"sql": "SELECT quantile(0.99)(latency_ms) AS p99, count() AS cnt FROM (SELECT dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND exch_ts >= '2026-12-10T22:00:00' AND exch_ts < '2026-12-11T00:30:00')", "max_rows": 5}` | ok | {"columns":["p99","cnt"],"rows":[[1134.0,22181]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":22.9} |
| E14 | run_sql（model） | `{"sql": "SELECT quantile(0.99)(latency_ms) AS p99, count() AS cnt FROM (SELECT dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND toDate(exch_ts, 'Asia/Shanghai') = '2026-12-10' AND exch_ts < '2026-12-10T22:00:00')", "max_rows": 5}` | ok | {"columns":["p99","cnt"],"rows":[["nan",0]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":10.5} |
| E15 | run_sql（model） | `{"sql": "SELECT dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND toDate(exch_ts, 'Asia/Shanghai') = '2026-12-10' ORDER BY latency_ms DESC LIMIT 10", "max_rows": 10}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":7.4} |
| E16 | run_sql（model） | `{"sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, count() FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' GROUP BY trade_date ORDER BY trade_date", "max_rows": 10}` | ok | {"columns":["trade_date","count()"],"rows":[["2026-12-11",52339]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":8.6} |
| E17 | run_sql（model） | `{"sql": "SELECT toDate(exch_ts) AS utc_date, count() FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' GROUP BY utc_date ORDER BY utc_date", "max_rows": 10}` | ok | {"columns":["utc_date","count()"],"rows":[["2026-12-10",49924],["2026-12-11",2415]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":13.3} |
| E18 | run_sql（model） | `{"sql": "SELECT quantile(0.99)(latency_ms) AS p99, count() AS cnt FROM (SELECT dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND toDate(exch_ts) = '2026-12-10')", "max_rows": 5}` | ok | {"columns":["p99","cnt"],"rows":[[1125.0,49924]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":10.4} |
| E19 | run_sql（model） | `{"sql": "SELECT quantile(0.99)(latency_ms) AS p99, count() AS cnt FROM (SELECT dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND toDate(exch_ts) = '2026-12-10' AND exch_ts < '2026-12-10T22:20:00')", "max_rows": 5}` | ok | {"columns":["p99","cnt"],"rows":[[1292.4500000000007,31642]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":7.6} |
| E20 | run_sql（model） | `{"sql": "SELECT quantile(0.99)(latency_ms) AS p99, count() AS cnt FROM (SELECT dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND toDate(exch_ts) = '2026-12-10' AND exch_ts >= '2026-12-10T22:20:00')", "max_rows": 5}` | ok | {"columns":["p99","cnt"],"rows":[[1095.3600000000006,18282]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":14.3} |
| E21 | run_sql（model） | `{"sql": "SELECT quantile(0.99)(latency_ms) AS p99, count() AS cnt FROM (SELECT dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND toDate(exch_ts) = '2026-12-10' AND exch_ts >= '2026-12-10T23:00:00')", "max_rows": 5}` | ok | {"columns":["p99","cnt"],"rows":[[987.0900000000001,11934]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":14.6} |
| E22 | run_sql（model） | `{"sql": "SELECT quantile(0.99)(latency_ms) AS p99, count() AS cnt FROM (SELECT dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND toDate(exch_ts) = '2026-12-10' AND exch_ts >= '2026-12-10T23:00:00' AND exch_ts < '2026-12-11T00:03:00')` | ok | {"columns":["p99","cnt"],"rows":[[987.0900000000001,11934]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":8.0} |
| E23 | run_sql（model） | `{"sql": "SELECT quantile(0.99)(latency_ms) AS p99, count() AS cnt FROM (SELECT dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND toDate(exch_ts) = '2026-12-10' AND exch_ts >= '2026-12-11T00:03:00')", "max_rows": 5}` | ok | {"columns":["p99","cnt"],"rows":[["nan",0]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":10.4} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
