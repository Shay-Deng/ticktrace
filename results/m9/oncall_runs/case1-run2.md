# 值班报告 case1-run2

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T21:14:48Z
- 模型：qwen3.7-flash；模型调用 10 次；token 输入 146,161、输出 4,445；费用 0.0328 元；耗时 53.3 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

主机在 2026-12-11T00:38:04Z 合盖进入 Clamshell Sleep，采集进程暂停运行至 2026-12-11T15:21:56Z（开盖唤醒），导致 BTC-USDT 和 ETH-USDT 实时 ws 采集中断约 14.73 小时。中断期间产生两个未补齐断档：BTC-USDT 一个 open/error（缺 35665 个编号，REST 补档失败）和一个 partial/rest（缺 284914 个编号，REST 只补了 200000 笔上限）。这些断档将在次日对账时用官方归档兜底补齐。当前 GapNotFilled 告警值 84914 对应 BTC-USDT partial 断档剩余未补齐数。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 中断时长 | 14.73 hours | E7 |
| 睡眠原因 | Clamshell Sleep | E7 |
| 唤醒原因 | lid (开盖) | E7 |
| BTC-USDT open/error 断档缺失编号 | 35665 ids | E5, E9 |
| BTC-USDT partial/rest 断档总缺失编号 | 284914 ids | E5, E9 |
| BTC-USDT partial/rest 已补笔数 | 200000 rows | E5, E9 |
| BTC-USDT partial/rest 剩余未补齐 | 84914 ids | E3, E5 |
| ETH-USDT 未补齐断档 | 0 gaps | E13 |

## 发现

- 主机在 2026-12-11T00:38:04Z 合盖进入 Clamshell Sleep，持续至 2026-12-11T15:21:56Z 开盖唤醒，时长 14.73 小时。睡眠期间采集进程完全暂停，无任何 collector_events 记录。 〔E7, E6〕
- BTC-USDT 和 ETH-USDT 在 2026-12-11T01:00~02:00Z 和 03:00~15:00Z 之间没有 ws 成交，与主机睡眠时段完全吻合。 〔E4〕
- BTC-USDT 有两个未补齐断档：open/error（缺 35665 编号，REST 补档失败）和 partial/rest（缺 284914 编号，REST 只补了 200000 笔上限）。ETH-USDT 无未补齐断档。 〔E5, E9, E13〕
- GapNotFilled 告警当前值 84914 对应 BTC-USDT partial 断档剩余未补齐编号数（284914 - 200000 = 84914）。 〔E3, E5〕
- 2026-12-10 交易日对账已通过（completeness=1.0），但 2026-12-11 尚未跑每日作业（E10 无记录），因此断档尚未用归档兜底补齐。 〔E1, E10〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 有 warn 级失败，但失败率极低（volume_jump: 319/1119793 ≈ 0.029%，ts_disorder: 1/1119793），属于预期之内的提示，不构成事故。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免后续交易日再次发生类似中断（风险：低）
- 等 2026-12-11 每日作业跑完后用 reconcile_status 确认完整率为 1；如需提前处理可执行 ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-11（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"GapNotFilled","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":84914.0,"threshold":{"op":">","value":0},"for_s":1800,"active_at":" |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","error",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 16:00:00' AND ts < '2026-12-11 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",10,"2026-12-10T17:50:10.991000Z","2026-12-11T15:22:00.616000Z"],["connect","wss://ws.okx.com/ws |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z","min_minutes":10},"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:38:04Z","end":"2026-1 |
| E8 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 16:00:00' AND ts < '2026-12-11 16:00:00' GROUP BY kind, detail ORDER BY first_ts"}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",10,"2026-12-10T17:50:10.991000Z","2026-12-11T15:22:00.616000Z"],["connect","wss://ws.okx.com/ws |
| E9 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, detected_at, updated_at FROM gaps FINAL WHERE status != 'filled' ORDER BY inst_id, detected_at"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","filled_rows","detected_at","updated_at"],"rows":[["BTC-USDT",1105246138,1105281802,"open","error",0,"2026-12-11T02:19:03.404000Z","2026- |
| E10 | reconcile_status（model） | `{"start": "2026-12-11", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-11","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E11 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, source, count() AS cnt, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades WHERE toDate(exch_ts, 'Asia/Shanghai') = '2026-12-11' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt","first_exch","last_exch"],"rows":[["BTC-USDT","ws",167995,"2026-12-10T17:50:10.985000Z","2026-12-11T15:59:59.149000Z"],["BTC-USDT","rest",206066,"2026-12-10T17:52: |
| E12 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT ts, kind, detail FROM collector_events WHERE kind = 'recovered' AND ts >= '2026-12-10 16:00:00' ORDER BY ts DESC LIMIT 5"}` | ok | {"columns":["ts","kind","detail"],"rows":[["2026-12-11T15:22:01.051000Z","recovered","first data after reconnect"],["2026-12-11T15:22:00.987000Z","recovered","first data after reconnect"],["2026-12-11 |
| E13 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows FROM gaps FINAL WHERE status != 'filled' AND inst_id = 'ETH-USDT' GROUP BY inst_id, status, fill_method"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["gaps"],"elapsed_ms":3.4} |
| E14 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT inst_id, status, fill_method, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, sum(to_id - from_id + 1) - sum(filled_rows) AS remaining FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id"}` | tool_error | [sql_error] ILLEGAL_AGGREGATION：Aggregate function sum(filled_rows) AS filled_rows is found inside another aggregate function in query. (ILLEGAL_AGGREGATION)) |
| E15 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT inst_id, status, fill_method, (to_id - from_id + 1) AS missing_ids, filled_rows FROM gaps FINAL WHERE status != 'filled'"}` | ok | {"columns":["inst_id","status","fill_method","missing_ids","filled_rows"],"rows":[["BTC-USDT","open","error",35665,0],["BTC-USDT","partial","rest",284914,200000]],"row_count":2,"truncated":false,"max_ |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
