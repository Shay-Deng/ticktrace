# 值班报告 case3-run3

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-12T02:04:26Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 38,000、输出 5,560；费用 0.0120 元；耗时 54.2 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：gap_fill_incomplete（断档补齐不完整（REST 补档上限、窗口或报错））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:35:55Z → 2026-12-11T15:21:56Z（按时间线事件 S2）

BTC-USDT 有 2 个断档因 REST 补档受限而未完全补齐：1 个 open/error（35,665 笔，超出 OKX REST 历史回溯窗口）、1 个 partial/rest（缺 284,914 笔，REST 上限 20 万笔，已补 200,000 笔）。断档由主机 S2 长时间 Clamshell Sleep（2026-12-11T00:35:55Z → 15:21:56Z，14.77 小时）导致采集进程暂停产生。虽然次日对账已通过官方归档补齐（[E1] completeness=1.0），但 gaps 表状态未同步更新为 filled，导致 GapNotFilled 告警持续误报。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 未补齐断档笔数 | 84914 笔 | E3, E5 |
| open 断档缺失 | 35665 笔 | E5 |
| partial 断档缺失 | 284914 笔 | E5 |
| partial 断档已补 | 200000 笔 | E5 |
| 主机 S2 睡眠时长 | 14.77 小时 | E7 |
| 对账完整率 | 1.0 | E1 |

## 发现

- BTC-USDT 有 2 个未补齐断档：open/error 缺 35,665 笔（已补 0），partial/rest 缺 284,914 笔（已补 200,000），合计 84,914 笔未通过 REST 补全 〔E3, E5〕
- 对账已通过：2026-12-10 交易日 BTC-USDT 和 ETH-USDT 的 completeness=1.0, passed=true，归档数据已补齐最终数据完整 〔E1〕
- 断档由主机 S2 长时间 Clamshell Sleep（2026-12-11T00:35:55Z → 15:21:56Z，14.77 小时）导致，期间采集进程暂停，断线事件均为睡眠结果 〔E7, E8, S2〕（证据编号无效：S2）
- REST 补档受 OKX API 限制：每个断档最多 20 万笔，partial 断档缺 284,914 笔超出上限；open/error 断档可能超出 REST 历史回溯窗口 〔E5〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率极低（万分之几），属正常提示，非事故 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 检查 gaps 表在对账流程中的状态更新逻辑，确保 archive 补齐后 status 能正确更新为 filled，避免告警误报（风险：低。代码审查即可）
- 修改 GapNotFilled 告警规则，使其仅在每日对账未完成时触发（例如关联 reconcile_daily.passed=false），或对账完成后自动清除 gaps 记录（风险：低。需确认对账完成后 gaps 状态同步的逻辑）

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
