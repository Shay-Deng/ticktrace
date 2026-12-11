# 值班报告 case3-run2

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T21:34:02Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 26,951、输出 3,179；费用 0.0079 元；耗时 30.5 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

GapNotFilled 告警触发是因为主机合盖睡眠（Clamshell Sleep）从 2026-12-11T00:38:04Z 持续到 2026-12-11T15:21:56Z（14.73 小时），采集进程暂停导致 BTC-USDT 产生两个未补齐断档：一个 open/error（35665 笔，补档出错）、一个 partial/rest（284914 笔，REST 补档达 20 万笔上限，剩余 84914 笔未补）。告警值 84914.0 即为 partial 断档剩余未补笔数。这些断档将在次日每日对账时用官方归档补齐，数据不会丢失。建议保持接电源并关闭合盖睡眠以避免此类中断。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 主机睡眠时长 | 14.73 小时 |  |
| 主机睡眠起止 | 2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z |  |
| open/error 断档缺失笔数 | 35665 笔 |  |
| partial/rest 断档总缺失笔数 | 284914 笔 |  |
| partial/rest 断档已补笔数 | 200000 笔 |  |
| partial/rest 断档剩余未补笔数（告警值） | 84914 笔 |  |

## 发现

- 主机在 2026-12-11T00:38:04Z 到 2026-12-11T15:21:56Z 期间合盖睡眠 14.73 小时，采集进程在此期间暂停运行，无成交采集。 〔E7〕
- BTC-USDT 有两个未补齐断档：open/error 缺 35665 笔（补档出错），partial/rest 缺 284914 笔（已补 200000 笔，剩余 84914 笔）。告警值 84914.0 对应 partial 断档剩余笔数。 〔E5, E3〕
- collector_events 显示睡眠前有成串 gaierror/TimeoutError 网络异常，睡眠结束后立即 reconnect/recovered。 〔E6〕
- 2026-12-10 交易日对账已通过（completeness=1.0），2026-12-11 日期的对账尚未运行（当前刚到窗口结束）。 〔E1〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率极低（万分之几），属正常提示。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程因主机睡眠而暂停。可在 macOS 系统设置中关闭 '自动关闭显示器' 和 '启用合盖睡眠'，或使用第三方工具如 Amphetamine 禁止睡眠。（风险：低，仅涉及电源管理设置调整）
- 检查 open/error 断档（35665 笔）补档出错的原因，可能是 REST API 返回错误或时间窗口超出可查询范围。可通过 ticktrace gaps inspect 查看具体错误信息。（风险：低，仅排查操作）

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
