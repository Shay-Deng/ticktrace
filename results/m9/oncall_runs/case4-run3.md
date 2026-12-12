# 值班报告 case4-run3

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-12T02:23:23Z
- 模型：qwen3.7-flash；模型调用 5 次；token 输入 80,029、输出 10,486；费用 0.0244 元；耗时 102.8 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:03:01Z → 2026-12-11T00:22:09Z（按时间线事件 S1）

主机合盖睡眠（Clamshell Sleep）导致采集进程暂停约 19 分钟，醒来后积压成交集中到达，ETH-USDT 采集延迟 P99 最高达 80210ms，触发 LatencyP99High 告警（当前 1214ms）。睡眠期间还导致 2 次 pong_timeout 断线。S1 之前的延迟尖峰（L1-L7）附近无睡眠断线，成交笔数升高，属行情突发导致的短暂延迟，非事故。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 睡眠时长 | 19 分钟 | E7 |
| 延迟峰值 | 80210 ms | E9 |
| 告警触发时间 | 2026-12-11T00:10:00Z UTC | E3 |
| 断线次数 | 2 次 | E8 |

## 发现

- 主机在 2026-12-11T00:03:01Z → 2026-12-11T00:22:09Z 期间发生 Clamshell Sleep（合盖睡眠），共 4 段合并为 19 分钟。睡眠期间采集进程暂停，醒来后积压成交集中到达，导致延迟飙升：BTC-USDT p99 最高 80210ms，ETH-USDT p99 最高 79099ms。 〔E7, E9〕
- 睡眠期间及唤醒后 10 分钟内发生 2 次断线（D4: 00:18:34, D5: 00:22:43），原因均为 pong_timeout，是睡眠导致 WebSocket 连接失效的结果。 〔E7, E8〕
- LatencyP99High 告警于 2026-12-11T00:10:00Z 触发，ETH-USDT 当前值 1214ms，阈值 >1000ms，已持续 900 秒以上。 〔E3, E9〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程被挂起。可在 macOS 系统设置中关闭'使用电池时自动启用合盖睡眠'或在终端执行 sudo pmset -b disablesleep 1。

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"ETH-USDT"},"value":1214.0,"threshold":{"op":">","value":1000},"for_s":900,"active_at |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":3.0} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":0},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[{"start":"2026-12-11T00:03:01Z","end":"2026-12-11T00 |
| E8 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '20` | ok | {"columns":["minute","disconnects","recovered","reasons","first_ts","last_ts"],"rows":[["2026-12-10T17:55:00Z",1,1,["fault_injected"],"2026-12-10T17:55:52.429000Z","2026-12-10T17:55:53.729000Z"],["202 |
| E9 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":["inst_id","minute","trades","p99_ms","trades_vs_median"],"rows":[["ETH-USDT","2026-12-10T17:50:00Z",76,1519,0.9],["BTC-USDT","2026-12-10T18:06:00Z",394,1039,1.9],["ETH-USDT","2026-12-10T18 |
| E10 | active_alerts（model） | `{"include_rules": false}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"ETH-USDT"},"value":1214.0,"threshold":{"op":">","value":1000},"for_s":900,"active_at |
| E11 | quality_results（model） | `{"end": "2026-12-11T00:30:00Z", "max_rows": 10, "start": "2026-12-10T17:50:00Z"}` | ok | {"query":{"target":null,"rule":null,"passed":null,"start":"2026-12-10T17:50:00Z","end":"2026-12-11T00:30:00Z"},"row_count":10,"failed_rows":0,"failed_rules":[],"rows":[{"started_at":"2026-12-10T22:38: |
| E12 | reconcile_status（model） | `{"end": "2026-12-11", "max_rows": 20, "start": "2026-12-09"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E13 | daily_report（model） | `{"day": "2026-12-10"}` | tool_error | [not_found] 没有 2026-12-10 的日报。已有日报（最近 10 个）：2026-12-08 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
