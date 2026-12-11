# 值班报告 case104-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T22:48:08Z
- 模型：qwen3.7-flash；模型调用 9 次；token 输入 123,971、输出 18,019；费用 0.0392 元；耗时 176.8 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 info，模型 warning）
- 影响时段（UTC）：2026-12-11T00:00:00Z → 2026-12-11T00:38:04Z

ETH-USDT 在 2026-12-11 00:00–00:30 UTC 的采集延迟 P99 高达 29.06 秒（[E8]），远高于此前各小时的 0.4–1.6 秒。根本原因是主机在 00:38:04Z 进入 Clamshell Sleep（[E7]），采集进程暂停；睡眠前已通过 WebSocket 接收的交易数据在主机 15:21:56Z 唤醒后才写入 trades 表，导致这些交易的 recv_ts 被记录为唤醒时间（~15:21:59Z），而 exch_ts 仍是交易所原始时间（00:00–00:38Z），从而产生数十秒的虚假延迟。受影响时段为 2026-12-11T00:00:00Z → 2026-12-11T00:38:04Z（该时段内所有 ws 成交共 3605 笔，其 recv_ts 均被记录为唤醒时间）。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| P99 延迟 | 29.06 秒 | E8 |
| 受影响时段内 ws 成交笔数 | 3605 笔 | E10, E11 |
| 主机睡眠起止 | 2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z UTC | E7 |
| 睡眠时长 | 14.73 小时 | E7 |

## 发现

- ETH-USDT 在 00:00 UTC 小时的 P99 延迟为 29.06 秒，而此前各小时均在 0.4–1.6 秒之间。 〔E8〕
- 00:00–00:30 UTC 有 2418 笔 ws 成交，00:30–00:38:04 UTC 有 1187 笔 ws 成交；00:38:04–02:19:03 UTC 无 ws 成交（主机睡眠期间采集进程暂停）。 〔E10, E11, E12, E13, E14〕
- 00:00–03:00 UTC 范围内所有 ws 成交的 max_recv_ts 为 15:21:59.946Z（[E9]），证实睡眠前接收的数据在唤醒后才写入，导致 recv_ts 远大于 exch_ts。 〔E9〕
- 主机在 2026-12-11T00:38:04Z 进入 Clamshell Sleep，持续至 15:21:56Z（14.73 小时），wake_reason 为 lid,user_activity。 〔E7〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程在夜间暂停。可在 macOS 系统设置中禁用自动关闭显示器和合盖时进入睡眠，或使用 caffeinate 工具维持运行。（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","error",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 16:00:00' AND ts < '2026-12-11 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",10,"2026-12-10T17:50:10.991000Z","2026-12-11T15:22:00.616000Z"],["connect","wss://ws.okx.com/ws |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z","min_minutes":10},"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:38:04Z","end":"2026-1 |
| E8 | run_sql（model） | `{"sql": "SELECT inst_id, toDate(exch_ts) AS trade_date, toHour(exch_ts) AS hour, count() AS cnt, avg(recv_ts - exch_ts) AS avg_ms, quantile(0.99)(recv_ts - exch_ts) AS p99_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00' AND inst_id = 'ETH-U` | ok | {"columns":["inst_id","trade_date","hour","cnt","avg_ms","p99_ms"],"rows":[["ETH-USDT","2026-12-10",17,739,0.1596293355886333,"0.415506"],["ETH-USDT","2026-12-10",18,7340,0.19127989182561309,"1.618667 |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS cnt, min(exch_ts) AS min_exch, max(exch_ts) AS max_exch, min(recv_ts) AS min_recv, max(recv_ts) AS max_recv FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 03:00:00' GROUP BY inst_id", "max_ro` | ok | {"columns":["inst_id","cnt","min_exch","max_exch","min_recv","max_recv"],"rows":[["ETH-USDT",7362,"2026-12-11T00:00:00.305000Z","2026-12-11T02:44:53.758000Z","2026-12-11T00:00:00.391335Z","2026-12-11T |
| E10 | run_sql（model） | `{"sql": "SELECT count() AS cnt, min(exch_ts) AS min_exch, max(exch_ts) AS max_exch FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 00:30:00'", "max_rows": 5}` | ok | {"columns":["cnt","min_exch","max_exch"],"rows":[[2418,"2026-12-11T00:00:00.305000Z","2026-12-11T00:29:59.060000Z"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":10.8} |
| E11 | run_sql（model） | `{"sql": "SELECT count() AS cnt, min(exch_ts) AS min_exch, max(exch_ts) AS max_exch FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-11 00:30:00' AND exch_ts < '2026-12-11 01:00:00'", "max_rows": 5}` | ok | {"columns":["cnt","min_exch","max_exch"],"rows":[[1187,"2026-12-11T00:30:00.218000Z","2026-12-11T00:38:03.090000Z"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":15.7} |
| E12 | run_sql（model） | `{"sql": "SELECT count() AS cnt, min(exch_ts) AS min_exch, max(exch_ts) AS max_exch FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-11 01:00:00' AND exch_ts < '2026-12-11 03:00:00'", "max_rows": 5}` | ok | {"columns":["cnt","min_exch","max_exch"],"rows":[[3757,"2026-12-11T02:19:03.848000Z","2026-12-11T02:44:53.758000Z"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":20.2} |
| E13 | run_sql（model） | `{"sql": "SELECT count() AS cnt, min(exch_ts) AS min_exch, max(exch_ts) AS max_exch FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-11 00:30:00' AND exch_ts < '2026-12-11 00:38:04'", "max_rows": 5}` | ok | {"columns":["cnt","min_exch","max_exch"],"rows":[[1187,"2026-12-11T00:30:00.218000Z","2026-12-11T00:38:03.090000Z"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":5.3} |
| E14 | run_sql（model） | `{"sql": "SELECT count() AS cnt, min(exch_ts) AS min_exch, max(exch_ts) AS max_exch FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-11 00:38:04' AND exch_ts < '2026-12-11 02:19:03'", "max_rows": 5}` | ok | {"columns":["cnt","min_exch","max_exch"],"rows":[[0,"1970-01-01T00:00:00Z","1970-01-01T00:00:00Z"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":14.4} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
