# 值班报告 case202-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T02:41:21Z
- 模型：qwen3.7-flash；模型调用 5 次；token 输入 82,759、输出 6,195；费用 0.0215 元；耗时 65.2 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）
- 影响时段（UTC）：2026-12-11T00:03:01Z → 2026-12-11T00:22:09Z（按时间线事件 S1）

BTC-USDT 在 12-11 00:10–00:20 UTC 的高延迟（P99 最高 80 秒）由主机合盖睡眠（Clamshell Sleep）引起。睡眠期间采集进程暂停，不采集也不记录断线；唤醒后积压成交集中到达，recv_ts 远大于 exch_ts。该时段无数据缺失，对账未触发异常（实时采集刚上线不久）。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 睡眠起止 | 2026-12-11T00:03:01Z → 2026-12-11T00:22:09Z UTC |  |
| 睡眠时长 | 19 分钟 |  |
| 入睡原因 | Clamshell Sleep |  |
| BTC-USDT P99 延迟峰值 | 80210 ms (00:11 UTC) |  |
| 受影响交易对 | BTC-USDT, ETH-USDT |  |

## 发现

- 主机在 00:03:01Z 合盖进入 Clamshell Sleep，中间 3 次短暂唤醒（均不到 10 分钟）后又睡去，直到 00:22:09Z 开盖才真正唤醒。睡眠期间采集进程完全暂停。 〔E7〕
- BTC-USDT 在 00:11–00:13 UTC 的 P99 延迟达 72–80 秒，ETH-USDT 同期 P99 达 74–79 秒，两个交易对同时升高，符合睡眠后积压成交集中到达的特征。 〔E9〕
- 00:18:34Z 和 00:22:43Z 的 pong_timeout 断线发生在睡眠期间或唤醒后 10 分钟内，是睡眠导致连接超时的结果。 〔E8〕
- trades_volume_jump 和 trades_ts_disorder 为 warn 级规则，失败率极低（万分之几），属于预期内的提示，不构成事故。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程被挂起。（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:24:00Z", "end": "2026-12-11T00:24:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:24:00Z","end":"2026-12-11T00:24:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:24:00' AND exch_ts < '2026-12-11 00:24:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.3} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:24:00' AND ts < '2026-12-11 00:24:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:24:00Z", "end": "2026-12-11T00:24:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:24:00Z","end":"2026-12-11T00:24:00Z","min_minutes":0},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[{"start":"2026-12-11T00:03:01Z","end":"2026-12-11T00 |
| E8 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:24:00' AND ts < '20` | ok | {"columns":["minute","disconnects","recovered","reasons","first_ts","last_ts"],"rows":[["2026-12-10T17:55:00Z",1,1,["fault_injected"],"2026-12-10T17:55:52.429000Z","2026-12-10T17:55:53.729000Z"],["202 |
| E9 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:24:00' AND exch_ts < '2026-12-11 00:24:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":["inst_id","minute","trades","p99_ms","trades_vs_median"],"rows":[["ETH-USDT","2026-12-10T17:50:00Z",76,1519,0.9],["BTC-USDT","2026-12-10T18:06:00Z",394,1039,1.9],["ETH-USDT","2026-12-10T18 |
| E10 | get_candles（model） | `{"inst_id": "BTC-USDT", "start": "2026-12-10T23:50:00Z", "end": "2026-12-11T00:25:00Z", "max_rows": 40}` | ok | {"query":{"inst_id":"BTC-USDT","exchange":"okx","start":"2026-12-10T23:50:00Z","end":"2026-12-11T00:25:00Z"},"summary":{"bars":0},"rows":[],"row_count":0,"truncated":false} |
| E11 | get_trades（model） | `{"inst_id": "BTC-USDT", "start": "2026-12-10T23:50:00Z", "end": "2026-12-11T00:25:00Z", "max_rows": 20}` | ok | {"query":{"inst_id":"BTC-USDT","exchange":"okx","start":"2026-12-10T23:50:00Z","end":"2026-12-11T00:25:00Z"},"rows":[{"trade_id":1105227091,"exch_ts":"2026-12-10T23:50:00.048Z","price":"47017.00000000 |
| E12 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, count() AS cnt FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 00:03:00' AND exch_ts < '2026-12-11 00:25:00' GROUP BY inst_id"}` | ok | {"columns":["inst_id","cnt"],"rows":[["ETH-USDT",1516],["BTC-USDT",5697]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":8.8} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
