# 值班报告 case4-run2

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T19:14:25Z
- 模型：qwen3.7-flash；模型调用 9 次；token 输入 121,633、输出 3,215；费用 0.0269 元；耗时 43.2 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:03:01Z → 2026-12-11T00:22:09Z

ETH-USDT 采集延迟 P99 超标（当前 1214ms，最高达 47.7 秒）是由于主机在 2026-12-11 00:03-00:22 UTC 期间多次进入 Clamshell Sleep（合盖睡眠），导致采集进程暂停。主机睡眠期间不采集数据，唤醒后积压成交的 recv_ts 远大于 exch_ts，造成延迟计算值异常偏高。告警在 00:10 UTC 触发时主机正处于睡眠状态。数据本身完整（trades 有成交记录，无未补齐断档），对账将在每日作业（UTC+8 10:00）完成后验证。

## 发现

- 主机在 00:03-00:22 UTC 期间多次进入 Clamshell Sleep，每次持续 1-3 分钟，共 4 段睡眠 〔E7〕
- ETH-USDT 在 00:00 UTC 小时的 P99 延迟高达 47667 ms，其中 00:03、00:11-00:13 分钟的延迟分别达到 27467 ms、78488 ms 和 74348 ms，与主机睡眠时段完全对应 〔E14〕
- clock_offsets 正常（offset_ms 在 -12ms 到 +19ms 之间，rtt_ms 约 177-204ms），排除时钟偏差导致的误报 〔E13〕
- gaps 表无未补齐断档，trades 数据完整 〔E5, E4〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 失败率为 warn 级，属预期之内的提示，非事故原因 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程被挂起（风险：低）
- 如需临时测试，可在系统设置中禁用自动合盖睡眠或使用第三方工具阻止睡眠（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"ETH-USDT"},"value":1214.0,"threshold":{"op":">","value":1000},"for_s":900,"active_at |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":3.7} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"sql": "SELECT inst_id, hour, p99_ms, offset_ms FROM latency_daily WHERE trade_date = '2026-12-11' AND inst_id = 'ETH-USDT' ORDER BY hour", "max_rows": 24}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":24,"tables":["latency_daily"],"elapsed_ms":7.2} |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, hour, quantile(0.99)(recv_ts - exch_ts) AS p99_ms FROM (SELECT inst_id, toStartOfHour(exch_ts) AS hour, dateDiff('millisecond', exch_ts, recv_ts) AS latency FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-1` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression or function identifier `recv_ts` in scope SELECT inst_id, hour, quantile(0.99)(recv_ts - exch_ts) AS p99_ms FROM (SELECT inst_id, toStartOfHour(exch_t |
| E10 | sql_schema（model） | `{}` | ok | {"database":"ticktrace_oncall_eval","tables":{"ashare_adj_factor":[["code","LowCardinality(String)"],["ex_date","Date"],["fore_factor","Decimal(18, 8)"],["back_factor","Decimal(18, 8)"],["adjust_facto |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, quantileExactWeighted(0.99)(exch_ts, recv_ts - exch_ts) / 1000000 AS p99_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY hour"` | tool_error | [sql_error] ILLEGAL_TYPE_OF_ARGUMENT：Second argument (weight) for function quantileExactWeighted must be unsigned integer, but it has type Decimal(18, 6). (ILLEGAL_TYPE_OF_ARGUMENT)) |
| E12 | run_sql（model） | `{"sql": "SELECT toStartOfHour(exch_ts) AS hour, quantile(0.99)(toUInt64(dateDiff('microsecond', exch_ts, recv_ts)) / 1000) AS p99_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY hour ORDER BY hour", "max_ro` | ok | {"columns":["hour","p99_ms"],"rows":[["2026-12-10T17:00:00Z",415.50628000000006],["2026-12-10T18:00:00Z",1618.66727],["2026-12-10T19:00:00Z",1323.1694100000004],["2026-12-10T20:00:00Z",785.10647999999 |
| E13 | run_sql（model） | `{"sql": "SELECT ts, offset_ms, rtt_ms FROM clock_offsets WHERE ts >= '2026-12-10 22:00:00' AND ts < '2026-12-11 00:30:00' ORDER BY ts LIMIT 20", "max_rows": 20}` | ok | {"columns":["ts","offset_ms","rtt_ms"],"rows":[["2026-12-10T22:00:02.931000Z",3.37841796875,187.660791],["2026-12-10T22:05:04.911000Z",10.423095703125,181.756663],["2026-12-10T22:10:06.993000Z",5.5493 |
| E14 | run_sql（model） | `{"sql": "SELECT toStartOfMinute(exch_ts) AS minute, count() AS cnt, quantile(0.99)(toUInt64(dateDiff('microsecond', exch_ts, recv_ts)) / 1000) AS p99_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY minute O` | ok | {"columns":["minute","cnt","p99_ms"],"rows":[["2026-12-11T00:00:00Z",230,182.5434100000001],["2026-12-11T00:01:00Z",50,133.16679],["2026-12-11T00:02:00Z",57,254.30592],["2026-12-11T00:03:00Z",97,27467 |
| E15 | run_sql（model） | `{"sql": "SELECT trade_date, inst_id, completeness, passed FROM reconcile_daily FINAL WHERE trade_date >= '2026-12-09' AND trade_date <= '2026-12-11' ORDER BY trade_date, inst_id", "max_rows": 20}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":20,"tables":["reconcile_daily"],"elapsed_ms":3.8} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
