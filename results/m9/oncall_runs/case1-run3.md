# 值班报告 case1-run3

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T18:41:28Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 26,483、输出 3,079；费用 0.0078 元；耗时 28.0 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

主机在 2026-12-11T00:38:04Z 进入 Clamshell Sleep（合盖睡眠），导致 BTC-USDT 和 ETH-USDT 实时采集中断约 14.73 小时，直至 2026-12-11T15:21:56Z 唤醒。中断期间产生两个未补齐断档（BTC-USDT：open/error 缺 35665 笔，partial/rest 缺 284914 笔已补 200000 笔）。2026-12-11 交易日对账尚未运行，断档待归档兜底补齐。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 中断时长 | 14.73 小时 | E7 |
| 主机睡眠原因 | Clamshell Sleep | E7 |
| 主机唤醒原因 | lid (开盖) | E7 |
| BTC-USDT 未补齐断档数 | 2 | E5 |
| BTC-USDT open 断档缺失笔数 | 35665 笔 | E5 |
| BTC-USDT partial 断档缺失笔数 | 284914 笔 | E5 |
| BTC-USDT partial 断档已补笔数 | 200000 笔 | E5 |

## 发现

- 主机在 2026-12-11T00:38:04Z 进入 Clamshell Sleep，直到 2026-12-11T15:21:56Z 才由 lid 唤醒，持续 14.73 小时。 〔E7〕
- BTC-USDT 和 ETH-USDT 的 ws 成交在 01:00-02:00 和 03:00-15:00 时段完全缺失，与主机睡眠时段吻合。 〔E4〕
- BTC-USDT 有两个未补齐断档：status=open/fill_method=error 缺 35665 笔，status=partial/fill_method=rest 缺 284914 笔已补 200000 笔。 〔E5〕
- GapNotFilled 告警正在触发，inst=BTC-USDT，当前值 84914.0。 〔E3〕
- 2026-12-10 交易日对账已通过（completeness=1.0），但 2026-12-11 交易日对账尚未运行。 〔E1〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 有 warn 级失败，但失败率极低（~0.028% 和 ~0.00009%），属正常提示。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 等待每日作业在 2026-12-12T02:00:00Z（UTC+8 10:00）后自动处理 2026-12-11 交易日，用归档补齐断档。如需提前处理，执行：ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-11（风险：低，归档补齐是标准流程）
- 以后避免在采集期间合盖笔记本，保持接电源并关闭合盖睡眠，防止类似中断再次发生。（风险：无风险，操作建议）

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
