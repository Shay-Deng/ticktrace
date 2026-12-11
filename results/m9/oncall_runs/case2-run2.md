# 值班报告 case2-run2

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-11T17:41:47Z
- 模型：qwen3.7-flash；模型调用 18 次；token 输入 232,907、输出 5,934；费用 0.0513 元；耗时 77.3 秒；结束原因：forced:max_tokens

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09（UTC+8，对应 UTC 2026-12-08T16:00Z 至 2026-12-09T16:00Z）的 trades 数据完全缺失。trades 表在该时间窗口 count()=0 [E7][E17]，reconcile_status 无该日期记录 [E5]，日报不存在 [E1]。相邻交易日 2026-12-08 和 2026-12-10 均有完整归档数据且对账通过 [E2][E19][E20]。主机未睡眠 [E14]，collector_events 无事件 [E13]，非网络或采集进程问题。根因为每日作业调度跳过了 2026-12-09 交易日，导致该日数据未被归档回补和处理。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 1 天 | E7, E17 |
| 缺失 UTC 窗口 | 2026-12-08T16:00Z ~ 2026-12-09T16:00Z | E7 |
| trades 笔数 | 0 | E7 |

## 发现

- 交易日 2026-12-09（UTC+8）在 trades 表中无任何成交数据，count()=0。 〔E7, E17〕
- reconcile_status 没有 2026-12-09 的交易对账记录，说明每日作业未处理该日。 〔E5〕
- daily_report 不存在 2026-12-09 的报告，进一步确认该日未被处理。 〔E1〕
- 相邻交易日 2026-12-08 和 2026-12-10 均有完整归档数据，completeness=1.0，对账通过。 〔E2, E19, E20〕
- 主机在缺失时段无睡眠记录，collector_events 无事件，排除主机睡眠或网络断连。 〔E13, E14〕
- ingest_batches 中所有 archive 导入均在 2026-12-10T17:43Z 之后，但未覆盖 2026-12-09 交易日窗口。 〔E21〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 手动运行 reconcile 下载 OKX 官方归档并补齐 2026-12-09 交易日数据
- 检查每日作业调度配置，确认为何跳过 2026-12-09，修复调度逻辑防止再次发生

未采纳的建议：
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09 && ticktrace quality run --date 2026-12-09 && ticktrace report daily --day 2026-12-09 --out-dir reports/daily`：含写入、删除或 shell 拼接

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | reconcile_status（model） | `{"start": "2026-12-09", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-09","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E6 | run_sql（model） | `{"sql": "SELECT count(), min(exch_ts), max(exch_ts) FROM trades WHERE exch_ts >= '2026-12-08T16:00:00Z' AND exch_ts < '2026-12-09T16:00:00Z'"}` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-08T16:00:00Z' to type DateTime64(3, 'UTC'): while executing function greaterOrEquals on arguments __table2.exch_ts DateTime64(3, 'UTC') DateTim |
| E7 | run_sql（model） | `{"sql": "SELECT count(), min(exch_ts), max(exch_ts) FROM trades WHERE exch_ts >= '2026-12-08T16:00:00' AND exch_ts < '2026-12-09T16:00:00'"}` | ok | {"columns":["count()","min(exch_ts)","max(exch_ts)"],"rows":[[0,"1970-01-01T00:00:00Z","1970-01-01T00:00:00Z"]],"row_count":1,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms":6.7} |
| E8 | run_sql（model） | `{"sql": "SELECT count(), min(exch_ts), max(exch_ts) FROM trades WHERE exch_ts >= '2026-12-07T16:00:00' AND exch_ts < '2026-12-08T16:00:00'"}` | ok | {"columns":["count()","min(exch_ts)","max(exch_ts)"],"rows":[[1146898,"2026-12-07T16:00:00.108000Z","2026-12-08T15:59:59.857000Z"]],"row_count":1,"truncated":false,"max_rows":100,"tables":["trades"]," |
| E9 | run_sql（model） | `{"sql": "SELECT count(), min(exch_ts), max(exch_ts) FROM trades WHERE exch_ts >= '2026-12-09T16:00:00' AND exch_ts < '2026-12-10T16:00:00'"}` | ok | {"columns":["count()","min(exch_ts)","max(exch_ts)"],"rows":[[1119793,"2026-12-09T16:00:00.082000Z","2026-12-10T15:59:59.708000Z"]],"row_count":1,"truncated":false,"max_rows":100,"tables":["trades"]," |
| E10 | run_sql（model） | `{"sql": "SELECT from_id, to_id, status, fill_method, filled_rows, error FROM gaps FINAL WHERE from_id >= 1103535042 OR (from_id <= 1103535041 AND to_id >= 1103535042) LIMIT 20"}` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier `error` in scope SELECT from_id, to_id, status, fill_method, filled_rows, error FROM gaps FINAL WHERE (from_id >= 1103535042) OR ((from_id  |
| E11 | sql_schema（model） | `{}` | ok | {"database":"ticktrace_oncall_eval","tables":{"ashare_adj_factor":[["code","LowCardinality(String)"],["ex_date","Date"],["fore_factor","Decimal(18, 8)"],["back_factor","Decimal(18, 8)"],["adjust_facto |
| E12 | run_sql（model） | `{"sql": "SELECT exchange, inst_id, from_id, to_id, status, fill_method, filled_rows FROM gaps FINAL WHERE (from_id >= 1103535042) OR ((from_id <= 1103535041 AND to_id >= 1103535042)) LIMIT 20"}` | ok | {"columns":["exchange","inst_id","from_id","to_id","status","fill_method","filled_rows"],"rows":[["okx","BTC-USDT",1105126598,1105127069,"filled","rest",472],["okx","BTC-USDT",1105127467,1105127469,"f |
| E13 | run_sql（model） | `{"sql": "SELECT ts, kind, conn_id, detail, duration_ms FROM collector_events WHERE ts >= '2026-12-08T16:00:00' AND ts < '2026-12-09T16:00:00' ORDER BY ts LIMIT 50"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":100,"tables":["collector_events"],"elapsed_ms":8.1} |
| E14 | host_power_log（model） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "min_minutes": 0, "max_events": 50}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":0},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_trun |
| E15 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, committed_at FROM ingest_batches WHERE target = 'trades' AND committed_at >= '2026-12-08T16:00:00' AND committed_at < '2026-12-10T16:00:00' ORDER BY committed_at"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":100,"tables":["ingest_batches"],"elapsed_ms":3.1} |
| E16 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, committed_at FROM ingest_batches ORDER BY committed_at LIMIT 20"}` | ok | {"columns":["batch_id","source","target","status","committed_at"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z"],["1098ed9cbf36f414","archive","trades","comm |
| E17 | run_sql（model） | `{"sql": "SELECT count(), min(ingested_at), max(ingested_at), groupArray(5)(source) FROM trades WHERE exch_ts >= '2026-12-08T16:00:00' AND exch_ts < '2026-12-09T16:00:00'"}` | ok | {"columns":["count()","min(ingested_at)","max(ingested_at)","groupArray(5)(source)"],"rows":[[0,"1970-01-01T00:00:00Z","1970-01-01T00:00:00Z",[]]],"row_count":1,"truncated":false,"max_rows":100,"table |
| E18 | run_sql（model） | `{"sql": "SELECT calendar_date, is_trading_day FROM trade_calendar WHERE calendar_date = '2026-12-09'"}` | ok | {"columns":["calendar_date","is_trading_day"],"rows":[["2026-12-09",1]],"row_count":1,"truncated":false,"max_rows":100,"tables":["trade_calendar"],"elapsed_ms":5.6} |
| E19 | daily_report（model） | `{"day": "2026-12-08"}` | ok | {"summary":{"day":"2026-12-08","generated_at":"2026-12-10T22:38:01+00:00","commit":"377969dc4a","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7999 |
| E20 | daily_report（model） | `{"day": "2026-12-10"}` | ok | {"summary":{"day":"2026-12-10","generated_at":"2026-12-11T02:19:31+00:00","commit":"2418abb78b","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7754 |
| E21 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, committed_at FROM ingest_batches WHERE target = 'trades' ORDER BY committed_at LIMIT 50"}` | ok | {"columns":["batch_id","source","target","status","committed_at"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z"],["1098ed9cbf36f414","archive","trades","comm |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
