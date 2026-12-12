# 值班报告 case3-run1

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-12T03:53:15Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 27,037、输出 5,391；费用 0.0097 元；耗时 53.3 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

BTC-USDT 因主机合盖睡眠（Clamshell Sleep）导致实时采集中断约 14.73 小时（2026-12-11T00:38:04Z → 15:21:56Z），产生两个未补齐断档：一个 open/error（35665 笔，进程暂停时补档失败），一个 partial/rest（284914 笔缺，REST 补档达 20 万笔上限后剩余 84914 笔）。GapNotFilled 告警因此触发（值 84914.0）。断档将在次日（2026-12-12 UTC+8）每日对账时用官方归档兜底补齐，当前完整率尚未恢复至 1.0，属 incident。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 主机睡眠时长 | 14.73 小时 |  |
| 睡眠起止 | 2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z |  |
| 未补齐断档笔数 | 84914 笔 |  |
| REST 补档上限 | 200000 笔/断档 |  |
| 告警值 | 84914.0 笔 |  |

## 发现

- 主机在 2026-12-11T00:38:04Z 合盖进入 Clamshell Sleep，至 15:21:56Z 开盖唤醒，时长 14.73 小时，期间采集进程完全暂停。 〔E7〕
- BTC-USDT 有两个未补齐断档：open/error（35665 笔，检测到于 02:19:03Z，进程睡眠无法补档）和 partial/rest（284914 笔缺，已补 200000 笔达 REST 上限），合计未补 84914 笔，与告警值一致。 〔E5, E3〕
- 实时成交在 00:38 后中断，15:22 恢复，与主机睡眠时段吻合；ETH-USDT 同样中断。 〔E4, E6, E7〕
- 2026-12-10 交易日对账已通过（completeness=1.0），归档数据完整，但当日断档尚未被处理。 〔E1〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率极低，属正常提示。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程因主机睡眠而中断。可在 macOS 系统设置中关闭 '使用显示器作为非活动时的屏幕' 或将 '防止自动进入睡眠' 设为始终。（风险：低）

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
