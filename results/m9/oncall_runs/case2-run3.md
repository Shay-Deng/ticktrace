# 值班报告 case2-run3

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-11T17:43:05Z
- 模型：qwen3.7-flash；模型调用 18 次；token 输入 214,845、输出 3,415；费用 0.0457 元；耗时 56.2 秒；结束原因：forced:max_tokens

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）

交易日 2026-12-09（UTC+8，对应 UTC 2026-12-08T16:00Z 至 2026-12-09T16:00Z）的 BTC-USDT 和 ETH-USDT 行情数据完全缺失。trades 表在该时间区间内无记录，reconcile_status 中也没有该交易日的对账结果。相邻交易日 2026-12-08 和 2026-12-10 均有完整归档数据且对账通过。根据系统概况，采集进程从 2026-12-10 17:50 UTC 才开始实时采集，而每日作业只处理"前一天"，因此 2026-12-09 这个日期处于历史回补结束与每日作业开始之间的空档期，未被自动覆盖。需要手动执行 reconcile 命令补齐该日数据。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 1 天 | E7, E9 |
| BTC-USDT 缺失笔数 | 0 笔 | E7 |
| ETH-USDT 缺失笔数 | 0 笔 | E7 |
| 相邻交易日对账状态 | passed | E9 |

## 发现

- 2026-12-09（UTC+8）交易日在 trades 表中无任何成交记录，对应 UTC 2026-12-08T16:00Z 到 2026-12-09T16:00Z 区间查询返回 0 行。 〔E7, E10〕
- reconcile_status 中只有 2026-12-08 和 2026-12-10 两个交易日的对账记录，缺少 2026-12-09 的记录。 〔E9〕
- 相邻交易日 2026-12-08 和 2026-12-10 的归档对账均通过（completeness=1.0），说明数据采集和对账流程本身正常，唯独 2026-12-09 被遗漏。 〔E9〕
- 采集进程从 2026-12-10 17:50 UTC 才开始实时采集，每日作业只处理前一天，导致 2026-12-09 这个日期处于回补与日常作业之间的空档期，未被覆盖。 〔E1, E2〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 下载 OKX 官方归档并补齐 2026-12-09 交易日的缺失数据
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09` — 生成 2026-12-09 的 1 分钟 K 线数据
- `ticktrace quality run --date 2026-12-09` — 运行质量规则检查补齐后的数据
- `ticktrace report daily --day 2026-12-09 --out-dir reports/daily` — 生成 2026-12-09 的日报

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT trade_date, inst_id, COUNT(*) as cnt, SUM(CASE WHEN source='ws' THEN 1 ELSE 0 END) as ws_cnt, SUM(CASE WHEN source='rest' THEN 1 ELSE 0 END) as rest_cnt, SUM(CASE WHEN source='archive' THEN 1 ELSE 0 END) as archive_cnt FROM trades FINAL WHERE exch_ts >= '2026-12-08T16` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier `trade_date` in scope SELECT trade_date, inst_id, COUNT(*) AS cnt, SUM(multiIf(source = 'ws', 1, 0)) AS ws_cnt, SUM(multiIf(source = 'rest' |
| E6 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, COUNT(*) as cnt, SUM(CASE WHEN source='ws' THEN 1 ELSE 0 END) as ws_cnt, SUM(CASE WHEN source='rest' THEN 1 ELSE 0 END) as rest_cnt, SUM(CASE WHEN source='archive' THEN 1 ELSE 0 END) as archive_cnt FROM trades FINAL WHERE exch_ts >= '2026-12-08T16:00:00Z' AND` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-08T16:00:00Z' to type DateTime64(3, 'UTC'): while executing function greaterOrEquals on arguments __table2.exch_ts DateTime64(3, 'UTC') DateTim |
| E7 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, COUNT(*) as cnt, SUM(CASE WHEN source='ws' THEN 1 ELSE 0 END) as ws_cnt, SUM(CASE WHEN source='rest' THEN 1 ELSE 0 END) as rest_cnt, SUM(CASE WHEN source='archive' THEN 1 ELSE 0 END) as archive_cnt FROM trades FINAL WHERE exch_ts >= toDateTime64('2026-12-08 1` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":7.9} |
| E8 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, COUNT(*) as cnt, MIN(exch_ts) as first_exch, MAX(exch_ts) as last_exch FROM trades FINAL WHERE exch_ts >= toDateTime64('2026-12-07 16:00:00', 3, 'UTC') AND exch_ts < toDateTime64('2026-12-10 16:00:00', 3, 'UTC') GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","cnt","first_exch","last_exch"],"rows":[["BTC-USDT",1575394,"2026-12-07T16:00:00.113000Z","2026-12-10T15:59:59.249000Z"],["ETH-USDT",691297,"2026-12-07T16:00:00.108000Z","2026-12 |
| E9 | reconcile_status（model） | `{"end": "2026-12-10", "start": "2026-12-07"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-10","inst_id":null,"passed":null},"row_count":4,"passed":4,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E10 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, COUNT(*) as cnt, MIN(exch_ts) as first_exch, MAX(exch_ts) as last_exch, MIN(ingested_at) as first_ingest, MAX(ingested_at) as last_ingest FROM trades FINAL WHERE exch_ts >= toDateTime64('2026-12-08 16:00:00', 3, 'UTC') AND exch_ts < toDateTime64('2026-12-09 1` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":8.4} |
| E11 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, error FROM gaps FINAL WHERE exch_ts >= toDateTime64('2026-12-08 16:00:00', 3, 'UTC') AND exch_ts < toDateTime64('2026-12-09 16:00:00', 3, 'UTC') ORDER BY inst_id, from_id"}` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier `error` in scope SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, error FROM gaps FINAL WHERE (exch_ts >= toDateTime64('20 |
| E12 | sql_schema（model） | `{}` | ok | {"database":"ticktrace_oncall_eval","tables":{"ashare_adj_factor":[["code","LowCardinality(String)"],["ex_date","Date"],["fore_factor","Decimal(18, 8)"],["back_factor","Decimal(18, 8)"],["adjust_facto |
| E13 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows FROM gaps FINAL WHERE detected_at >= toDateTime64('2026-12-08 16:00:00', 3, 'UTC') AND detected_at < toDateTime64('2026-12-09 16:00:00', 3, 'UTC') ORDER BY inst_id, from_id"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":3.4} |
| E14 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, kind, detail, duration_ms, ts FROM collector_events FINAL WHERE ts >= toDateTime64('2026-12-08 16:00:00', 3, 'UTC') AND ts < toDateTime64('2026-12-09 16:00:00', 3, 'UTC') ORDER BY ts LIMIT 20"}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E15 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, kind, detail, duration_ms, ts FROM collector_events FINAL WHERE ts >= toDateTime64('2026-12-08 16:00:00', 3, 'UTC') AND ts < toDateTime64('2026-12-09 16:00:00', 3, 'UTC') ORDER BY ts LIMIT 20 FORMAT TabSeparatedRaw"}` | tool_error | [sql_rejected] 不允许 FORMAT：只能执行只读查询，也不能改查询设置或输出格式 |
| E16 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT ts, kind, detail FROM collector_events FINAL WHERE ts >= toDateTime64('2026-12-08 16:00:00', 3, 'UTC') AND ts < toDateTime64('2026-12-09 16:00:00', 3, 'UTC') ORDER BY ts LIMIT 20"}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E17 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT ts, kind, detail FROM collector_events FINAL ORDER BY ts DESC LIMIT 10"}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E18 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT * FROM collector_events FINAL ORDER BY ts DESC LIMIT 10"}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E19 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT batch_id, source, target, rows, status, committed_at FROM ingest_batches FINAL WHERE target = 'trades' ORDER BY committed_at DESC LIMIT 20"}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E20 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT batch_id, source, target, rows, status, committed_at FROM ingest_batches FINAL ORDER BY committed_at DESC LIMIT 20"}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
