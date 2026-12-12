# 值班报告 case203-run2

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-12T02:45:10Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 30,944、输出 4,720；费用 0.0100 元；耗时 48.5 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:03:01Z → 2026-12-11T00:22:09Z（按时间线事件 S1）

BTC-USDT 采集延迟 P99 超过 1,000 ms 告警触发，根因为主机睡眠（Clamshell Sleep）。主机于 2026-12-11T00:03:01Z 开始睡眠，持续至 00:22:09Z（4段睡眠合并，共19分钟），期间采集进程暂停，醒来后积压的成交集中到达，导致 recv_ts 比 exch_ts 晚数十秒（L8-L9 最高达 80,210 ms）。告警从 00:20:00Z 开始触发，此时主机仍在睡眠中。同一段时间内的断线（D4、D5）也是睡眠造成的 pong_timeout。建议保持接电源并关闭合盖睡眠以避免此类问题。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 睡眠时长 | 19 分钟 | E7 |
| 延迟峰值 | 80210 ms | E9 |
| 告警触发时间 | 2026-12-11T00:20:00Z | E3 |
| 断线次数 | 4 次 | E8 |

## 发现

- 主机睡眠导致采集进程暂停，醒来后积压成交造成延迟超标 〔E7, E9〕
- 断线 D4、D5 发生在睡眠期间或唤醒后 10 分钟内，原因是 pong_timeout，是睡眠的结果 〔E7, E8〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 有 warn 级失败，但失败率极低（<0.05%），属于正常波动 〔E2〕
- gaps 表无未补齐断档，之前的断档均已处理 〔E5〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程被挂起（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:24:00Z", "end": "2026-12-11T00:24:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:24:00Z","end":"2026-12-11T00:24:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":70988.0,"threshold":{"op":">","value":1000},"for_s":900,"active_a |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:24:00' AND exch_ts < '2026-12-11 00:24:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":5.1} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:24:00' AND ts < '2026-12-11 00:24:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:24:00Z", "end": "2026-12-11T00:24:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:24:00Z","end":"2026-12-11T00:24:00Z","min_minutes":0},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[{"start":"2026-12-11T00:03:01Z","end":"2026-12-11T00 |
| E8 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:24:00' AND ts < '20` | ok | {"columns":["minute","disconnects","recovered","reasons","first_ts","last_ts"],"rows":[["2026-12-10T17:55:00Z",1,1,["fault_injected"],"2026-12-10T17:55:52.429000Z","2026-12-10T17:55:53.729000Z"],["202 |
| E9 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:24:00' AND exch_ts < '2026-12-11 00:24:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":["inst_id","minute","trades","p99_ms","trades_vs_median"],"rows":[["ETH-USDT","2026-12-10T17:50:00Z",76,1519,0.9],["BTC-USDT","2026-12-10T18:06:00Z",394,1039,1.9],["ETH-USDT","2026-12-10T18 |
| E10 | reconcile_status（model） | `{"start": "2026-12-10", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E11 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, ` | ok | {"columns":["inst_id","hour","ws_trades","p99_ms"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569,417],["BTC-USDT","2026-12-10T18:00:00Z",13573,1039],["BTC-USDT","2026-12-10T19:00:00Z",14305,1074],[" |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
