# 值班报告 case4-run1

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T21:25:22Z
- 模型：qwen3.7-flash；模型调用 12 次；token 输入 211,574、输出 4,832；费用 0.0462 元；耗时 64.8 秒；结束原因：forced:max_tokens

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:03:01Z → 2026-12-11T00:03:18Z

ETH-USDT 采集延迟 P99 告警（1214ms，阈值 1000ms）由主机合盖睡眠导致。主机在 2026-12-11T00:03:01Z 进入 Clamshell Sleep，采集进程暂停；积压的成交数据在短暂唤醒后集中接收，产生 11-27 秒的高延迟（E14）。这些高延迟样本推高了 Prometheus 直方图的 P99 值，告警从 00:10 UTC 开始触发（E3）。主机时钟偏差正常（offset ±12ms，RTT ~180ms，E11），无断档未补齐问题（E5）。质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率约万分之几（E2），属预期内提示，非事故原因。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 主机睡眠时长 | 17 秒 | E7 |
| 高延迟样本数 | 10 笔 | E14 |
| 最高延迟 | 27927 ms | E14 |
| 告警当前值 | 1214 ms | E3 |
| 告警触发时间 | 2026-12-11T00:10:00Z | E3 |

## 发现

- 主机在 00:03:01Z 合盖睡眠，采集进程暂停，交易所推送的成交数据积压。 〔E7〕
- 主机在 00:03:18Z 开盖唤醒后，积压的成交（exch_ts 00:03:03-00:03:20）在 00:03:31 左右被接收，产生 11-27 秒延迟。 〔E14〕
- Prometheus LatencyP99High 告警针对 ETH-USDT，当前值 1214ms，超过 1000ms 阈值，自 00:10 UTC 起触发。 〔E3〕
- clock_offsets 显示时钟偏差小（±12ms），RTT 约 180ms，排除时钟漂移或网络抖动导致的延迟升高。 〔E11〕
- gaps 表无未补齐断档，对账状态待每日作业运行后确认（当前无 reconcile_daily 数据是预期行为）。 〔E5, E1〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 失败率约万分之几（如 379/1146898 ≈ 0.03%），为 warn 级提示，属正常现象。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程在夜间暂停。可在系统设置中禁用 '当显示器关闭时自动进入睡眠' 或将超时设为更长。（风险：低。修改电源管理设置，不影响数据采集逻辑。）
- 确认次日每日作业（2026-12-11 10:00 UTC+8 / 02:00 UTC）正常运行，reconcile_daily 完整率为 1。如有缺失，手动执行：ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-10（风险：低。标准对账流程，不会丢失数据。）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"ETH-USDT"},"value":1214.0,"threshold":{"op":">","value":1000},"for_s":900,"active_at |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.6} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"sql": "SELECT inst_id, hour, count() AS samples, avg(recv_ts - exch_ts) AS avg_ms, quantile(0.99)(recv_ts - exch_ts) AS p99_ms FROM (SELECT inst_id, toStartOfHour(exch_ts) AS hour, (recv_ts - exch_ts) * 1000 AS diff_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 17:50:00' AND exch_t` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression or function identifier `recv_ts` in scope SELECT inst_id, hour, count() AS samples, avg(recv_ts - exch_ts) AS avg_ms, quantile(0.99)(recv_ts - exch_ts |
| E9 | sql_schema（model） | `{}` | ok | {"database":"ticktrace_oncall_eval","tables":{"ashare_adj_factor":[["code","LowCardinality(String)"],["ex_date","Date"],["fore_factor","Decimal(18, 8)"],["back_factor","Decimal(18, 8)"],["adjust_facto |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS samples, avg(recv_ts - exch_ts) * 1000 AS avg_ms, quantile(0.99)(recv_ts - exch_ts) * 1000 AS p99_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 17:50:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORD` | ok | {"columns":["inst_id","hour","samples","avg_ms","p99_ms"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569,149.75449904397706,"417.101000"],["BTC-USDT","2026-12-10T18:00:00Z",13573,125.30495984675457," |
| E11 | run_sql（model） | `{"sql": "SELECT ts, offset_ms, rtt_ms FROM clock_offsets WHERE ts >= '2026-12-10 22:00:00' AND ts < '2026-12-11 00:30:00' ORDER BY ts LIMIT 20", "max_rows": 20}` | ok | {"columns":["ts","offset_ms","rtt_ms"],"rows":[["2026-12-10T22:00:02.931000Z",3.37841796875,187.660791],["2026-12-10T22:05:04.911000Z",10.423095703125,181.756663],["2026-12-10T22:10:06.993000Z",5.5493 |
| E12 | run_sql（model） | `{"sql": "SELECT inst_id, trade_id, exch_ts, recv_ts, (recv_ts - exch_ts) * 1000 AS diff_ms, source FROM trades WHERE inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10 23:55:00' AND exch_ts < '2026-12-11 00:30:00' ORDER BY exch_ts LIMIT 30", "max_rows": 30}` | ok | {"columns":["inst_id","trade_id","exch_ts","recv_ts","diff_ms","source"],"rows":[["ETH-USDT",905748389,"2026-12-10T23:55:00.188000Z","2026-12-10T23:55:00.272269Z","84.269000","ws"],["ETH-USDT",9057483 |
| E13 | run_sql（model） | `{"sql": "SELECT inst_id, trade_id, exch_ts, recv_ts, dateDiff('millisecond', exch_ts, recv_ts) AS diff_ms, source FROM trades WHERE inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 00:30:00' ORDER BY exch_ts LIMIT 50", "max_rows": 50}` | ok | {"columns":["inst_id","trade_id","exch_ts","recv_ts","diff_ms","source"],"rows":[["ETH-USDT",905749361,"2026-12-11T00:00:00.305000Z","2026-12-11T00:00:00.391335Z",86,"ws"],["ETH-USDT",905749362,"2026- |
| E14 | run_sql（model） | `{"sql": "SELECT inst_id, trade_id, exch_ts, recv_ts, dateDiff('millisecond', exch_ts, recv_ts) AS diff_ms FROM trades WHERE inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 00:30:00' AND dateDiff('millisecond', exch_ts, recv_ts) > 1000 ORDER BY exch_ts LIMIT 20", "` | ok | {"columns":["inst_id","trade_id","exch_ts","recv_ts","diff_ms"],"rows":[["ETH-USDT",905749708,"2026-12-11T00:03:03.473000Z","2026-12-11T00:03:31.400865Z",27927],["ETH-USDT",905749709,"2026-12-11T00:03 |
| E15 | run_sql（model） | `{"sql": "SELECT kind, detail, ts FROM collector_events WHERE ts >= '2026-12-11 00:02:00' AND ts < '2026-12-11 00:05:00' ORDER BY ts", "max_rows": 20}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":20,"tables":["collector_events"],"elapsed_ms":3.4} |
| E16 | run_sql（model） | `{"sql": "SELECT inst_id, trade_id, exch_ts, recv_ts, dateDiff('millisecond', exch_ts, recv_ts) AS diff_ms FROM trades WHERE inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-11 00:03:31:00' AND exch_ts < '2026-12-11 00:10:00' AND dateDiff('millisecond', exch_ts, recv_ts) > 100 ORDER BY exch_ts LIMIT 20",` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-11 00:03:31:00' to type DateTime64(3, 'UTC'): while executing function greaterOrEquals on arguments __table2.exch_ts DateTime64(3, 'UTC') DateT |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
