# 值班报告 case3-run2

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T18:42:44Z
- 模型：qwen3.7-flash；模型调用 5 次；token 输入 77,738、输出 5,574；费用 0.0200 元；耗时 54.0 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

BTC-USDT 存在两个未补齐的断档（open/error 35665 笔、partial/rest 284914 笔中已补 200000 笔），导致 GapNotFilled 告警触发。根本原因是主机在 2026-12-11T00:38:04Z 到 2026-12-11T15:21:56Z 期间处于 Clamshell Sleep，采集进程暂停。每日作业会在 2026-12-12T02:00:00Z 用官方归档补齐这些断档，对账会通过，数据完整性最终不受影响。当前状态为 incident，因为断档确实未补齐。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 主机睡眠时长 | 14.73 小时 | E7 |
| 未补齐断档数 | 2 | E5 |
| open/error 断档缺失笔数 | 35665 笔 | E5 |
| partial/rest 断档缺失笔数 | 284914 笔 | E5 |
| partial/rest 断档已补笔数 | 200000 笔 | E5 |

## 发现

- 主机在 2026-12-11T00:38:04Z 到 2026-12-11T15:21:56Z 期间处于 Clamshell Sleep（合盖睡眠），时长 14.73 小时，采集进程暂停，导致这段时间没有实时成交。 〔E7〕
- BTC-USDT 有两个未补齐的断档：status=open/fill_method=error 缺 35665 笔（已补 0 笔），status=partial/fill_method=rest 缺 284914 笔（已补 200000 笔，REST 补档达到上限）。这两个断档在主机睡眠期间或刚唤醒时检测到。 〔E5, E8〕
- 2026-12-11 交易日的对账结果尚未生成（row_count=0），因为每日作业在 UTC+8 10:00（UTC 02:00）处理前一天，2026-12-11 的对账需等到 2026-12-12T02:00:00Z 才会执行。当前断档确实未补齐。 〔E9〕
- GapNotFilled 告警正在触发，标签 inst=BTC-USDT，当前值 84914.0，active_at=2026-12-11T15:52:01Z。 〔E3〕

## 观察项

- 2026-12-10 交易日对账已通过（completeness=1.0），质量规则只有 warn 级的少量失败（trades_ts_disorder 1 条，trades_volume_jump 319 条），属于预期之内，不是事故。
- ETH-USDT 同样受主机睡眠影响，在 2026-12-11T01:00:00Z 到 2026-12-11T15:00:00Z 之间没有 ws 成交，但未触发 GapNotFilled 告警（可能因为断档较小或未检测）。

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程因主机睡眠而暂停，减少断档产生。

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
| E8 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT from_id, to_id, detected_at, updated_at FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY detected_at"}` | ok | {"columns":["from_id","to_id","detected_at","updated_at"],"rows":[[1105246138,1105281802,"2026-12-11T02:19:03.404000Z","2026-12-11T15:21:57.670000Z"],[1105292945,1105577858,"2026-12-11T15:22:01.051000 |
| E9 | reconcile_status（model） | `{"end": "2026-12-11", "max_rows": 10, "start": "2026-12-11"}` | ok | {"query":{"start":"2026-12-11","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E10 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT min(exch_ts) as first_after, max(exch_ts) as last_before FROM trades WHERE inst_id = 'BTC-USDT' AND (exch_ts < '2026-12-11 00:38:04' OR exch_ts > '2026-12-11 15:21:56') AND source = 'ws'"}` | ok | {"columns":["first_after","last_before"],"rows":[["2026-12-10T17:50:10.985000Z","2026-12-11T15:59:59.149000Z"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":13.4} |
| E11 | daily_report（model） | `{"day": "2026-12-10"}` | ok | {"summary":{"day":"2026-12-10","generated_at":"2026-12-11T02:19:31+00:00","commit":"2418abb78b","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7754 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
