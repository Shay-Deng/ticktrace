# 值班报告 case1-run1

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T19:05:17Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 26,677、输出 3,084；费用 0.0078 元；耗时 29.3 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

BTC-USDT 和 ETH-USDT 实时采集因主机合盖睡眠中断 14.73 小时（2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z），期间无 ws 成交。BTC-USDT 有 2 个未补齐断档（open/error 缺 35665 笔，partial/rest 缺 284914 笔仅补 200000 笔），GapNotFilled 告警触发（值 84914.0）。对账已通过（completeness=1.0），归档兜底补齐了数据，但实时链路中断和断档未补齐仍属事故。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 中断时长 | 14.73 小时 |  |
| 中断起止 | 2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z |  |
| 未补齐断档数 | 2 个 |  |
| open/error 断档缺笔数 | 35665 笔 |  |
| partial/rest 断档缺笔数 | 284914 笔 |  |
| partial/rest 断档已补笔数 | 200000 笔 |  |
| GapNotFilled 告警值 | 84914 笔 |  |

## 发现

- 主机合盖睡眠从 2026-12-11T00:38:04Z 到 2026-12-11T15:21:56Z（14.73 小时），采集进程暂停运行。 〔E7〕
- collector_events 显示 gaierror 断线发生在 00:38:34Z（入睡后），之后直到 15:21:59Z 才出现新 disconnect，随后 recover，中断期间无任何事件。 〔E6〕
- SQL 查询确认 BTC-USDT 和 ETH-USDT 在 01:00~02:00Z 和 03:00~15:00Z 无 ws 成交。 〔E4〕
- gaps 表显示 BTC-USDT 有 1 个 open/error 断档（缺 35665 笔，已补 0）和 1 个 partial/rest 断档（缺 284914 笔，已补 200000 笔，受 REST 上限限制）。 〔E5〕
- GapNotFilled 告警触发，值 84914.0 对应 partial 断档剩余未补笔数（284914 - 200000 = 84914）。 〔E3〕
- 对账通过（completeness=1.0），归档已兜底补齐，但实时中断和断档未补齐仍构成事故。 〔E1〕
- 质量规则 warn 级失败率极低（volume_jump ~0.03%, ts_disorder ~0.0001%），属正常提示，非事故。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 避免后续交易日因合盖睡眠导致采集中断，建议连续采集期间保持接电源并关闭合盖睡眠。（风险：低）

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

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
