# 值班报告 case1-run3

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T21:15:41Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 26,609、输出 2,806；费用 0.0076 元；耗时 29.0 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

主机合盖睡眠（Clamshell Sleep）导致 BTC-USDT 和 ETH-USDT 实时采集中断约 14.73 小时（2026-12-11T00:38:04Z 至 2026-12-11T15:21:56Z）。主机睡眠期间采集进程暂停，无 ws 成交。BTC-USDT 有 2 个断档未完全补齐（1 个 open/error 缺 35665 笔，1 个 partial/rest 缺 84914 笔），GapNotFilled 告警触发。12-10 交易日对账已通过（completeness=1.0），12-11 交易日尚未处理。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 中断时长 | 14.73 小时 | E7 |
| 中断起始 | 2026-12-11T00:38:04Z | E7 |
| 中断结束 | 2026-12-11T15:21:56Z | E7 |
| BTC-USDT open 断档缺失笔数 | 35665 笔 | E5 |
| BTC-USDT partial 断档剩余缺失笔数 | 84914 笔 | E5 |
| 受影响交易对 | BTC-USDT, ETH-USDT | E4 |

## 发现

- 主机合盖睡眠导致采集进程暂停，实时采集中断 〔E7, E4〕
- collector_events 在睡眠期间无事件，证实进程未运行 〔E6〕
- BTC-USDT 有 2 个断档未完全补齐，REST 补档受限 〔E5〕
- GapNotFilled 告警因断档未补齐而触发 〔E3〕
- 12-10 交易日对账已通过，数据完整 〔E1〕
- 质量规则 warn 级失败率低，属正常提示 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 保持主机接电源并关闭合盖睡眠，避免后续采集中断
- 等待 12-11 交易日每日作业运行后，对账会用归档补齐断档；如需提前处理可执行 ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-11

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
