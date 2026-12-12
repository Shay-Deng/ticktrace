# 值班报告 case5-run2

- 触发：daily；交易日（UTC+8）：2026-12-08；时间：2026-12-12T04:14:13Z
- 模型：qwen3.7-flash；模型调用 12 次；token 输入 173,332、输出 16,754；费用 0.0481 元；耗时 171.0 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：rule_threshold（质量规则阈值不合理导致误报）
- 严重度：**warning**（规则 info，模型 warning）
- 影响时段（UTC）：2026-12-07T16:00:00Z → 2026-12-08T16:00:00Z

2026-12-08 交易日 trades_volume_jump 规则失败 42023 笔是规则阈值问题导致的误报，非数据质量问题。对账通过（completeness=1.0），数据完整。该规则为 warn 级提示规则，正常失败率应为万分之几，但 2026-12-08 前两次运行失败率高达 2.5554%（20443/799987），远超正常范围。查询确认 2026-12-01 至 2026-12-07 无任何失败记录，仅 2026-12-08 出现异常，且同日后继运行失败率降至 0.0298%，表明是首次运行时的阈值计算或应用异常。需检查 config/quality.yaml 中 trades_volume_jump 的阈值配置，确保与真实成交量分布匹配。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 对账完整率 | 1.0 | E1, E2 |
| 最高失败率 | 2.5554 % | E3, E16 |
| 失败笔数（最高） | 20443 笔 | E3, E16 |
| checked_rows（最高） | 799987 笔 | E3, E16 |
| 后继运行失败率 | 0.0298 % | E16, E20 |
| 后继运行失败笔数 | 238 笔 | E16, E20 |

## 发现

- 对账通过，数据完整率 100%，无断档 〔E1, E2〕
- trades_volume_jump 规则在 2026-12-08 前两次运行失败率 2.5554%（20443/799987），远超 warn 级规则预期的万分之几失败率 〔E3, E16〕
- 2026-12-01 至 2026-12-07 无任何 trades_volume_jump 失败记录，仅 2026-12-08 出现异常 〔E19, E20〕
- 同日后继运行失败率降至 0.0298%（238/799987），接近正常水平 〔E16, E20〕
- BTC-USDT 成交量 P50=0.00021, P90=0.0346, P99=0.2506, 最大值 15.78，分布正常 〔E10〕

## 建议操作（只是建议，需人工确认后执行）

- 检查 config/quality.yaml 中 trades_volume_jump 规则的阈值配置，确保与真实成交量分布匹配，避免误报（风险：低）
- 确认首次运行质量规则时阈值计算的逻辑是否正确，防止类似问题再次发生（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-08"}` | ok | {"summary":{"day":"2026-12-08","generated_at":"2026-12-10T22:38:01+00:00","commit":"377969dc4a","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7999 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-07", "end": "2026-12-08"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-08","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",799987,"2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z"],["ETH-USDT","archive",346911,"2026-12-07 |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-07 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":5.2} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-07 16:00:00' AND ts < '2026-12-08 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.7} |
| E8 | host_power_log（rule） | `{"start": "2026-12-07T16:00:00Z", "end": "2026-12-08T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-07T16:00:00Z","end":"2026-12-08T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, quantiles(0.5, 0.9, 0.99, 0.999, 0.9999)(size) AS q50, q90, q99, q999, q9999, count() AS total FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND inst_id = 'BTC-USDT' GROUP BY inst_id", "max_rows": 10}` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier `q90` in scope SELECT inst_id, quantiles(0.5, 0.9, 0.99, 0.999, 0.9999)(size) AS q50, q90, q99, q999, q9999, count() AS total FROM trades W |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, quantiles(0.5, 0.9, 0.99, 0.999, 0.9999)(size) AS qs, count() AS total FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND inst_id = 'BTC-USDT' GROUP BY inst_id", "max_rows": 10}` | ok | {"columns":["inst_id","qs","total"],"rows":[["BTC-USDT",["0.00021000","0.03459170","0.25060837","1.00000000","3.86359791"],799987]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"e |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, max(size) AS max_size, count() AS failed_count FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND inst_id = 'BTC-USDT' GROUP BY inst_id", "max_rows": 10}` | ok | {"columns":["inst_id","max_size","failed_count"],"rows":[["BTC-USDT","15.78313000",799987]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":6.3} |
| E12 | run_sql（model） | `{"sql": "SELECT inst_id, size FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND inst_id = 'BTC-USDT' ORDER BY size DESC LIMIT 20", "max_rows": 20}` | ok | {"columns":["inst_id","size"],"rows":[["BTC-USDT","15.78313000"],["BTC-USDT","15.75154000"],["BTC-USDT","14.85253216"],["BTC-USDT","14.24369365"],["BTC-USDT","12.78720000"],["BTC-USDT","12.74482914"], |
| E13 | run_sql（model） | `{"sql": "SELECT rule, scope, checked_rows, failed_rows, passed, duration_ms, detail FROM dq_results WHERE rule = 'trades_volume_jump' AND scope LIKE '%2026-12-08%' ORDER BY started_at DESC LIMIT 5", "max_rows": 10}` | ok | {"columns":["rule","scope","checked_rows","failed_rows","passed","duration_ms","detail"],"rows":[["trades_volume_jump","2026-12-08",1146898,379,0,1396.6768940008478,"{}"],["trades_volume_jump","2026-1 |
| E14 | run_sql（model） | `{"sql": "SELECT rule, scope, checked_rows, failed_rows, passed, started_at, detail FROM dq_results WHERE rule = 'trades_volume_jump' AND scope LIKE '%2026-12-08%' ORDER BY started_at DESC LIMIT 5", "max_rows": 10}` | ok | {"columns":["rule","scope","checked_rows","failed_rows","passed","started_at","detail"],"rows":[["trades_volume_jump","2026-12-08",1146898,379,0,"2026-12-10T22:37:58.613000Z","{}"],["trades_volume_jum |
| E15 | run_sql（model） | `{"sql": "SELECT scope, count() AS runs, sum(checked_rows) AS total_checked, sum(failed_rows) AS total_failed FROM dq_results WHERE rule = 'trades_volume_jump' AND started_at >= '2026-12-07 16:00:00' GROUP BY scope ORDER BY scope", "max_rows": 20}` | ok | {"columns":["scope","runs","total_checked","total_failed"],"rows":[["2026-12-08",1,1146898,379],["2026-12-08 [BTC-USDT]",4,3199948,41362],["2026-12-08 [ETH-USDT]",2,693822,282]],"row_count":3,"truncat |
| E16 | run_sql（model） | `{"sql": "SELECT scope, started_at, checked_rows, failed_rows, round(failed_rows * 100.0 / checked_rows, 4) AS fail_rate FROM dq_results WHERE rule = 'trades_volume_jump' AND started_at >= '2026-12-01 00:00:00' ORDER BY scope, started_at", "max_rows": 50}` | ok | {"columns":["scope","started_at","checked_rows","failed_rows","fail_rate"],"rows":[["2026-12-08","2026-12-10T22:37:58.613000Z",1146898,379,0.033],["2026-12-08 [BTC-USDT]","2026-12-10T22:27:35.847000Z" |
| E17 | run_sql（model） | `{"sql": "SELECT scope, started_at, checked_rows, failed_rows, round(failed_rows * 100.0 / checked_rows, 4) AS fail_rate FROM dq_results WHERE rule = 'trades_volume_jump' AND started_at >= '2026-12-01 00:00:00' ORDER BY started_at LIMIT 30", "max_rows": 30}` | ok | {"columns":["scope","started_at","checked_rows","failed_rows","fail_rate"],"rows":[["2026-12-08 [BTC-USDT]","2026-12-10T22:27:35.847000Z",799987,20443,2.5554],["2026-12-08 [BTC-USDT]","2026-12-10T22:2 |
| E18 | run_sql（model） | `{"sql": "SELECT scope, started_at, checked_rows, failed_rows, round(failed_rows * 100.0 / checked_rows, 4) AS fail_rate FROM dq_results WHERE rule = 'trades_volume_jump' AND started_at >= '2026-12-01 00:00:00' AND scope != '2026-12-08' AND scope != '2026-12-08 [BTC-USDT]' AND scope != '2026-12-08 [E` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["dq_results"],"elapsed_ms":6.1} |
| E19 | run_sql（model） | `{"sql": "SELECT scope, started_at, checked_rows, failed_rows, round(failed_rows * 100.0 / checked_rows, 4) AS fail_rate FROM dq_results WHERE rule = 'trades_volume_jump' AND started_at >= '2026-12-01 00:00:00' ORDER BY started_at DESC LIMIT 30", "max_rows": 30}` | ok | {"columns":["scope","started_at","checked_rows","failed_rows","fail_rate"],"rows":[["2026-12-08","2026-12-10T22:37:58.613000Z",1146898,379,0.033],["2026-12-08 [ETH-USDT]","2026-12-10T22:28:46.304000Z" |
| E20 | run_sql（model） | `{"sql": "SELECT scope, started_at, checked_rows, failed_rows, round(failed_rows * 100.0 / checked_rows, 4) AS fail_rate FROM dq_results WHERE rule = 'trades_volume_jump' AND started_at >= '2026-12-01 00:00:00' ORDER BY started_at DESC LIMIT 50", "max_rows": 50}` | ok | {"columns":["scope","started_at","checked_rows","failed_rows","fail_rate"],"rows":[["2026-12-08","2026-12-10T22:37:58.613000Z",1146898,379,0.033],["2026-12-08 [ETH-USDT]","2026-12-10T22:28:46.304000Z" |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
