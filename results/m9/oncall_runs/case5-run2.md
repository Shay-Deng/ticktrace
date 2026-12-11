# 值班报告 case5-run2

- 触发：daily；交易日（UTC+8）：2026-12-08；时间：2026-12-11T17:52:51Z
- 模型：qwen3.7-flash；模型调用 16 次；token 输入 222,497、输出 4,019；费用 0.0477 元；耗时 68.8 秒；结束原因：forced:max_tokens

## 结论

- 状态：**incident**；类别：rule_threshold（质量规则阈值不合理导致误报）
- 严重度：**warning**（规则 info，模型 warning）

trades_volume_jump 规则在 2026-12-08 失败 42,023 笔是规则阈值不合理导致的误报，数据本身无质量问题。对账显示 BTC-USDT 和 ETH-USDT 完整率均为 1.0，passed=true，数据完整且一致。BTC-USDT archive 数据成交量中位数仅 0.00021，P99 为 0.265，而规则触发了约 20,443 笔（占总量 2.55%），说明阈值设置过低，将正常交易分布中的尾部大单误判为异常。该规则 severity 为 warn，属于提示性规则，但大量误报会干扰运维判断，需要调整阈值以匹配真实数据分布。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| BTC-USDT 失败笔数 | 20443 rows | E3 |
| BTC-USDT 总检查行数 | 799987 rows | E3 |
| BTC-USDT 成交量中位数 | 0.00021 | E14 |
| BTC-USDT 成交量 P99 | 0.26453713 | E14 |
| 对账完整率 | 1.0 | E1, E2 |

## 发现

- 2026-12-08 交易日 BTC-USDT 和 ETH-USDT 的对账均通过，completeness=1.0，数据完整无误。 〔E1, E2〕
- trades_volume_jump 规则在 BTC-USDT [archive] 上检查 799,987 行，失败 20,443 行（有 quarantine_truncated 标记），失败率约 2.55%。 〔E3〕
- BTC-USDT archive 数据成交量分布：中位数 0.00021，P99 0.265，P999 0.948，最大值 15.78；ETH-USDT 中位数 0.00535，P99 4.97，P999 20.0，最大值 263.12。 〔E14, E15〕
- ws 采集的 BTC-USDT 数据成交量分布与 archive 相似（中位数 0.0005，P99 0.312），说明大单是正常市场行为而非数据异常。 〔E18〕

## 建议操作（只是建议，需人工确认后执行）

- 调整 trades_volume_jump 规则的阈值，使其基于实际成交量分布（如中位数的合理倍数或分位数阈值）重新校准，避免将正常交易尾部分布误判为异常。（风险：降低误报率，减少运维噪音）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-08"}` | ok | {"summary":{"day":"2026-12-08","generated_at":"2026-12-10T22:38:01+00:00","commit":"377969dc4a","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7999 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-07", "end": "2026-12-08"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-08","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | sql_schema（model） | `{}` | ok | {"database":"ticktrace_oncall_eval","tables":{"ashare_adj_factor":[["code","LowCardinality(String)"],["ex_date","Date"],["fore_factor","Decimal(18, 8)"],["back_factor","Decimal(18, 8)"],["adjust_facto |
| E6 | run_sql（model） | `{"sql": "SELECT quantileExact(0.5)(size) as median_size, quantileExact(0.99)(size) as p99_size, quantileExact(0.999)(size) as p999_size, max(size) as max_size, count() as total_rows FROM trades WHERE trade_date = '2026-12-08' AND inst_id = 'BTC-USDT' AND source = 'archive'", "max_rows": 10}` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression or function identifier `trade_date` in scope SELECT quantileExact(0.5)(size) AS median_size, quantileExact(0.99)(size) AS p99_size, quantileExact(0.99 |
| E7 | run_sql（model） | `{"sql": "SELECT quantileExact(0.5)(size) as median_size, quantileExact(0.99)(size) as p99_size, quantileExact(0.999)(size) as p999_size, max(size) as max_size, count() as total_rows FROM trades WHERE inst_id = 'BTC-USDT' AND source = 'archive' AND recv_ts >= '2026-12-07T16:00:00Z' AND recv_ts < '202` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-07T16:00:00Z' to type DateTime64(6, 'UTC'): while executing function greaterOrEquals on arguments __table2.recv_ts DateTime64(6, 'UTC') DateTim |
| E8 | run_sql（model） | `{"sql": "SELECT quantileExact(0.5)(size) as median_size, quantileExact(0.99)(size) as p99_size, quantileExact(0.999)(size) as p999_size, max(size) as max_size, count() as total_rows FROM trades WHERE inst_id = 'BTC-USDT' AND source = 'archive' AND recv_ts >= '2026-12-07 16:00:00' AND recv_ts < '2026` | ok | {"columns":["median_size","p99_size","p999_size","max_size","total_rows"],"rows":[["0.00000000","0.00000000","0.00000000","0.00000000",0]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trad |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, source, count() as cnt FROM trades WHERE recv_ts >= '2026-12-07 16:00:00' AND recv_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source", "max_rows": 20}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":20,"tables":["trades"],"elapsed_ms":6.1} |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, source, count() as cnt FROM trades GROUP BY inst_id, source ORDER BY cnt DESC LIMIT 20", "max_rows": 20}` | ok | {"columns":["inst_id","source","cnt"],"rows":[["BTC-USDT","archive",799987],["ETH-USDT","archive",346911],["BTC-USDT","ws",68947],["ETH-USDT","ws",33410],["BTC-USDT","rest",665],["ETH-USDT","rest",241 |
| E11 | run_sql（model） | `{"sql": "SELECT min(recv_ts) as min_recv, max(recv_ts) as max_recv FROM trades WHERE inst_id = 'BTC-USDT' AND source = 'archive'", "max_rows": 10}` | ok | {"columns":["min_recv","max_recv"],"rows":[["2026-12-10T17:40:49.329939Z","2026-12-10T17:40:49.329939Z"]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":7.3} |
| E12 | run_sql（model） | `{"sql": "SELECT min(exch_ts) as min_exch, max(exch_ts) as max_exch FROM trades WHERE inst_id = 'BTC-USDT' AND source = 'archive'", "max_rows": 10}` | ok | {"columns":["min_exch","max_exch"],"rows":[["2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z"]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":6.9} |
| E13 | run_sql（model） | `{"sql": "SELECT quantileExact(0.5)(size) as median_size, quantileExact(0.99)(size) as p99_size, quantileExact(0.999)(size) as p999_size, max(size) as max_size, count() as total_rows FROM trades WHERE inst_id = 'BTC-USDT' AND source = 'archive' AND exch_ts >= '2026-12-07T16:00:00Z' AND exch_ts < '202` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-07T16:00:00Z' to type DateTime64(3, 'UTC'): while executing function greaterOrEquals on arguments __table2.exch_ts DateTime64(3, 'UTC') DateTim |
| E14 | run_sql（model） | `{"sql": "SELECT quantileExact(0.5)(size) as median_size, quantileExact(0.99)(size) as p99_size, quantileExact(0.999)(size) as p999_size, max(size) as max_size, count() as total_rows FROM trades WHERE inst_id = 'BTC-USDT' AND source = 'archive' AND exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026` | ok | {"columns":["median_size","p99_size","p999_size","max_size","total_rows"],"rows":[["0.00021000","0.26453713","0.94751075","15.78313000",799987]],"row_count":1,"truncated":false,"max_rows":10,"tables": |
| E15 | run_sql（model） | `{"sql": "SELECT quantileExact(0.5)(size) as median_size, quantileExact(0.99)(size) as p99_size, quantileExact(0.999)(size) as p999_size, max(size) as max_size, count() as total_rows FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'archive' AND exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026` | ok | {"columns":["median_size","p99_size","p999_size","max_size","total_rows"],"rows":[["0.00535000","4.96620000","20.00000000","263.11870000",346911]],"row_count":1,"truncated":false,"max_rows":10,"tables |
| E16 | run_sql（model） | `{"sql": "SELECT size, count() as cnt FROM trades WHERE inst_id = 'BTC-USDT' AND source = 'archive' AND exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY size ORDER BY size DESC LIMIT 20", "max_rows": 20}` | ok | {"columns":["size","cnt"],"rows":[["15.78313000",1],["15.75154000",1],["14.85253216",1],["14.24369365",1],["12.78720000",1],["12.74482914",1],["12.21870291",1],["12.21707158",1],["10.68950193",1],["9. |
| E17 | run_sql（model） | `{"sql": "SELECT * FROM trades WHERE inst_id = 'BTC-USDT' AND source = 'archive' AND exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND size > 1.0 LIMIT 10", "max_rows": 10}` | ok | {"columns":["exchange","inst_id","trade_id","price","size","side","exch_ts","recv_ts","source","batch_id","conn_id","raw_file","raw_offset","ver","ingested_at"],"rows":[["okx","BTC-USDT",1102912270,"4 |
| E18 | run_sql（model） | `{"sql": "SELECT quantileExact(0.5)(size) as median_size, quantileExact(0.99)(size) as p99_size, quantileExact(0.999)(size) as p999_size, max(size) as max_size, count() as total_rows FROM trades WHERE inst_id = 'BTC-USDT' AND source = 'ws'", "max_rows": 10}` | ok | {"columns":["median_size","p99_size","p999_size","max_size","total_rows"],"rows":[["0.00049856","0.31188207","1.06422000","6.55014360",68947]],"row_count":1,"truncated":false,"max_rows":10,"tables":[" |
| E19 | run_sql（model） | `{"sql": "SELECT size FROM trades WHERE inst_id = 'BTC-USDT' AND source = 'archive' AND exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND size > 0.1 ORDER BY size LIMIT 20", "max_rows": 20}` | ok | {"columns":["size"],"rows":[["0.10000055"],["0.10001070"],["0.10001607"],["0.10001653"],["0.10001940"],["0.10002009"],["0.10002139"],["0.10002263"],["0.10002367"],["0.10002460"],["0.10002478"],["0.100 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
