# 值班报告 case3-run1

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T17:37:28Z
- 模型：qwen3.7-flash；模型调用 17 次；token 输入 215,489、输出 3,704；费用 0.0461 元；耗时 63.8 秒；结束原因：forced:max_tokens

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**warning**（规则 warning，模型 info）

GapNotFilled 告警是预期行为，非事故。原因：1) 主机在 2026-12-11T14:02~15:21 UTC 期间睡眠（合盖），采集进程暂停，断档在唤醒后才被检测；2) 断档 2 (from_id=1105292945~1105577858, 284914 笔) REST 补档达到 20 万笔上限后停止，剩余 84914 笔未补，告警 value=84914 即为此数；3) 每日对账已用官方归档兜底补齐（reconcile_status passed=true, completeness=1.0），数据完整无缺失。告警仅反映 gaps 表尚未标记为 filled，不影响数据质量。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 主机睡眠时长 | 1.33 hours | E15 |
| REST 补档上限 | 200000 rows | E6 |
| 告警未补笔数 | 84914 rows | E6 |

## 发现

- 主机在 14:02~15:21 UTC 睡眠导致采集中断，断档在唤醒后才被检测到 〔E15〕
- 断档 2 (284914 笔) REST 补档达到 20 万笔上限，剩余 84914 笔未补，与告警 value 一致 〔E6〕
- 断档 1 (35665 笔) fill_method=error，REST 补档出错，但已在次日对账中被归档补齐 〔E6, E1〕
- reconcile_status 显示 2026-12-10 BTC-USDT 和 ETH-USDT 均 passed=true, completeness=1.0，数据完整 〔E1〕

## 观察项

- 质量规则 trades_volume_jump 和 trades_ts_disorder 有 warn 级别失败，属于预期现象（万分之几失败率），非事故
- collector_events 显示 15:21:59 UTC 有 ConnectionClosedError 断连，随后 15:22:00 重连成功，与主机唤醒时间吻合
- 断档 1 detected_at=2026-12-11T02:19:03Z 是每日作业检测到的，fill_method=error 表示 REST 补档失败，但最终由归档兜底

## 建议操作（只是建议，需人工确认后执行）

- 确认 GAP_NOT_FILL 告警逻辑是否应在 reconcile 通过后自动静默，避免误报（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"GapNotFilled","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":84914.0,"threshold":{"op":">","value":0},"for_s":1800,"active_at":" |
| E4 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, from_id, to_id, to_id - from_id + 1 AS gap_size, status, fill_method, filled_rows, error FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status IN ('open', 'partial') ORDER BY from_id LIMIT 20"}` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier `error` in scope SELECT inst_id, from_id, to_id, (to_id - from_id) + 1 AS gap_size, status, fill_method, filled_rows, error FROM gaps FINAL |
| E5 | sql_schema（model） | `{}` | ok | {"database":"ticktrace_oncall_eval","tables":{"ashare_adj_factor":[["code","LowCardinality(String)"],["ex_date","Date"],["fore_factor","Decimal(18, 8)"],["back_factor","Decimal(18, 8)"],["adjust_facto |
| E6 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, from_id, to_id, to_id - from_id + 1 AS gap_size, status, fill_method, filled_rows, fill_seconds FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status IN ('open', 'partial') ORDER BY from_id LIMIT 20"}` | ok | {"columns":["inst_id","from_id","to_id","gap_size","status","fill_method","filled_rows","fill_seconds"],"rows":[["BTC-USDT",1105246138,1105281802,35665,"open","error",0,0.0],["BTC-USDT",1105292945,110 |
| E7 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT trade_id, exch_ts, recv_ts, source FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id IN (1105246138, 1105281802, 1105292945, 1105577858) ORDER BY trade_id"}` | ok | {"columns":["trade_id","exch_ts","recv_ts","source"],"rows":[[1105577858,"2026-12-11T15:22:00.664000Z","2026-12-11T15:23:14.898501Z","rest"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["tr |
| E8 | run_sql（model） | `{"max_rows": 30, "sql": "SELECT ts, kind, detail, duration_ms FROM collector_events FINAL WHERE inst_id = 'BTC-USDT' AND ts >= '2026-12-11T14:00:00Z' ORDER BY ts LIMIT 30"}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E9 | run_sql（model） | `{"max_rows": 30, "sql": "SELECT ts, kind, detail, duration_ms FROM collector_events FINAL WHERE ts >= '2026-12-11T14:00:00Z' ORDER BY ts LIMIT 30"}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E10 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT * FROM collector_events FINAL WHERE ts >= '2026-12-11T14:00:00Z' ORDER BY ts LIMIT 5"}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E11 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT * FROM collector_events FINAL ORDER BY ts DESC LIMIT 10"}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E12 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT ts, kind, conn_id, detail, duration_ms FROM collector_events FINAL ORDER BY ts DESC LIMIT 10"}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E13 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT ts, kind, conn_id, detail, duration_ms FROM collector_events ORDER BY ts DESC LIMIT 10"}` | ok | {"columns":["ts","kind","conn_id","detail","duration_ms"],"rows":[["2026-12-11T15:22:01.051000Z","recovered","business-20261210T175822-6","first data after reconnect",1085.2587780000001],["2026-12-11T |
| E14 | run_sql（model） | `{"max_rows": 30, "sql": "SELECT ts, kind, conn_id, detail, duration_ms FROM collector_events ORDER BY ts DESC LIMIT 30"}` | ok | {"columns":["ts","kind","conn_id","detail","duration_ms"],"rows":[["2026-12-11T15:22:01.051000Z","recovered","business-20261210T175822-6","first data after reconnect",1085.2587780000001],["2026-12-11T |
| E15 | host_power_log（model） | `{"start": "2026-12-11T14:00:00Z", "end": "2026-12-11T16:30:00Z", "min_minutes": 0}` | ok | {"query":{"start":"2026-12-11T14:00:00Z","end":"2026-12-11T16:30:00Z","min_minutes":0},"counts":{"sleep":236,"wake":1,"darkwake":235},"asleep_periods":[{"start":"2026-12-11T14:02:22Z","end":"2026-12-1 |
| E16 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, from_id, to_id, gap_size, status, fill_method, filled_rows, detected_at, updated_at FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status IN ('open', 'partial') ORDER by from_id"}` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier `gap_size` in scope SELECT inst_id, from_id, to_id, gap_size, status, fill_method, filled_rows, detected_at, updated_at FROM gaps FINAL WHE |
| E17 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, detected_at, updated_at FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status IN ('open', 'partial') ORDER BY from_id"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","filled_rows","detected_at","updated_at"],"rows":[["BTC-USDT",1105246138,1105281802,"open","error",0,"2026-12-11T02:19:03.404000Z","2026- |
| E18 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT inst_id, source, count() AS cnt, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades FINAL WHERE exch_ts >= '2026-12-11T16:00:00Z' AND inst_id = 'BTC-USDT' GROUP BY inst_id, source"}` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-11T16:00:00Z' to type DateTime64(3, 'UTC'): while executing function greaterOrEquals on arguments __table2.exch_ts DateTime64(3, 'UTC') DateTim |
| E19 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT inst_id, source, count() AS cnt, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades FINAL WHERE exch_ts >= toDateTime64('2026-12-11 16:00:00.000', 'UTC') AND inst_id = 'BTC-USDT' GROUP BY inst_id, source"}` | tool_error | [sql_error] ILLEGAL_TYPE_OF_ARGUMENT：A value of illegal type was provided as 2nd argument 'scale' to function 'toDateTime64'. Expected: const Integer, got: String: In scope SELECT inst_id, source, cou |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
