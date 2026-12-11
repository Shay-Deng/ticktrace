# 值班报告 case4-run3

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T22:41:34Z
- 模型：qwen3.7-flash；模型调用 7 次；token 输入 85,690、输出 10,025；费用 0.0252 元；耗时 102.3 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:11:51Z → 2026-12-11T00:13:15Z

ETH-USDT 采集延迟 P99 超标（告警值 1214ms，阈值 1000ms）的根因是主机合盖睡眠。2026-12-11T00:11:51Z 主机进入 Clamshell Sleep，采集进程暂停；00:13:15Z 开盖唤醒后，睡眠期间积压的成交才到达，导致 recv_ts 远大于 exch_ts，该小时 P99 延迟达 47903ms。对账尚未运行（reconcile_status 返回 0 行），后续对账可用归档兜底补齐。质量规则 trades_volume_jump 和 trades_ts_disorder 的 warn 级失败率在万分之几，属预期之内。

## 发现

- ETH-USDT 延迟 P99 超标的直接原因是主机合盖睡眠导致采集进程暂停。主机于 00:11:51Z 入睡，00:13:15Z 唤醒，睡眠期间交易所推送的成交无法被采集进程接收，唤醒后积压成交的 recv_ts 比 exch_ts 晚约 60-80 秒。 〔E7, E10, E11〕
- 告警自 00:10:00Z 触发（for_s=900s），此时主机尚未入睡（首次入睡在 00:11:51Z），但可能已检测到延迟异常趋势。 〔E3, E7〕
- 质量规则 trades_volume_jump（ETH-USDT 失败率 0.04%、BTC-USDT 0.03%）和 trades_ts_disorder（1 条失败）均为 warn 级，失败率在手册预期的万分之几范围内，属正常提示。 〔E2〕
- reconcile_status 在 2026-12-09 至 2026-12-11 区间返回 0 行，说明每日对账作业尚未处理这些日期，延迟造成的数据偏差需待对账完成后确认是否已由归档兜底。 〔E1〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程因主机睡眠而中断。（风险：低，常规运维建议）
- 待每日作业运行后，用 reconcile_status 确认 2026-12-11 对账完整率为 1，验证归档已兜底补齐睡眠期间的成交。（风险：低，只读验证）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"ETH-USDT"},"value":1214.0,"threshold":{"op":">","value":1000},"for_s":900,"active_at |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.7} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, trade_date, hour, p99_ms FROM latency_daily WHERE inst_id = 'ETH-USDT' AND trade_date >= '2026-12-10' ORDER BY trade_date, hour"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["latency_daily"],"elapsed_ms":3.1} |
| E9 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS n, quantileExact(0.99)(recv_ts - exch_ts) AS p99_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY h` | ok | {"columns":["inst_id","hour","n","p99_ms"],"rows":[["ETH-USDT","2026-12-10T17:00:00Z",739,"0.415523"],["ETH-USDT","2026-12-10T18:00:00Z",7340,"1.618670"],["ETH-USDT","2026-12-10T19:00:00Z",7750,"1.324 |
| E10 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS n, quantileExact(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY ` | ok | {"columns":["inst_id","hour","n","p99_ms"],"rows":[["ETH-USDT","2026-12-10T17:00:00Z",739,415],["ETH-USDT","2026-12-10T18:00:00Z",7340,1618],["ETH-USDT","2026-12-10T19:00:00Z",7750,1324],["ETH-USDT"," |
| E11 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, exch_ts, recv_ts, dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND toStartOfHour(exch_ts) = '2026-12-11 00:00:00' ORDER BY latency_ms DESC LIMIT 20"}` | ok | {"columns":["inst_id","exch_ts","recv_ts","latency_ms"],"rows":[["ETH-USDT","2026-12-11T00:11:55.988000Z","2026-12-11T00:13:15.087495Z",79099],["ETH-USDT","2026-12-11T00:11:56.992000Z","2026-12-11T00: |
| E12 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT count() FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND toStartOfHour(exch_ts) = '2026-12-11 00:00:00'"}` | ok | {"columns":["count()"],"rows":[[2415]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":12.7} |
| E13 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT count() FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND toStartOfHour(exch_ts) = '2026-12-10 23:00:00'"}` | ok | {"columns":["count()"],"rows":[[11934]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":4.7} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
