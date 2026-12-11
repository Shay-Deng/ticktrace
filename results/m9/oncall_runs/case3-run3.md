# 值班报告 case3-run3

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T18:43:39Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 26,463、输出 3,048；费用 0.0077 元；耗时 32.1 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

主机于 2026-12-11T00:38:04Z 合盖睡眠（Clamshell Sleep），持续 14.73 小时至 2026-12-11T15:21:56Z 开盖唤醒。睡眠期间采集进程暂停，WebSocket 连接断开，产生两个断档：一个因补档出错（fill_method=error, open 状态，缺 35665 笔），另一个 REST 补档达 200,000 笔上限后仍缺 84,914 笔（partial 状态）。告警 GapNotFilled 因这两个断档未完全补齐而触发。次日对账将用官方归档兜底补齐所有缺失。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 中断时长 | 14.73 小时 |  |
| 未补齐断档数 | 2 个 |  |
| open/error 断档缺失笔数 | 35665 笔 |  |
| partial/rest 断档剩余缺失笔数 | 84914 笔 |  |

## 发现

- 主机在 2026-12-11T00:38:04Z 进入 Clamshell Sleep，直到 2026-12-11T15:21:56Z 才开盖唤醒，持续 14.73 小时。睡眠期间采集进程被挂起，不采集数据、不记录断线事件。 〔E7〕
- collector_events 显示 gaierror 断开发生在 2026-12-11T00:38:34Z（入睡后不久），之后无 recovered 事件，直到 2026-12-11T15:22:00Z 主机唤醒后才重连。 〔E6〕
- BTC-USDT 有两个未补齐断档：一个 status=open, fill_method=error，缺 35665 笔已补 0 笔；另一个 status=partial, fill_method=rest，缺 284914 笔已补 200000 笔（REST 上限 200,000 笔）。告警值 84914 = 284914 - 200000。 〔E5, E3〕
- 实时成交数据显示 BTC-USDT 和 ETH-USDT 在 2026-12-11T01:00:00Z 到 2026-12-11T15:00:00Z 之间完全没有 ws 成交，与主机睡眠时段吻合。 〔E4〕
- 2026-12-10 交易日对账已通过（completeness=1.0），说明归档兜底机制正常工作。2026-12-11 交易日对账尚未执行。 〔E1〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程再次被挂起导致断档。（风险：低，需人工确认系统设置）
- 等每日作业在 UTC+8 10:00（即 2026-12-11T02:00:00Z）运行后，通过 reconcile_status 确认 2026-12-11 交易日完整率为 1。如仍有缺口，手动执行 ticktrace reconcile --inst BTC-USDT --start 2026-12-11 下载归档补齐。（风险：低，标准对账流程）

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
