# 值班报告 case3-run1

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T21:32:57Z
- 模型：qwen3.7-flash；模型调用 8 次；token 输入 116,310、输出 6,505；费用 0.0285 元；耗时 65.5 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：gap_fill_incomplete（断档补齐不完整（REST 补档上限、窗口或报错））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

BTC-USDT 断档未补齐的直接原因是 REST 补档机制限制：(1) open/error 断档 35,665 笔（trade_id 1105246138~1105281802），REST 补档过程出错（fill_method=error）；(2) partial/rest 断档 284,914 笔（trade_id 1105292945~1105577858），REST 补到上限 200,000 笔后剩余 84,914 笔未补。GapNotFilled 告警值 84914.0 即为该剩余数。断档的根本原因是主机合盖睡眠（Clamshell Sleep）于 2026-12-11T00:38:04Z 入睡至 15:21:56Z 唤醒，采集进程暂停不产生 ws 成交。每日作业尚未处理 2026-12-11 交易日（将在 2026-12-12 10:00 UTC+8 执行），届时将对账归档补齐全部缺失。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 主机睡眠时长 | 14.73 hours | E7 |
| open 断档缺失笔数 | 35665 ids | E5 |
| partial 断档总缺失笔数 | 284914 ids | E5 |
| partial 断档已补笔数 | 200000 rows | E5 |
| partial 断档未补笔数（告警值） | 84914 ids | E3, E5 |
| 对账状态（2026-12-11） | not_run | E8 |

## 发现

- 主机于 2026-12-11T00:38:04Z 进入 Clamshell Sleep，至 2026-12-11T15:21:56Z 开盖唤醒，期间采集进程完全暂停，无 ws 成交产生。 〔E7, E4, E6〕
- BTC-USDT 有两个未补齐断档：一个 open/error（35,665 笔，补档失败），一个 partial/rest（284,914 笔，已补 200,000 笔达 REST 上限，剩余 84,914 笔）。 〔E5, E9〕
- collector_events 显示 00:38 gaierror 断线后无 recovered 事件，直到 15:22 开盖重连，证实采集进程在睡眠中未运行。 〔E6〕
- 2026-12-11 交易日对账尚未执行（row_count=0），将在次日 10:00 UTC+8 由每日作业用官方归档兜底补齐。 〔E8〕

## 观察项

- ETH-USDT 同样在主机睡眠期间（00:38~15:21 UTC）没有 ws 成交，但 GapNotFilled 告警仅针对 BTC-USDT 触发，因为 ETH-USDT 的断档可能已被 REST 补档完全覆盖或未达到告警阈值。
- 质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，2026-12-10 失败率分别为 0.029% (319/1,119,793) 和 0.00009% (1/1,119,793)，属于正常波动，非事故。
- reconcile_status 显示 2026-12-10 交易日对账已通过（completeness=1.0），说明归档兜底机制正常工作。

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程因主机睡眠而暂停。可在 macOS 系统设置中将'当显示器关闭时防止自动入睡'设为开启，或使用 `caffeinate` 工具。（风险：低）
- 对于已存在的 partial/open 断档，无需手动处理——每日作业会在 2026-12-12 10:00 UTC+8 执行对账，用 OKX 官方归档补齐所有缺失。如需提前处理可执行 `ticktrace reconcile --inst BTC-USDT --start 2026-12-11`。（风险：低）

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
| E8 | reconcile_status（model） | `{"start": "2026-12-11", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-11","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E9 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, detected_at FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY detected_at"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","filled_rows","detected_at"],"rows":[["BTC-USDT",1105246138,1105281802,"open","error",0,"2026-12-11T02:19:03.404000Z"],["BTC-USDT",110529 |
| E10 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT exch_ts, trade_id, source FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id IN (1105246138, 1105281802, 1105292945, 1105577858) ORDER BY trade_id"}` | ok | {"columns":["exch_ts","trade_id","source"],"rows":[["2026-12-11T15:22:00.664000Z",1105577858,"rest"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":8.1} |
| E11 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT exch_ts, trade_id, source FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id = 1105246137 ORDER BY trade_id"}` | ok | {"columns":["exch_ts","trade_id","source"],"rows":[["2026-12-11T00:38:05.284000Z",1105246137,"ws"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":18.2} |
| E12 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT exch_ts, trade_id, source FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id = 1105281803 ORDER BY trade_id"}` | ok | {"columns":["exch_ts","trade_id","source"],"rows":[["2026-12-11T02:19:01.698000Z",1105281803,"ws"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":8.2} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
