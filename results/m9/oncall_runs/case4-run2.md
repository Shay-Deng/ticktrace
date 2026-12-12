# 值班报告 case4-run2

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-12T02:22:42Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 29,792、输出 3,824；费用 0.0090 元；耗时 40.3 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:03:01Z → 2026-12-11T00:22:09Z（按时间线事件 S1）

ETH-USDT 采集延迟 P99 超过 1,000 ms 告警由主机睡眠引起。2026-12-11T00:03:01Z 主机进入 Clamshell Sleep（合盖睡眠），采集进程暂停；唤醒后积压成交集中到达，导致 recv_ts 与 exch_ts 偏差达数万毫秒。告警 active_at 为 00:10:00Z，正处于睡眠期间。断线 D4、D5 的 pong_timeout 也是睡眠导致连接失效的结果。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 睡眠时长 | 19 分钟 | E7 |
| 延迟峰值 | 80210 ms | E9 |
| 告警当前值 | 1214 ms | E3 |

## 发现

- 主机于 2026-12-11T00:03:01Z 进入 Clamshell Sleep，共 4 段短睡眠合并为 19 分钟，期间采集进程暂停 〔E7〕
- L8、L9 延迟尖峰（最高 27,927 ms 和 80,210 ms）落在 S1 期间或唤醒后 10 分钟内，是睡眠导致积压成交集中到达的结果 〔E9〕
- D4、D5 断线（pong_timeout）发生在 S1 期间或唤醒后 10 分钟内，是睡眠导致 WebSocket 连接超时的结果 〔E8〕
- 告警 LatencyP99High 当前值 1,214 ms，active_at 00:10:00Z，正处于睡眠期间 〔E3〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程被挂起（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"ETH-USDT"},"value":1214.0,"threshold":{"op":">","value":1000},"for_s":900,"active_at |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":3.8} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":0},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[{"start":"2026-12-11T00:03:01Z","end":"2026-12-11T00 |
| E8 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '20` | ok | {"columns":["minute","disconnects","recovered","reasons","first_ts","last_ts"],"rows":[["2026-12-10T17:55:00Z",1,1,["fault_injected"],"2026-12-10T17:55:52.429000Z","2026-12-10T17:55:53.729000Z"],["202 |
| E9 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":["inst_id","minute","trades","p99_ms","trades_vs_median"],"rows":[["ETH-USDT","2026-12-10T17:50:00Z",76,1519,0.9],["BTC-USDT","2026-12-10T18:06:00Z",394,1039,1.9],["ETH-USDT","2026-12-10T18 |
| E10 | active_alerts（model） | `{"include_rules": false}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"ETH-USDT"},"value":1214.0,"threshold":{"op":">","value":1000},"for_s":900,"active_at |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
