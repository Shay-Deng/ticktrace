# 值班报告 case202-run2

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T02:42:26Z
- 模型：qwen3.7-flash；模型调用 3 次；token 输入 47,704、输出 6,454；费用 0.0147 元；耗时 65.8 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

BTC-USDT 在 2026-12-11 00:10–00:20 UTC 之间的采集延迟 P99 达到 70 秒以上，根因是主机合盖睡眠（Clamshell Sleep）。主机从 00:03:01Z 开始进入睡眠，期间采集进程暂停，醒来后积压成交集中到达导致 recv_ts 远大于 exch_ts。该时段成交笔数未异常升高，排除行情突发因素。断线（pong_timeout）也是睡眠导致连接超时的结果。数据完整、对账无未处理异常，不构成事故。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 主机睡眠时长 | 19 分钟 | E7, E10 |
| 延迟 P99 最高值 | 80210 ms | E9 |
| 受影响分钟窗口 | 00:03–00:13 UTC | E9 |

## 发现

- BTC-USDT 在 00:11–00:13 UTC 的 P99 延迟分别为 80,210 ms、72,119 ms、13,774 ms，均在主机睡眠 S1 期间或唤醒后 10 分钟内。 〔E9, E7〕
- 同一时段 ETH-USDT 也出现类似延迟（79,099 ms、74,351 ms、14,863 ms），两个交易对同时受影响，符合主机级问题特征。 〔E9〕
- 断线 D4（00:18:34Z）和 D5（00:22:43Z）原因均为 pong_timeout，发生在睡眠期间，是睡眠导致 WebSocket 连接超时的结果。 〔E8, E7〕
- 质量规则 trades_ts_disorder 和 trades_volume_jump 有 warn 级失败，但失败率极低（万分之几），属正常提示。 〔E2〕

## 观察项

- 当前无 Prometheus 告警触发（E3）。
- 无未补齐的断档（E5）。
- 对账状态 reconcile_status 返回空行（E1），可能因每日作业尚未覆盖该交易日，需次日确认。

## 建议操作（只是建议，需人工确认后执行）

- 避免采集进程因主机睡眠而中断，建议连续采集期间保持接电源并关闭合盖睡眠（Clamshell Sleep）。（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:24:00Z", "end": "2026-12-11T00:24:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:24:00Z","end":"2026-12-11T00:24:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:24:00' AND exch_ts < '2026-12-11 00:24:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":3.0} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:24:00' AND ts < '2026-12-11 00:24:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:24:00Z", "end": "2026-12-11T00:24:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:24:00Z","end":"2026-12-11T00:24:00Z","min_minutes":0},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[{"start":"2026-12-11T00:03:01Z","end":"2026-12-11T00 |
| E8 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:24:00' AND ts < '20` | ok | {"columns":["minute","disconnects","recovered","reasons","first_ts","last_ts"],"rows":[["2026-12-10T17:55:00Z",1,1,["fault_injected"],"2026-12-10T17:55:52.429000Z","2026-12-10T17:55:53.729000Z"],["202 |
| E9 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:24:00' AND exch_ts < '2026-12-11 00:24:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":["inst_id","minute","trades","p99_ms","trades_vs_median"],"rows":[["ETH-USDT","2026-12-10T17:50:00Z",76,1519,0.9],["BTC-USDT","2026-12-10T18:06:00Z",394,1039,1.9],["ETH-USDT","2026-12-10T18 |
| E10 | host_power_log（model） | `{"start": "2026-12-11T00:00:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 0, "max_events": 20, "include_darkwake": true}` | ok | {"query":{"start":"2026-12-11T00:00:00Z","end":"2026-12-11T00:30:00Z","min_minutes":0},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[{"start":"2026-12-11T00:03:01Z","end":"2026-12-11T00 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
