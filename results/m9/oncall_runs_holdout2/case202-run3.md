# 值班报告 case202-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T02:43:32Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 31,244、输出 5,048；费用 0.0103 元；耗时 50.5 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）
- 影响时段（UTC）：2026-12-11T00:03:01Z → 2026-12-11T00:22:09Z（按时间线事件 S1）

BTC-USDT 在 12-11 00:10-00:20 UTC 延迟 P99 达 70 秒的原因是主机合盖睡眠（Clamshell Sleep）。主机从 00:03:01Z 到 00:22:09Z 处于睡眠状态，采集进程暂停，积压的成交在唤醒后集中到达导致 recv_ts 远大于 exch_ts。受影响时段为 S1 全程 00:03:01Z → 00:22:09Z。数据本身未被丢弃，次日对账会用归档补齐；保持接电源并关闭合盖睡眠可避免此类延迟尖峰。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 睡眠起止 | 2026-12-11T00:03:01Z → 2026-12-11T00:22:09Z UTC |  |
| 睡眠时长 | 19 分钟 |  |
| 最高延迟 P99 | 80210 毫秒 |  |
| 入睡原因 | Clamshell Sleep |  |

## 发现

- 主机在 00:03:01Z 合盖进入 Clamshell Sleep，持续到 00:22:09Z 开盖唤醒，期间采集进程暂停。 〔E7〕
- 延迟尖峰 L8(00:03)、L9(00:11-00:13) 均落在 S1 期间或唤醒后 10 分钟内，P99 最高 80,210ms，与睡眠导致积压吻合。 〔E9〕
- 断线 D4(00:18:34) 和 D5(00:22:43) 均为 pong_timeout，发生在 S1 期间或刚结束，是睡眠导致连接失效的结果。 〔E8〕
- 其他延迟尖峰 L1-L7 不在睡眠期间，附近也无断线，且当分钟成交笔数远高于平时（2-24倍），属于行情突发导致的正常延迟升高。 〔E9〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率万分之几，属预期内提示。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 避免主机睡眠导致采集中断和延迟尖峰，建议值班期间保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep）。（风险：低，仅涉及 macOS 电源设置调整）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:24:00Z", "end": "2026-12-11T00:24:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:24:00Z","end":"2026-12-11T00:24:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:24:00' AND exch_ts < '2026-12-11 00:24:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":6.7} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:24:00' AND ts < '2026-12-11 00:24:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:24:00Z", "end": "2026-12-11T00:24:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:24:00Z","end":"2026-12-11T00:24:00Z","min_minutes":0},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[{"start":"2026-12-11T00:03:01Z","end":"2026-12-11T00 |
| E8 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:24:00' AND ts < '20` | ok | {"columns":["minute","disconnects","recovered","reasons","first_ts","last_ts"],"rows":[["2026-12-10T17:55:00Z",1,1,["fault_injected"],"2026-12-10T17:55:52.429000Z","2026-12-10T17:55:53.729000Z"],["202 |
| E9 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:24:00' AND exch_ts < '2026-12-11 00:24:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":["inst_id","minute","trades","p99_ms","trades_vs_median"],"rows":[["ETH-USDT","2026-12-10T17:50:00Z",76,1519,0.9],["BTC-USDT","2026-12-10T18:06:00Z",394,1039,1.9],["ETH-USDT","2026-12-10T18 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
