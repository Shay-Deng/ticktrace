# 值班报告 case3-run2

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-12T03:54:08Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 25,840、输出 4,630；费用 0.0089 元；耗时 44.8 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

主机于 2026-12-11T00:38:04Z 进入 Clamshell Sleep（合盖睡眠），持续至 2026-12-11T15:21:56Z 开盖唤醒，期间采集进程完全暂停，导致 BTC-USDT 和 ETH-USDT 实时成交中断约 14.73 小时，并产生两个未补齐断档（一个 open/error 缺 35665 编号，一个 partial/rest 缺 284914 编号仅补 200000 笔）。对账已通过：2026-12-10 交易日 BTC-USDT 和 ETH-USDT completeness=1.0、passed=true，官方归档已兜底补全数据，无最终数据缺失。但断档记录仍为 open/partial 状态，GapNotFilled 告警持续触发。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 主机睡眠时长 | 14.73 hours | E7 |
| BTC-USDT 未补齐断档数 | 2 gaps | E5 |
| BTC-USDT 断档总缺编号 | 320579 ids | E5 |
| BTC-USDT 已补笔数 | 200000 rows | E5 |
| 对账完整率 | 1.0 completeness | E1 |

## 发现

- 主机于 2026-12-11T00:38:04Z 进入 Clamshell Sleep，直到 2026-12-11T15:21:56Z 开盖唤醒，持续约 14.73 小时。睡眠期间采集进程暂停，没有 ws 成交，也没有 collector_events 记录。 〔E7〕
- BTC-USDT 有两个未补齐断档：一个 status=open、fill_method=error（缺 35665 编号，已补 0 笔），另一个 status=partial、fill_method=rest（缺 284914 编号，已补 200000 笔）。这两个断档均在主机睡眠期间检测到且未能处理。 〔E5〕
- 2026-12-10 交易日的对账结果：BTC-USDT 和 ETH-USDT 的 completeness 均为 1.0，passed=true，archive_count 与 db_count 完全一致，说明官方归档已完整补齐当日数据。 〔E1〕
- 告警 GapNotFilled 正在触发，当前值 84914.0，标签 inst=BTC-USDT，因 gaps 表中有未关闭记录而持续触发。 〔E3〕
- BTC-USDT 和 ETH-USDT 在 2026-12-11T01:00 到 2026-12-11T15:00 之间没有 ws 成交，与主机睡眠时段吻合。 〔E4〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程因主机睡眠而中断。可在 macOS 系统设置中禁用 '防止电脑自动进入睡眠' 或调整能源管理选项。（风险：低）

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
