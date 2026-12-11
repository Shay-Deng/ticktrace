# 值班报告 case1-run3

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T17:36:25Z
- 模型：qwen3.7-flash；模型调用 17 次；token 输入 226,051、输出 4,220；费用 0.0486 元；耗时 63.5 秒；结束原因：forced:max_tokens

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**critical**（规则 warning，模型 critical）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

主机合盖睡眠导致 BTC-USDT 实时采集中断约14.73小时（2026-12-11T00:38:04Z 至 2026-12-11T15:21:56Z）。ETH-USDT 同样中断但无未补齐断档。BTC-USDT 因 REST 补档上限（20万笔）导致一个 gap 剩余 84914 笔未补齐，触发 GapNotFilled 告警。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 中断时长 | 14.73 hours | E15 |
| BTC-USDT 未补齐断档笔数 | 84914 trades | E9, E10 |
| ETH-USDT 未补齐断档笔数 | 0 trades | E17 |
| 睡眠原因 | Clamshell Sleep | E15 |

## 发现

- 主机在 2026-12-11T00:38:04Z 合盖进入 Clamshell Sleep，直到 2026-12-11T15:21:56Z 开盖唤醒，期间所有进程暂停，不采集数据也不记录断线事件。 〔E15〕
- collector_events 显示 2026-12-11T00:38:33~00:38:50 有大量 gaierror disconnect，这是合盖前的最后网络断线；之后直到 15:22:00 才重新 connect，中间无任何事件记录，符合主机睡眠特征。 〔E14〕
- BTC-USDT 有一个 partial gap (1105292945-1105577858, 284914笔)，REST 补档达到上限 200000 笔后停止，剩余 84914 笔未补齐，触发 GapNotFilled 告警（active_at=2026-12-11T15:52:01Z）。 〔E9, E10, E3〕
- BTC-USDT 还有一个 open gap (1105246138-1105281802, 35665笔)，fill_method=error，也未补齐。 〔E9, E10〕
- ETH-USDT 无未补齐断档，completeness=1.0，对账通过。 〔E1, E17〕
- ws_count=0 是因为实时采集从 2026-12-10 17:50 UTC 才开始，12-10 只有归档数据是预期的；12-11 的 ws 数据从 17:50 开始到 15:59 结束，中间被主机睡眠打断。 〔E1, E6, E16〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），确保连续采集期间主机不睡眠。（风险：避免后续交易日再次出现长时间采集中断）
- 对于已触发的 GapNotFilled 告警，等待次日每日对账作业用官方归档兜底补齐；如需提前处理可执行 ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-11。（风险：归档兜底是预期行为，不会造成数据不一致）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"GapNotFilled","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":84914.0,"threshold":{"op":">","value":0},"for_s":1800,"active_at":" |
| E4 | active_alerts（model） | `{"include_rules": true}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"GapNotFilled","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":84914.0,"threshold":{"op":">","value":0},"for_s":1800,"active_at":" |
| E5 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, source, count() as cnt, min(exch_ts) as first_exch, max(exch_ts) as last_exch FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-10T16:00:00Z' GROUP BY inst_id, source ORDER BY source"}` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-10T16:00:00Z' to type DateTime64(3, 'UTC'): while executing function greaterOrEquals on arguments __table2.exch_ts DateTime64(3, 'UTC') DateTim |
| E6 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, source, count() as cnt, min(exch_ts) as first_exch, max(exch_ts) as last_exch FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-10T16:00:00' GROUP BY inst_id, source ORDER BY source"}` | ok | {"columns":["inst_id","source","cnt","first_exch","last_exch"],"rows":[["BTC-USDT","ws",167995,"2026-12-10T17:50:10.985000Z","2026-12-11T15:59:59.149000Z"],["BTC-USDT","rest",206066,"2026-12-10T17:52: |
| E7 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, from_id, to_id, to_id - from_id + 1 as gap_size, status, fill_method, filled_rows, error FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY from_id"}` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier `error` in scope SELECT inst_id, from_id, to_id, (to_id - from_id) + 1 AS gap_size, status, fill_method, filled_rows, error FROM gaps FINAL |
| E8 | sql_schema（model） | `{}` | ok | {"database":"ticktrace_oncall_eval","tables":{"ashare_adj_factor":[["code","LowCardinality(String)"],["ex_date","Date"],["fore_factor","Decimal(18, 8)"],["back_factor","Decimal(18, 8)"],["adjust_facto |
| E9 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, from_id, to_id, to_id - from_id + 1 as gap_size, status, fill_method, filled_rows FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY from_id"}` | ok | {"columns":["inst_id","from_id","to_id","gap_size","status","fill_method","filled_rows"],"rows":[["BTC-USDT",1105246138,1105281802,35665,"open","error",0],["BTC-USDT",1105292945,1105577858,284914,"par |
| E10 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, from_id, to_id, to_id - from_id + 1 as gap_size, status, fill_method, filled_rows, detected_at, updated_at FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY detected_at"}` | ok | {"columns":["inst_id","from_id","to_id","gap_size","status","fill_method","filled_rows","detected_at","updated_at"],"rows":[["BTC-USDT",1105246138,1105281802,35665,"open","error",0,"2026-12-11T02:19:0 |
| E11 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT inst_id, count() FROM trades FINAL WHERE trade_id >= 1105246138 AND trade_id <= 1105281802 GROUP BY inst_id"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":9.3} |
| E12 | run_sql（model） | `{"max_rows": 30, "sql": "SELECT ts, kind, conn_id, detail, duration_ms FROM collector_events FINAL WHERE inst_id = 'BTC-USDT' AND ts >= '2026-12-10T17:50:00' ORDER BY ts DESC LIMIT 30"}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E13 | run_sql（model） | `{"max_rows": 30, "sql": "SELECT ts, kind, conn_id, detail, duration_ms FROM collector_events FINAL WHERE ts >= '2026-12-10T17:50:00' ORDER BY ts DESC LIMIT 30"}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E14 | run_sql（model） | `{"max_rows": 30, "sql": "SELECT ts, kind, conn_id, detail, duration_ms FROM collector_events WHERE ts >= '2026-12-10T17:50:00' ORDER BY ts DESC LIMIT 30"}` | ok | {"columns":["ts","kind","conn_id","detail","duration_ms"],"rows":[["2026-12-11T15:22:01.051000Z","recovered","business-20261210T175822-6","first data after reconnect",1085.2587780000001],["2026-12-11T |
| E15 | host_power_log（model） | `{"start": "2026-12-10T17:50:00Z", "end": "2026-12-11T16:00:00Z", "min_minutes": 5, "max_events": 50}` | ok | {"query":{"start":"2026-12-10T17:50:00Z","end":"2026-12-11T16:00:00Z","min_minutes":5},"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:38:04Z","end":"2026-12 |
| E16 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, source, count() as cnt, min(exch_ts) as first_exch, max(exch_ts) as last_exch FROM trades FINAL WHERE inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10T16:00:00' GROUP BY inst_id, source ORDER BY source"}` | ok | {"columns":["inst_id","source","cnt","first_exch","last_exch"],"rows":[["ETH-USDT","ws",73431,"2026-12-10T17:50:09.689000Z","2026-12-11T15:59:59.198000Z"],["ETH-USDT","rest",169340,"2026-12-10T17:52:1 |
| E17 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, from_id, to_id, to_id - from_id + 1 as gap_size, status, fill_method, filled_rows FROM gaps FINAL WHERE inst_id = 'ETH-USDT' AND status != 'filled' ORDER BY detected_at"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["gaps"],"elapsed_ms":4.7} |
| E18 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT inst_id, min(exch_ts), max(exch_ts) FROM trades FINAL WHERE trade_id >= 1105292945 AND trade_id <= 1105577858 GROUP BY inst_id"}` | ok | {"columns":["inst_id","min(exch_ts)","max(exch_ts)"],"rows":[["BTC-USDT","2026-12-11T07:07:26.358000Z","2026-12-11T15:22:00.664000Z"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"], |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
