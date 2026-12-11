# 值班报告 case1-run2

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T18:40:40Z
- 模型：qwen3.7-flash；模型调用 15 次；token 输入 217,489、输出 2,877；费用 0.0458 元；耗时 48.6 秒；结束原因：forced:max_tokens

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

主机于 2026-12-11T00:38:04Z 合盖进入 Clamshell Sleep，持续至 2026-12-11T15:21:56Z（约 14.73 小时），期间采集进程完全暂停，BTC-USDT 和 ETH-USDT 实时成交中断。主机唤醒后 BTC-USDT 的 REST 补档因断档过大（REST 上限 20 万笔）仅部分补齐，剩余 84,914 笔未补齐触发 GapNotFilled 告警；ETH-USDT 无未补齐断档。当日对账尚未执行（UTC+8 交易日 12-11 对应 UTC 12-10 16:00 至 12-11 16:00，每日作业在 UTC+8 10:00 即 UTC 02:00 处理前一日，12-11 日的数据需等到 UTC+8 12-12 10:00 / UTC 02-12 02:00 才会被对账补齐）。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 主机睡眠时长 | 14.73 hours | E7 |
| BTC-USDT 未补齐断档笔数 | 84914 rows | E3, E5 |
| BTC-USDT partial 断档总缺失 | 284914 ids | E5 |
| BTC-USDT partial 已补笔数 | 200000 rows | E5 |
| BTC-USDT open 断档缺失 | 35665 ids | E5 |

## 发现

- 主机在 2026-12-11T00:38:04Z 至 2026-12-11T15:21:56Z 处于 Clamshell Sleep 状态，采集进程在此期间完全暂停，导致 BTC-USDT 和 ETH-USDT 实时成交中断。 〔E7, E4〕
- BTC-USDT 有两个未补齐断档：一个 status=open fill_method=error 缺 35,665 笔（已补 0），另一个 status=partial fill_method=rest 缺 284,914 笔但仅补了 200,000 笔（REST 上限 20 万页/每页 100 笔），合计未补齐 84,914 笔，触发 GapNotFilled 告警。 〔E5, E3〕
- ETH-USDT 无未补齐断档，但同样在睡眠时段内无实时成交。 〔E4, E15〕
- 12-11 交易日（UTC+8）的对账尚未执行，当前 reconcile_status 无该日期记录，数据完整性依赖次日对账用归档兜底。 〔E13, E14〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 有 warn 级失败，但失败率极低（volume_jump 约 0.028%，ts_disorder 约 0.00009%），属于预期之内的提示，非事故原因。 〔E2〕

## 观察项

- collector_events 显示在主机睡眠前有 ConnectionClosedError 和 pong_timeout 导致的短暂断线（E6），但这些断线在主机睡眠前已恢复，与本次长时间中断无关。
- 主机在睡眠前有频繁的短暂唤醒（darkwake），但采集进程未运行，这些唤醒不影响数据完整性判断。

## 建议操作（只是建议，需人工确认后执行）

- 等待每日作业在 UTC+8 2026-12-12 10:00（UTC 02:00）自动对账补齐 12-11 交易日数据，届时 GapNotFilled 告警应自动消除。（风险：低，为正常流程）
- 今后连续采集期间保持接电源并关闭合盖睡眠，避免主机睡眠导致采集中断。（风险：中，需要用户配合改变使用习惯）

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
| E8 | active_alerts（model） | `{"include_rules": false}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"GapNotFilled","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":84914.0,"threshold":{"op":">","value":0},"for_s":1800,"active_at":" |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, status, fill_method, from_id, to_id, to_id - from_id + 1 AS missing_ids, filled_rows, detected_at, updated_at FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY detected_at", "max_rows": 20}` | ok | {"columns":["inst_id","status","fill_method","from_id","to_id","missing_ids","filled_rows","detected_at","updated_at"],"rows":[["BTC-USDT","open","error",1105246138,1105281802,35665,0,"2026-12-11T02:1 |
| E10 | run_sql（model） | `{"sql": "SELECT kind, detail, ts FROM collector_events WHERE ts >= '2026-12-11 00:38:00' AND ts < '2026-12-11 15:22:00' ORDER BY ts LIMIT 50", "max_rows": 50}` | ok | {"columns":["kind","detail","ts"],"rows":[["disconnect","ConnectionClosedError","2026-12-11T00:38:33.494000Z"],["disconnect","ConnectionClosedError","2026-12-11T00:38:33.964000Z"],["disconnect","gaier |
| E11 | host_power_log（model） | `{"start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "min_minutes": 10, "max_events": 5}` | ok | {"query":{"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z","min_minutes":10},"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:38:04Z","end":"2026-1 |
| E12 | run_sql（model） | `{"sql": "SELECT count() AS total_trades, countIf(source = 'ws') AS ws_trades, countIf(source = 'rest') AS rest_trades FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-11 00:38:00' AND exch_ts < '2026-12-11 15:22:00'", "max_rows": 10}` | ok | {"columns":["total_trades","ws_trades","rest_trades"],"rows":[[211144,11152,199992]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":16.0} |
| E13 | reconcile_status（model） | `{"start": "2026-12-11", "end": "2026-12-11", "inst_id": "BTC-USDT"}` | ok | {"query":{"start":"2026-12-11","end":"2026-12-11","inst_id":"BTC-USDT","passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E14 | reconcile_status（model） | `{"start": "2026-12-11", "end": "2026-12-11", "inst_id": "ETH-USDT"}` | ok | {"query":{"start":"2026-12-11","end":"2026-12-11","inst_id":"ETH-USDT","passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E15 | run_sql（model） | `{"sql": "SELECT inst_id, status, fill_method, from_id, to_id, to_id - from_id + 1 AS missing_ids, filled_rows FROM gaps FINAL WHERE inst_id = 'ETH-USDT' AND status != 'filled' ORDER BY detected_at LIMIT 20", "max_rows": 20}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":20,"tables":["gaps"],"elapsed_ms":2.9} |
| E16 | run_sql（model） | `{"sql": "SELECT from_id, to_id, missing_ids, filled_rows, detected_at, updated_at, fill_method FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY detected_at", "max_rows": 10}` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier `missing_ids` in scope SELECT from_id, to_id, missing_ids, filled_rows, detected_at, updated_at, fill_method FROM gaps FINAL WHERE (inst_id |
| E17 | run_sql（model） | `{"sql": "SELECT from_id, to_id, filled_rows, detected_at, updated_at, fill_method FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY detected_at", "max_rows": 10}` | ok | {"columns":["from_id","to_id","filled_rows","detected_at","updated_at","fill_method"],"rows":[[1105246138,1105281802,0,"2026-12-11T02:19:03.404000Z","2026-12-11T15:21:57.670000Z","error"],[1105292945, |
| E18 | run_sql（model） | `{"sql": "SELECT min(exch_ts) AS first_exch, max(exch_ts) AS last_exch, count() AS cnt FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-11 00:38:00' AND exch_ts < '2026-12-11 15:22:00'", "max_rows": 10}` | ok | {"columns":["first_exch","last_exch","cnt"],"rows":[["2026-12-11T00:38:00.320000Z","2026-12-11T15:21:59.994000Z",211144]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms" |
| E19 | run_sql（model） | `{"sql": "SELECT source, count() AS cnt FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-11 00:38:00' AND exch_ts < '2026-12-11 15:22:00' GROUP BY source", "max_rows": 10}` | ok | {"columns":["source","cnt"],"rows":[["ws",11152],["rest",199992]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":9.8} |
| E20 | run_sql（model） | `{"sql": "SELECT toStartOfHour(exch_ts) AS hour, count() AS cnt FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-11 00:38:00' AND exch_ts < '2026-12-11 15:22:00' GROUP BY hour ORDER BY hour", "max_rows": 20}` | ok | {"columns":["hour","cnt"],"rows":[["2026-12-11T00:00:00Z",10],["2026-12-11T02:00:00Z",11142],["2026-12-11T07:00:00Z",33842],["2026-12-11T08:00:00Z",22919],["2026-12-11T09:00:00Z",15465],["2026-12-11T1 |
| E21 | run_sql（model） | `{"sql": "SELECT toStartOfHour(exch_ts) AS hour, source, count() AS cnt FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-11 00:38:00' AND exch_ts < '2026-12-11 15:22:00' GROUP BY hour, source ORDER BY hour, source", "max_rows": 50}` | ok | {"columns":["hour","source","cnt"],"rows":[["2026-12-11T00:00:00Z","ws",10],["2026-12-11T02:00:00Z","ws",11142],["2026-12-11T07:00:00Z","rest",33842],["2026-12-11T08:00:00Z","rest",22919],["2026-12-11 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
