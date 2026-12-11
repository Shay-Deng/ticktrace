# 值班报告 case5-run1

- 触发：daily；交易日（UTC+8）：2026-12-08；时间：2026-12-11T21:28:18Z
- 模型：qwen3.7-flash；模型调用 7 次；token 输入 93,605、输出 3,859；费用 0.0218 元；耗时 43.0 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：rule_threshold（质量规则阈值不合理导致误报）
- 严重度：**warning**（规则 info，模型 warning）
- 影响时段（UTC）：2026-12-07T16:00:00Z → 2026-12-08T16:00:00Z

2026-12-08 交易日 trades_volume_jump 规则失败是阈值不合理导致的误报，非数据质量问题。对账通过（completeness=1.0），BTC-USDT 和 ETH-USDT 数据完整（全部由 archive 补齐，ws_count=0 是预期的，因为采集从 2026-12-10 才开始）。BTC-USDT 成交量中位数 0.00021、P99 0.2645、最大值 15.78；ETH-USDT 最大值 263.12。大额成交是真实市场行为，但规则阈值过于严格导致大量误报。最高失败率 2.5554%（2026-12-10T22:27:35），最近一次 0.0330%。trades_ts_disorder 仅失败 1 笔（0.0001%），属正常范围。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| BTC-USDT 失败笔数 | 41362 笔 | E13 |
| ETH-USDT 失败笔数 | 282 笔 | E13 |
| 最高失败率 | 2.5554 % | E3 |
| BTC-USDT 成交量中位数 | 0.00021 | E9 |
| BTC-USDT 成交量最大值 | 15.78313 | E9 |
| ETH-USDT 成交量最大值 | 263.1187 | E11 |

## 发现

- 对账通过，数据完整，无断档未补齐 〔E1, E2, E5, E6〕
- trades_volume_jump 规则在多个运行中失败，BTC-USDT 累计失败 41,362 笔（4 次运行），ETH-USDT 累计失败 282 笔（2 次运行），日报合计 42,023 笔为多次运行失败数之和 〔E3, E13〕
- BTC-USDT 成交量中位数 0.00021，P99 0.2645，P99.9 0.9475，最大值 15.78；ETH-USDT 最大值 263.12，大额成交为真实市场行为 〔E9, E11, E12〕
- trades_ts_disorder 仅失败 1 笔（0.0001%），在万分之几的正常范围内 〔E3〕
- 当前无告警触发，主机在交易日时段无睡眠记录，无 collector_events（归档导入非实时采集） 〔E4, E7, E8〕

## 建议操作（只是建议，需人工确认后执行）

- 调整 trades_volume_jump 规则的阈值，使其适应真实成交量分布（中位数 0.00021，P99 0.2645，P99.9 0.9475），避免将正常大额交易标记为异常（风险：降低误报率，减少不必要的告警噪音）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-08"}` | ok | {"summary":{"day":"2026-12-08","generated_at":"2026-12-10T22:38:01+00:00","commit":"377969dc4a","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7999 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-07", "end": "2026-12-08"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-08","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",799987,"2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z"],["ETH-USDT","archive",346911,"2026-12-07 |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-07 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.6} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-07 16:00:00' AND ts < '2026-12-08 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":1.9} |
| E8 | host_power_log（rule） | `{"start": "2026-12-07T16:00:00Z", "end": "2026-12-08T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-07T16:00:00Z","end":"2026-12-08T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"sql": "SELECT quantileExact(0.5)(size) AS median_size, quantileExact(0.99)(size) AS p99_size, quantileExact(0.999)(size) AS p999_size, max(size) AS max_size FROM trades WHERE inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive'", "max` | ok | {"columns":["median_size","p99_size","p999_size","max_size"],"rows":[["0.00021000","0.26453713","0.94751075","15.78313000"]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ |
| E10 | run_sql（model） | `{"sql": "SELECT rule, scope, checked_rows, failed_rows, started_at, detail FROM dq_results WHERE rule = 'trades_volume_jump' AND scope LIKE '%2026-12-08%' ORDER BY started_at DESC LIMIT 5", "max_rows": 10}` | ok | {"columns":["rule","scope","checked_rows","failed_rows","started_at","detail"],"rows":[["trades_volume_jump","2026-12-08",1146898,379,"2026-12-10T22:37:58.613000Z","{}"],["trades_volume_jump","2026-12 |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, size, exch_ts FROM trades WHERE inst_id IN ('BTC-USDT', 'ETH-USDT') AND exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' ORDER BY size DESC LIMIT 20", "max_rows": 25}` | ok | {"columns":["inst_id","size","exch_ts"],"rows":[["ETH-USDT","263.11870000","2026-12-08T06:52:36.434000Z"],["ETH-USDT","241.56579000","2026-12-08T10:05:06.013000Z"],["ETH-USDT","221.14575000","2026-12- |
| E12 | run_sql（model） | `{"sql": "SELECT inst_id, size, exch_ts FROM trades WHERE inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' ORDER BY size DESC LIMIT 10", "max_rows": 15}` | ok | {"columns":["inst_id","size","exch_ts"],"rows":[["BTC-USDT","15.78313000","2026-12-08T00:11:32.948000Z"],["BTC-USDT","15.75154000","2026-12-08T13:57:33.331000Z"],["BTC-USDT","14.85253216","2026-12-08T |
| E13 | run_sql（model） | `{"sql": "SELECT rule, scope, count() AS runs, sum(checked_rows) AS total_checked, sum(failed_rows) AS total_failed FROM dq_results WHERE rule = 'trades_volume_jump' AND scope LIKE '%2026-12-08%' GROUP BY rule, scope ORDER BY scope", "max_rows": 20}` | ok | {"columns":["rule","scope","runs","total_checked","total_failed"],"rows":[["trades_volume_jump","2026-12-08",1,1146898,379],["trades_volume_jump","2026-12-08 [BTC-USDT]",4,3199948,41362],["trades_volu |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
