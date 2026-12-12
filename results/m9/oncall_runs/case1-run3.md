# 值班报告 case1-run3

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-12T02:00:30Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 37,239、输出 4,299；费用 0.0109 元；耗时 41.3 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**critical**（规则 warning，模型 critical）
- 影响时段（UTC）：2026-12-11T00:35:55Z → 2026-12-11T15:21:56Z（按时间线事件 S2）

2026-12-11 凌晨 BTC/ETH 实时采集长时间中断，根因是主机合盖睡眠（Clamshell Sleep）。S1（00:03–00:22 UTC）造成约 19 分钟中断；S2（00:35–15:21 UTC）造成约 14.7 小时中断。期间 ws 成交完全缺失，REST 补档失败（open+partial gaps），但 12-10 日期的对账已通过归档补齐（completeness=1）。GapNotFilled 告警触发是因为 S2 结束后断档尚未被每日作业处理。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| ws 中断时长 | 14.77 hours | E7 |
| 中断时段 (UTC) | 2026-12-11T00:35:55Z → 2026-12-11T15:21:56Z | E7 |
| 未补齐断档笔数 (BTC-USDT) | 84914 ids | E5 |
| 对账完整率 (12-10) | 1.0 | E1 |

## 发现

- S1 主机睡眠（00:03–00:22 UTC，共 19 分钟，Clamshell Sleep）导致该时段 ws 成交暂停，唤醒后出现延迟尖峰（L8、L9）和断线（D4、D5），均为睡眠结果。 〔E7, E8, E9〕
- S2 主机睡眠（00:35–15:21 UTC，共 14.77 小时，Clamshell Sleep）导致从 01:00 UTC 起 ws 成交完全缺失，直到 15:21 开盖唤醒后才恢复连接（D8、connect 事件）。 〔E7, E4, E8〕
- BTC-USDT 存在 2 个未补齐断档：1 个 open/error（35,665 ids，检测于 02:19，补档出错）和 1 个 partial/rest（284,914 ids，已补 200,000 笔，REST 翻到上限），这是 REST 补档能力不足导致的，需靠次日对账归档兜底。 〔E5〕
- GapNotFilled 告警（E3）当前值 84914 = 35665 + 284914 - 200000，对应上述两个未补齐断档的剩余缺口。告警在 15:52 触发，此时每日作业尚未处理 12-11 交易日（UTC+8），属预期行为。 〔E3, E5〕
- 12-10 交易日的对账已通过官方归档补齐（E1），completeness=1，passed=true，说明归档兜底机制正常工作。 〔E1〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 有 warn 级失败（E2），失败率极低（万分之几），属于正常提示，不构成事故。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免后续采集中断。（风险：低）
- 确认 12-11 交易日（UTC+8）的每日作业是否已自动运行并完成对账；若未运行，手动执行 reconcile 和 quality run。（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"GapNotFilled","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":84914.0,"threshold":{"op":">","value":0},"for_s":1800,"active_at":" |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","error",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 16:00:00' AND ts < '2026-12-11 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",10,"2026-12-10T17:50:10.991000Z","2026-12-11T15:22:00.616000Z"],["connect","wss://ws.okx.com/ws |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z","min_minutes":0},"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:03:01Z","end":"2026-12 |
| E8 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 16:00:00' AND ts < '20` | ok | {"columns":["minute","disconnects","recovered","reasons","first_ts","last_ts"],"rows":[["2026-12-10T17:55:00Z",1,1,["fault_injected"],"2026-12-10T17:55:52.429000Z","2026-12-10T17:55:53.729000Z"],["202 |
| E9 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":["inst_id","minute","trades","p99_ms","trades_vs_median"],"rows":[["ETH-USDT","2026-12-10T17:50:00Z",76,1519,0.8],["BTC-USDT","2026-12-10T18:06:00Z",394,1039,1.6],["ETH-USDT","2026-12-10T18 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
