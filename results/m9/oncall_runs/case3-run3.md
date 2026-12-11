# 值班报告 case3-run3

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T17:39:25Z
- 模型：qwen3.7-flash；模型调用 15 次；token 输入 192,620、输出 6,229；费用 0.0435 元；耗时 82.0 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**warning**（规则 warning，模型 info）

GapNotFilled 告警触发是因为 BTC-USDT 存在未标记为 filled 的断档（partial 和 open/error 状态），根因是主机在 2026-12-11T14:02:22Z 至 15:21:56Z 期间进入 Maintenance Sleep（合盖睡眠），导致采集进程暂停。REST 补档受 20 万笔上限影响仅部分补齐（partial 断档剩 84914 笔），另一断档补档过程出错（open/error）。每日对账尚未运行（预计 2026-12-12 10:00 UTC+8），因此断档暂未通过归档兜底补齐。此为预期行为，对账运行后完整性将恢复。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 断档笔数 | 84914 笔 | E3, E6 |
| 主机睡眠时长 | 1.33 小时 | E16 |
| 对账状态 | 未运行 | E15 |

## 发现

- BTC-USDT gaps 表中有两个未完全补齐的断档：partial 状态（from_id=1105292945, to_id=1105577858，剩余 84914 笔）和 open/error 状态（from_id=1105246138, to_id=1105281802，35665 笔完全缺失）。 〔E6〕
- 主机在 2026-12-11T14:02:22Z 至 15:21:56Z 期间处于 Maintenance Sleep 状态，持续约 1.33 小时，与断档检测时间和 collector_events 中的 disconnect/recovered 事件吻合。 〔E12, E16〕
- REST 补档对 partial 断档补了 200000 笔（达到上限），对 open/error 断档补档过程出错。 〔E6〕
- 2026-12-11 UTC+8 交易日的 reconcile_status 尚未生成（row_count=0），因为每日对账在 10:00 UTC+8 运行，当前时刻为 00:00 UTC+8，未到运行时间。 〔E15〕
- 告警 value=84914 对应 partial 断档的剩余笔数（284914 - 200000 = 84914）。 〔E3, E6〕

## 观察项

- trades_volume_jump 和 trades_ts_disorder 质量规则有 warn 级别失败，属于预期之内的轻微问题（手册说明每天有万分之几的失败是正常的）。
- ETH-USDT 的对账也已通过（completeness=1.0），无异常。
- 建议后续优化 GapNotFilled 告警逻辑，使其在对账运行后能自动清除，避免误报。

## 建议操作（只是建议，需人工确认后执行）

- 保持采集期间主机接电源并关闭合盖睡眠，避免类似断档再次发生（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"GapNotFilled","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":84914.0,"threshold":{"op":">","value":0},"for_s":1800,"active_at":" |
| E4 | run_sql（model） | `{"sql": "SELECT from_id, to_id, status, filled_rows, fill_method, error FROM gaps FINAL WHERE inst_id = 'BTC-USDT' ORDER BY from_id DESC LIMIT 20", "max_rows": 20}` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier `error` in scope SELECT from_id, to_id, status, filled_rows, fill_method, error FROM gaps FINAL WHERE inst_id = 'BTC-USDT' ORDER BY from_id |
| E5 | sql_schema（model） | `{}` | ok | {"database":"ticktrace_oncall_eval","tables":{"ashare_adj_factor":[["code","LowCardinality(String)"],["ex_date","Date"],["fore_factor","Decimal(18, 8)"],["back_factor","Decimal(18, 8)"],["adjust_facto |
| E6 | run_sql（model） | `{"sql": "SELECT from_id, to_id, status, filled_rows, fill_method, fill_seconds, updated_at FROM gaps FINAL WHERE inst_id = 'BTC-USDT' ORDER BY from_id DESC LIMIT 20", "max_rows": 20}` | ok | {"columns":["from_id","to_id","status","filled_rows","fill_method","fill_seconds","updated_at"],"rows":[[1105292945,1105577858,"partial",200000,"rest",746.466,"2026-12-11T15:35:36.115000Z"],[110524613 |
| E7 | run_sql（model） | `{"sql": "SELECT source, count() FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id BETWEEN 1105292945 AND 1105577858 GROUP BY source", "max_rows": 10}` | ok | {"columns":["source","count()"],"rows":[["rest",200000]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":8.4} |
| E8 | run_sql（model） | `{"sql": "SELECT source, count() FROM trades FINAL WHERE inst_id = 'BTC-USDT' GROUP BY source", "max_rows": 10}` | ok | {"columns":["source","count()"],"rows":[["ws",167995],["rest",206066],["archive",1575394]],"row_count":3,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":17.8} |
| E9 | run_sql（model） | `{"sql": "SELECT ts, kind, detail, duration_ms FROM collector_events FINAL WHERE inst_id = 'BTC-USDT' AND ts >= '2026-12-11T14:00:00Z' ORDER BY ts DESC LIMIT 20", "max_rows": 20}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E10 | run_sql（model） | `{"sql": "SELECT ts, kind, detail, duration_ms FROM collector_events FINAL WHERE ts >= '2026-12-11T14:00:00Z' ORDER BY ts DESC LIMIT 30", "max_rows": 30}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E11 | run_sql（model） | `{"sql": "SELECT ts, kind, detail, duration_ms FROM collector_events WHERE ts >= '2026-12-11T14:00:00Z' ORDER BY ts DESC LIMIT 30", "max_rows": 30}` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-11T14:00:00Z' to type DateTime64(3, 'UTC'): while executing function greaterOrEquals on arguments __table2.ts DateTime64(3, 'UTC') DateTime64(s |
| E12 | run_sql（model） | `{"sql": "SELECT ts, kind, detail, duration_ms FROM collector_events WHERE ts >= toDateTime64('2026-12-11 14:00:00', 3) ORDER BY ts DESC LIMIT 30", "max_rows": 30}` | ok | {"columns":["ts","kind","detail","duration_ms"],"rows":[["2026-12-11T15:22:01.051000Z","recovered","first data after reconnect",1085.2587780000001],["2026-12-11T15:22:00.987000Z","recovered","first da |
| E13 | run_sql（model） | `{"sql": "SELECT ts, kind, detail, duration_ms FROM collector_events WHERE ts >= toDateTime64('2026-12-11 15:00:00', 3) ORDER BY ts ASC LIMIT 50", "max_rows": 50}` | ok | {"columns":["ts","kind","detail","duration_ms"],"rows":[["2026-12-11T15:21:59.702000Z","disconnect","ConnectionClosedError",0.0],["2026-12-11T15:21:59.966000Z","disconnect","ConnectionClosedError",0.0 |
| E14 | run_sql（model） | `{"sql": "SELECT 'partial_range' as label, source, count() FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id BETWEEN 1105292945 AND 1105577858 GROUP BY source UNION ALL SELECT 'open_error_range', source, count() FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id BETWEEN 1105246138 AND ` | ok | {"columns":["label","source","count()"],"rows":[["partial_range","rest",200000]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":21.6} |
| E15 | reconcile_status（model） | `{"start": "2026-12-11", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-11","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E16 | host_power_log（model） | `{"start": "2026-12-11T14:00:00Z", "end": "2026-12-11T16:00:00Z"}` | ok | {"query":{"start":"2026-12-11T14:00:00Z","end":"2026-12-11T16:00:00Z","min_minutes":10},"counts":{"sleep":236,"wake":1,"darkwake":235},"asleep_periods":[{"start":"2026-12-11T14:02:22Z","end":"2026-12- |
| E17 | run_sql（model） | `{"sql": "SELECT min(exch_ts) as first_exch_ts, max(exch_ts) as last_exch_ts FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id BETWEEN 1105246138 AND 1105577858", "max_rows": 5}` | ok | {"columns":["first_exch_ts","last_exch_ts"],"rows":[["2026-12-11T02:19:01.698000Z","2026-12-11T15:22:00.664000Z"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":14.1} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
