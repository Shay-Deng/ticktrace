# 值班报告 case1-run3

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T19:06:06Z
- 模型：qwen3.7-flash；模型调用 3 次；token 输入 37,428、输出 2,163；费用 0.0092 元；耗时 22.0 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

主机于 2026-12-11T00:38:04Z 进入 Clamshell Sleep（合盖），采集进程随之停止，至 2026-12-11T15:21:56Z 开盖唤醒后恢复。BTC-USDT 和 ETH-USDT 在此 14.73 小时内无实时(ws)成交。BTC-USDT 存在两个未补齐断档（open/error 缺 35665 编号、partial/rest 剩余 84914 编号），GapNotFilled 告警因此触发。当日对账已通过(completeness=1.0)，归档已兜底补齐。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 中断时长 | 14.73 hours | E7 |
| 未补断档(BTC-USDT open/error) | 35665 ids | E5, E9 |
| 未补断档(BTC-USDT partial/rest) | 84914 ids | E5, E9 |
| 对账完整率(2026-12-10) | 1.0 | E1 |

## 发现

- 主机在 2026-12-11T00:38:04Z 进入 Clamshell Sleep，持续至 2026-12-11T15:21:56Z 开盖唤醒，期间采集进程完全停止。 〔E7〕
- BTC-USDT 和 ETH-USDT 在 00:38~15:21 UTC 无 ws 成交，与主机睡眠时段一致。 〔E4, E6〕
- BTC-USDT 有两个未补齐断档：open/error 缺 35665 编号（检测于 02:19，主机睡眠中无法补档），partial/rest 缺 284914 编号仅补 200000 笔（REST 上限），剩余 84914 编号未补。 〔E5, E9〕
- GapNotFilled 告警 value=84914 对应 partial 断档剩余未补数量，告警触发合理。 〔E3, E9〕
- 2026-12-10 交易日对账已通过(completeness=1.0)，归档已兜底补齐 ws 缺失数据。 〔E1〕
- trades_volume_jump 和 trades_ts_disorder 为 warn 级规则，失败率极低(0.028% 和 0.00009%)，属预期内提示。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 无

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
| E8 | active_alerts（model） | `{"include_rules": false}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"GapNotFilled","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":84914.0,"threshold":{"op":">","value":0},"for_s":1800,"active_at":" |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, status, fill_method, from_id, to_id, (to_id - from_id + 1) AS missing_ids, filled_rows, detected_at, updated_at FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY detected_at", "max_rows": 10}` | ok | {"columns":["inst_id","status","fill_method","from_id","to_id","missing_ids","filled_rows","detected_at","updated_at"],"rows":[["BTC-USDT","open","error",1105246138,1105281802,35665,0,"2026-12-11T02:1 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
