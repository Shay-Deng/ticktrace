# 值班报告 case1-run2

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-12T03:51:17Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 27,021、输出 5,643；费用 0.0099 元；耗时 50.3 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

主机于 2026-12-11T00:38:04Z 合盖进入 Clamshell Sleep，至 2026-12-11T15:21:56Z 开盖唤醒，持续 14.73 小时。睡眠期间采集进程暂停，导致 BTC-USDT 和 ETH-USDT 实时（ws）采集中断约 14.7 小时。BTC-USDT 产生 2 个未补齐断档（open/error 缺 35665 笔、partial/rest 缺 284914 笔已补 200000 笔），GapNotFilled 告警正在触发（值 84914.0）。每日对账将在次日（12-12 凌晨）用官方归档兜底补齐，预期 completeness=1.0。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 中断时长 | 14.73 hours |  |
| 中断起止 | 2026-12-11T00:38:04Z ~ 2026-12-11T15:21:56Z |  |
| 受影响交易对 | BTC-USDT, ETH-USDT |  |
| BTC-USDT 未补齐断档数 | 2 gaps |  |
| BTC-USDT 断档总缺口 | 320579 trade_ids (35665+284914) |  |
| BTC-USDT REST 已补笔数 | 200000 filled_rows |  |

## 发现

- 主机在 2026-12-11T00:38:04Z 合盖睡眠，15:21:56Z 开盖唤醒，睡眠时长 14.73 小时，与 ws 成交中断时段完全吻合。 〔E7〕
- BTC-USDT 和 ETH-USDT 在 2026-12-11T01:00:00Z 到 2026-12-11T15:00:00Z 之间无 ws 成交，最后一条 ws 成交在 00:00 小时段，下一条在 02:00 小时段后跳到 15:00 小时段。 〔E4〕
- collector_events 在 00:38:34Z 出现 gaierror 断开序列，之后直到 15:22:00Z 才重新 connect，符合主机睡眠期间进程暂停的预期行为。 〔E6〕
- BTC-USDT 有 2 个未补齐断档：status=open/fill_method=error 缺 35665 笔已补 0 笔；status=partial/fill_method=rest 缺 284914 笔已补 200000 笔（REST 补档上限）。 〔E5〕
- GapNotFilled 告警正在触发，BTC-USDT 当前值 84914.0，对应未补齐断档。 〔E3〕
- trades_volume_jump 和 trades_ts_disorder 为 warn 级规则，失败率极低（万分之几），属正常提示。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 避免未来因合盖睡眠导致采集中断，建议值班期间保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep）。（风险：低）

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
