# 值班报告 case4-run1

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-12T02:21:29Z
- 模型：qwen3.7-flash；模型调用 3 次；token 输入 47,911、输出 7,449；费用 0.0155 元；耗时 73.4 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:03:01Z → 2026-12-11T00:22:09Z（按时间线事件 S1）

ETH-USDT LatencyP99High 告警由主机合盖睡眠引起。2026-12-11T00:03:01Z → 00:22:09Z 期间主机进入 Clamshell Sleep（4 段共 19 分钟），采集进程暂停；唤醒后积压成交集中到达，P99 延迟达 27,927ms~80,210ms（E9），告警从 00:10:00Z 开始触发（E3）。断线 D4/D5 也是睡眠导致的 pong_timeout 重连（E8）。对账尚未执行（正常流程，E10），无未补齐断档（E5）。处理办法：保持笔记本接电源并关闭合盖睡眠。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 睡眠时长 | 19 分钟 | E7 |
| 延迟峰值 | 80210 ms | E9 |
| 告警持续时间 | 900 秒 | E3 |
| 断线次数 | 4 次 | E8 |

## 发现

- 告警触发原因是主机合盖睡眠导致采集暂停，唤醒后积压成交造成延迟飙升 〔E7, E9, E8〕
- L8（00:03-00:04 UTC）和 L9（00:11-00:14 UTC）延迟尖峰落在 S1 睡眠期间或唤醒后 10 分钟内，成交笔数接近中位数，符合睡眠后积压特征 〔E7, E9〕
- D4（00:18:34Z）和 D5（00:22:43Z）断线为 pong_timeout，发生在 S1 期间或唤醒后 10 分钟内，是睡眠导致连接超时的结果 〔E7, E8〕
- gaps 表无未补齐断档，所有断档已处理 〔E5〕
- reconcile_status 在 2026-12-10~11 返回 0 行，因为采集从 17:50 UTC 才开始，对账需等次日 02:00 UTC 执行，属正常流程 〔E10, E4〕

## 观察项

- L1-L7 延迟尖峰（17:50~23:57 UTC）附近无睡眠和断线，当分钟成交笔数为中位数的 1.9x~23.9 倍，是行情突发导致交易所推送和本机处理变慢；持续时间短（1-2 分钟），撑不满告警 15 分钟要求，不构成事故
- D1（17:55:52Z fault_injected）、D2（22:20:57Z ConnectionClosedError）、D3（23:00:12Z pong_timeout）断线均短暂恢复，不影响数据完整性
- trades_volume_jump 和 trades_ts_disorder 为 warn 级规则，失败率约万分之几，属预期内提示（E2）

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程被挂起（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"ETH-USDT"},"value":1214.0,"threshold":{"op":">","value":1000},"for_s":900,"active_at |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.4} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":0},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[{"start":"2026-12-11T00:03:01Z","end":"2026-12-11T00 |
| E8 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '20` | ok | {"columns":["minute","disconnects","recovered","reasons","first_ts","last_ts"],"rows":[["2026-12-10T17:55:00Z",1,1,["fault_injected"],"2026-12-10T17:55:52.429000Z","2026-12-10T17:55:53.729000Z"],["202 |
| E9 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":["inst_id","minute","trades","p99_ms","trades_vs_median"],"rows":[["ETH-USDT","2026-12-10T17:50:00Z",76,1519,0.9],["BTC-USDT","2026-12-10T18:06:00Z",394,1039,1.9],["ETH-USDT","2026-12-10T18 |
| E10 | reconcile_status（model） | `{"start": "2026-12-10", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
