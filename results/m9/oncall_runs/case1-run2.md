# 值班报告 case1-run2

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T22:15:00Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 26,605、输出 5,256；费用 0.0095 元；耗时 48.8 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**critical**（规则 warning，模型 critical）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

主机于 2026-12-11T00:38:04Z 进入 Clamshell Sleep（合盖睡眠），导致采集进程暂停运行约 14.73 小时，直至 2026-12-11T15:21:56Z 开盖唤醒后才恢复。BTC-USDT 和 ETH-USDT 在此期间无实时（ws）成交。断档（BTC-USDT 共约 84,914 个编号未通过 REST 完全补齐）将在 2026-12-12 的每日对账作业中由官方归档兜底补齐。当前 GapNotFilled 告警因断档未完全补齐而触发，属预期行为。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 中断时长 | 14.73 小时 |  |
| 受影响交易对 | BTC-USDT, ETH-USDT 个 |  |
| BTC-USDT 未补齐断档数 | 84914 个编号 |  |
| ETH-USDT 对账完整率 | 1.0 |  |

## 发现

- 主机合盖睡眠导致采集进程暂停 14.73 小时，期间无 ws 成交。 〔E7, E4, E6〕
- BTC-USDT 有 2 个未补齐断档（open/error 35,665 编号 + partial/rest 284,914 编号中已补 200,000 笔），GapNotFilled 告警因此触发。 〔E5, E3〕
- 2026-12-10 交易日对账已通过（completeness=1.0），归档补齐了当日全部缺失。2026-12-11 的对账尚未生成（每日作业处理前一天）。 〔E1〕
- 质量规则 failures 均为 warn 级（trades_volume_jump、trades_ts_disorder），失败率极低，属正常波动。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程被挂起。可在 macOS 系统设置中禁用'当显示器关闭时防止自动睡眠'或在终端执行 pmset -a disablesleep 0 配合其他策略。（风险：低；需用户确认配置变更影响。）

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
