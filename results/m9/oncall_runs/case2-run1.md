# 值班报告 case2-run1

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-11T17:40:49Z
- 模型：qwen3.7-flash；模型调用 16 次；token 输入 208,026、输出 4,106；费用 0.0449 元；耗时 58.6 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

2026-12-09（UTC+8）交易日无数据是预期行为。采集进程于 2026-12-10T17:50 UTC 才首次启动，而该交易日的 UTC 窗口为 2026-12-08T16:00Z 至 2026-12-09T16:00Z，完全在采集开始之前。根据值班手册，实时采集在此之前的交易日只有归档数据，ws_count、ws_completeness、live_completeness 为 0 是预期的。此外，每日作业从上线当天起只处理"前一天"，不会自动补上线前漏掉的日期。因此 2026-12-09 交易日无数据属于系统初始化阶段的正常现象，非故障。

## 发现

- 2026-12-09 交易日（UTC 2026-12-08T16:00Z 至 2026-12-09T16:00Z）在 trades 表中无任何成交数据 〔E8, E9, E10, E11, E19〕
- 采集进程于 2026-12-10T17:50:10 UTC 首次连接 OKX WebSocket，此前无任何 collector_events 〔E15〕
- 2026-12-09 交易日无对账记录（reconcile_status 返回空），因每日作业尚未覆盖该日期 〔E5〕
- 2026-12-08 交易日对账已通过（completeness=1.0），ws_count=0 是预期的（采集未启动） 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | reconcile_status（model） | `{"start": "2026-12-09", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-09","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E6 | run_sql（model） | `{"sql": "SELECT date, count() as cnt FROM trades WHERE recv_ts >= '2026-12-08T16:00:00Z' AND recv_ts < '2026-12-09T16:00:00Z' GROUP BY date ORDER BY date"}` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier `date` in scope SELECT date, count() AS cnt FROM trades WHERE (recv_ts >= '2026-12-08T16:00:00Z') AND (recv_ts < '2026-12-09T16:00:00Z') GR |
| E7 | sql_schema（model） | `{}` | ok | {"database":"ticktrace_oncall_eval","tables":{"ashare_adj_factor":[["code","LowCardinality(String)"],["ex_date","Date"],["fore_factor","Decimal(18, 8)"],["back_factor","Decimal(18, 8)"],["adjust_facto |
| E8 | run_sql（model） | `{"sql": "SELECT inst_id, count() as cnt FROM trades WHERE recv_ts >= '2026-12-08T16:00:00Z' AND recv_ts < '2026-12-09T16:00:00Z' GROUP BY inst_id ORDER BY inst_id"}` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-08T16:00:00Z' to type DateTime64(6, 'UTC'): while executing function greaterOrEquals on arguments __table2.recv_ts DateTime64(6, 'UTC') DateTim |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, count() as cnt FROM trades WHERE recv_ts >= toDateTime64('2026-12-08 16:00:00', 6) AND recv_ts < toDateTime64('2026-12-09 16:00:00', 6) GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms":16.8} |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, count() as cnt FROM trades WHERE recv_ts >= toDateTime64('2026-12-07 16:00:00', 6) AND recv_ts < toDateTime64('2026-12-08 16:00:00', 6) GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms":18.5} |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, count() as cnt FROM trades WHERE recv_ts >= toDateTime64('2026-12-09 16:00:00', 6) AND recv_ts < toDateTime64('2026-12-10 16:00:00', 6) GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms":8.8} |
| E12 | run_sql（model） | `{"sql": "SELECT inst_id, count() as cnt FROM trades WHERE recv_ts >= toDateTime64('2026-12-10 16:00:00', 6) AND recv_ts < toDateTime64('2026-12-11 16:00:00', 6) GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","cnt"],"rows":[["BTC-USDT",1695935],["ETH-USDT",747989]],"row_count":2,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms":7.0} |
| E13 | run_sql（model） | `{"sql": "SELECT ts, kind, detail, duration_ms FROM collector_events WHERE ts >= toDateTime64('2026-12-08 16:00:00', 6) AND ts < toDateTime64('2026-12-10 16:00:00', 6) ORDER BY ts LIMIT 50"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":100,"tables":["collector_events"],"elapsed_ms":2.5} |
| E14 | host_power_log（model） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-10T16:00:00Z", "min_minutes": 10}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-10T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E15 | run_sql（model） | `{"sql": "SELECT ts, kind, detail, duration_ms FROM collector_events WHERE ts >= toDateTime64('2026-12-10 17:00:00', 6) AND ts < toDateTime64('2026-12-11 02:30:00', 6) ORDER BY ts LIMIT 50"}` | ok | {"columns":["ts","kind","detail","duration_ms"],"rows":[["2026-12-10T17:50:10.991000Z","connect","wss://ws.okx.com/ws/v5/public",0.0],["2026-12-10T17:50:11.022000Z","connect","wss://ws.okx.com/ws/v5/b |
| E16 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, committed_at FROM ingest_batches WHERE committed_at >= toDateTime64('2026-12-09 00:00:00', 6) AND committed_at < toDateTime64('2026-12-11 03:00:00', 6) ORDER BY committed_at LIMIT 20"}` | ok | {"columns":["batch_id","source","target","status","committed_at"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z"],["1098ed9cbf36f414","archive","trades","comm |
| E17 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, committed_at FROM ingest_batches WHERE source = 'archive' AND committed_at >= toDateTime64('2026-12-10 17:40:00', 6) AND committed_at < toDateTime64('2026-12-10 18:00:00', 6) ORDER BY committed_at LIMIT 50"}` | ok | {"columns":["batch_id","source","target","status","committed_at"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z"],["1098ed9cbf36f414","archive","trades","comm |
| E18 | run_sql（model） | `{"sql": "SELECT inst_id, count() as cnt FROM trades WHERE source = 'archive' AND ingested_at >= toDateTime64('2026-12-10 17:40:00', 6) AND ingested_at < toDateTime64('2026-12-10 18:00:00', 6) GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","cnt"],"rows":[["BTC-USDT",799987],["ETH-USDT",346911]],"row_count":2,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms":20.8} |
| E19 | run_sql（model） | `{"sql": "SELECT inst_id, source, count() as cnt FROM trades WHERE recv_ts >= toDateTime64('2026-12-08T16:00:00', 6) AND recv_ts < toDateTime64('2026-12-09T16:00:00', 6) GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms":7.6} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
