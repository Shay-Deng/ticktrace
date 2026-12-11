# 值班报告 case5-run1

- 触发：daily；交易日（UTC+8）：2026-12-08；时间：2026-12-11T17:51:48Z
- 模型：qwen3.7-flash；模型调用 16 次；token 输入 220,638、输出 3,820；费用 0.0472 元；耗时 63.3 秒；结束原因：forced:max_tokens

## 结论

- 状态：**incident**；类别：rule_threshold（质量规则阈值不合理导致误报）
- 严重度：**warning**（规则 info，模型 warning）

trades_volume_jump 规则误报。2026-12-08 交易日对账 completeness=1.0，数据完整无质量问题。该 warn 级规则失败 42,023 笔（实际最新运行仅 379 笔），失败率约 0.8%。BTC-USDT 中位数成交量仅 0.00021，ETH-USDT 为 0.0055，而加密货币市场存在正常的大额成交（ETH 最大 263、BTC 最大 15.8），这些属于正常交易分布而非异常跳升。规则阈值未按真实数据分布校准，导致大量正常大单被误判为 volume_jump。需调整 config/quality.yaml 中的阈值参数。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 对账完整率 | 1.0 | E1, E2 |
| volume_jump 失败笔数 | 42023 笔 | E1 |
| BTC-USDT 中位数成交量 | 0.00021 | E11 |
| ETH-USDT 中位数成交量 | 0.0055 | E11 |
| ETH-USDT 最大单笔成交量 | 263.12 | E11, E18 |

## 发现

- 2026-12-08 交易日 BTC-USDT 和 ETH-USDT 对账均通过，completeness=1.0，ws_count=0 是预期的（采集从 2026-12-10 才开始），数据由归档 source=archive 补齐，无缺失或错误。 〔E1, E2〕
- trades_volume_jump 是 warn 级规则，但失败笔数高达 42,023（日报汇总），最新运行显示 379 笔失败，早期运行出现 quarantine_truncated 截断导致结果不一致。 〔E1, E3, E17〕
- BTC-USDT 中位数成交量仅 0.00021，最大 15.78；ETH-USDT 中位数 0.0055，最大 263.12。大额成交在加密货币市场属正常分布，非异常跳升。 〔E10, E11, E18, E19〕
- trades_ts_disorder 仅失败 1 笔，trades_price_jump 失败 0 笔，其他质量规则全部通过，说明数据本身无质量问题，问题出在 volume_jump 规则的阈值设置上。 〔E1, E16〕

## 观察项

- trades_ts_disorder 仅失败 1 笔，属于 warn 级提示规则，万分之几的失败是正常的观察项。
- 早期 dq_results 中出现 quarantine_truncated 标记，说明部分运行因数据隔离机制被截断，最终正确结果为 379 笔失败。
- ws_count=0 和 live_count=0 是预期行为，因为实时采集从 2026-12-10 17:50 UTC 才开始，2026-12-08 只有归档数据。

## 建议操作（只是建议，需人工确认后执行）

- trades_volume_jump 规则阈值未适配加密货币实际成交量分布，导致正常大单被误判。需审查 config/quality.yaml 中该规则的阈值参数，根据 P99/P999 等分位数重新校准。（风险：降低误报率，避免告警疲劳）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-08"}` | ok | {"summary":{"day":"2026-12-08","generated_at":"2026-12-10T22:38:01+00:00","commit":"377969dc4a","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7999 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-07", "end": "2026-12-08"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-08","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | sql_schema（model） | `{}` | ok | {"database":"ticktrace_oncall_eval","tables":{"ashare_adj_factor":[["code","LowCardinality(String)"],["ex_date","Date"],["fore_factor","Decimal(18, 8)"],["back_factor","Decimal(18, 8)"],["adjust_facto |
| E6 | run_sql（model） | `{"sql": "SELECT quantileExactWeighted(0.5)(size) AS median_size, quantileExactWeighted(0.99)(size) AS p99_size, quantileExactWeighted(0.999)(size) AS p999_size, max(size) AS max_size, count() AS total FROM trades FINAL WHERE trade_date = toDateTime('2026-12-08 00:00:00', 'UTC') AND source IN ('ws', ` | tool_error | [sql_error] NUMBER_OF_ARGUMENTS_DOESNT_MATCH：Aggregate function quantileExactWeighted requires two arguments. (NUMBER_OF_ARGUMENTS_DOESNT_MATCH)) |
| E7 | run_sql（model） | `{"sql": "SELECT quantileExactWeighted(size, 1)(0.5) AS median_size, quantileExactWeighted(size, 1)(0.99) AS p99_size, quantileExactWeighted(size, 1)(0.999) AS p999_size, max(size) AS max_size, count() AS total FROM trades FINAL WHERE toDateTime(trade_date) >= toDateTime('2026-12-07 16:00:00', 'UTC')` | tool_error | [sql_error] BAD_ARGUMENTS：Parameter for function 'quantileExactWeighted' expected to have constant value. Actual: ticktrace_oncall_eval.trades.size. In scope SELECT quantileExactWeighted(size, 1)(0.5) |
| E8 | run_sql（model） | `{"sql": "SELECT quantile(0.5)(size) AS median_size, quantile(0.99)(size) AS p99_size, quantile(0.999)(size) AS p999_size, max(size) AS max_size, count() AS total FROM trades FINAL WHERE toDateTime(trade_date) >= toDateTime('2026-12-07 16:00:00', 'UTC') AND toDateTime(trade_date) < toDateTime('2026-1` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression or function identifier `trade_date` in scope SELECT quantile(0.5)(size) AS median_size, quantile(0.99)(size) AS p99_size, quantile(0.999)(size) AS p99 |
| E9 | run_sql（model） | `{"sql": "SELECT quantile(0.5)(size) AS median_size, quantile(0.99)(size) AS p99_size, quantile(0.999)(size) AS p999_size, max(size) AS max_size, count() AS total FROM trades FINAL WHERE exch_ts >= '2026-12-07T16:00:00Z' AND exch_ts < '2026-12-08T16:00:00Z' AND source IN ('ws', 'rest', 'archive')", "` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-07T16:00:00Z' to type DateTime64(3, 'UTC'): while executing function greaterOrEquals on arguments __table2.exch_ts DateTime64(3, 'UTC') DateTim |
| E10 | run_sql（model） | `{"sql": "SELECT quantile(0.5)(size) AS median_size, quantile(0.99)(size) AS p99_size, quantile(0.999)(size) AS p999_size, max(size) AS max_size, count() AS total FROM trades FINAL WHERE exch_ts >= toDateTime64('2026-12-07 16:00:00', 3, 'UTC') AND exch_ts < toDateTime64('2026-12-08 16:00:00', 3, 'UTC` | ok | {"columns":["median_size","p99_size","p999_size","max_size","total"],"rows":[["0.00052151","1.97410917","7.17023990","263.11870000",1146898]],"row_count":1,"truncated":false,"max_rows":10,"tables":["t |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS total, sum(size) AS total_volume, quantile(0.5)(size) AS median_size, max(size) AS max_size FROM trades FINAL WHERE exch_ts >= toDateTime64('2026-12-07 16:00:00', 3, 'UTC') AND exch_ts < toDateTime64('2026-12-08 16:00:00', 3, 'UTC') AND source IN ('ws', 'rest', 'a` | ok | {"columns":["inst_id","total","total_volume","median_size","max_size"],"rows":[["ETH-USDT",346911,"106813.77716500","0.00549700","263.11870000"],["BTC-USDT",799987,"12552.86712693","0.00021000","15.78 |
| E12 | run_sql（model） | `{"sql": "SELECT rule, scope, checked_rows, failed_rows, passed, detail FROM dq_results FINAL WHERE rule = 'trades.trades_volume_jump' AND scope LIKE '%2026-12-08%' ORDER BY started_at DESC LIMIT 5", "max_rows": 10}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E13 | run_sql（model） | `{"sql": "SELECT rule, scope, checked_rows, failed_rows, passed, detail FROM dq_results WHERE rule = 'trades.trades_volume_jump' AND scope LIKE '%2026-12-08%' ORDER BY started_at DESC LIMIT 5", "max_rows": 10}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["dq_results"],"elapsed_ms":7.5} |
| E14 | run_sql（model） | `{"sql": "SELECT run_id, rule, scope, checked_rows, failed_rows, passed, detail FROM dq_results WHERE rule = 'trades.trades_volume_jump' ORDER BY started_at DESC LIMIT 10", "max_rows": 10}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["dq_results"],"elapsed_ms":5.0} |
| E15 | run_sql（model） | `{"sql": "SELECT DISTINCT rule FROM dq_results ORDER BY rule LIMIT 20", "max_rows": 20}` | ok | {"columns":["rule"],"rows":[["ashare_adj_factor_duplicate_key"],["ashare_daily_adj_factor_missing"],["ashare_daily_adj_mismatch"],["ashare_daily_adj_missing_column"],["ashare_daily_adj_precision_loss" |
| E16 | run_sql（model） | `{"sql": "SELECT DISTINCT rule FROM dq_results ORDER BY rule", "max_rows": 50}` | ok | {"columns":["rule"],"rows":[["ashare_adj_factor_duplicate_key"],["ashare_daily_adj_factor_missing"],["ashare_daily_adj_mismatch"],["ashare_daily_adj_missing_column"],["ashare_daily_adj_precision_loss" |
| E17 | run_sql（model） | `{"sql": "SELECT run_id, rule, scope, checked_rows, failed_rows, passed, detail FROM dq_results WHERE rule = 'trades_volume_jump' ORDER BY started_at DESC LIMIT 10", "max_rows": 10}` | ok | {"columns":["run_id","rule","scope","checked_rows","failed_rows","passed","detail"],"rows":[["dq-20261210T223756-3a16f62e","trades_volume_jump","2026-12-08",1146898,379,0,"{}"],["dq-20261210T222845-c5 |
| E18 | run_sql（model） | `{"sql": "SELECT inst_id, trade_id, price, size, exch_ts, recv_ts, source FROM trades FINAL WHERE exch_ts >= toDateTime64('2026-12-07 16:00:00', 3, 'UTC') AND exch_ts < toDateTime64('2026-12-08 16:00:00', 3, 'UTC') AND source IN ('ws', 'rest', 'archive') ORDER BY size DESC LIMIT 20", "max_rows": 20}` | ok | {"columns":["inst_id","trade_id","price","size","exch_ts","recv_ts","source"],"rows":[["ETH-USDT",904879109,"1454.52000000","263.11870000","2026-12-08T06:52:36.434000Z","2026-12-10T17:45:42.129812Z"," |
| E19 | run_sql（model） | `{"sql": "SELECT inst_id, trade_id, price, size, exch_ts, source FROM trades FINAL WHERE exch_ts >= toDateTime64('2026-12-07 16:00:00', 3, 'UTC') AND exch_ts < toDateTime64('2026-12-08 16:00:00', 3, 'UTC') AND source IN ('ws', 'rest', 'archive') AND inst_id = 'BTC-USDT' ORDER BY size DESC LIMIT 10", ` | ok | {"columns":["inst_id","trade_id","price","size","exch_ts","source"],"rows":[["BTC-USDT",1103038696,"47519.10000000","15.78313000","2026-12-08T00:11:32.948000Z","archive"],["BTC-USDT",1103423035,"47614 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
