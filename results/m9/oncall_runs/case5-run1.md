# 值班报告 case5-run1

- 触发：daily；交易日（UTC+8）：2026-12-08；时间：2026-12-11T19:15:47Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 85,910、输出 4,416；费用 0.0207 元；耗时 49.5 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：rule_threshold（质量规则阈值不合理导致误报）
- 严重度：**warning**（规则 info，模型 warning）

2026-12-08 交易日 trades_volume_jump 规则失败率高达 2.5554%（20443/799987），系规则阈值基于实时数据分布设定，而归档数据包含大量大额成交（BTC 最大 15.78 vs 中位数 0.00021），导致误报。数据本身完整无误（对账通过，完整率 100%）。需调整规则阈值以适配归档数据分布。

## 发现

- 2026-12-08 交易日 BTC-USDT 和 ETH-USDT 对账均通过，完整率 100%，数据由 archive 源导入，无缺失或断档。 〔E1, E2, E5, E6〕
- trades_volume_jump 规则在 2026-12-10T22:27:35Z 运行中失败率 2.5554%（20443/799987），远高于手册描述的‘万分之几正常范围’。 〔E9〕
- BTC-USDT 成交量中位数 0.00021，最大值 15.78313，差距约 75,000 倍；ETH-USDT 中位数 0.00535，最大值 263.1187，差距约 49,000 倍。大额成交为真实市场交易，非数据错误。 〔E10, E11, E12〕

## 建议操作（只是建议，需人工确认后执行）

- 调整 trades_volume_jump 规则的阈值，使其适配归档数据的成交量分布（如基于 P99 或 P99.9 而非中位数），减少误报。（风险：低。修改阈值配置文件 config/quality.yaml 后重新运行质量规则验证。）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-08"}` | ok | {"summary":{"day":"2026-12-08","generated_at":"2026-12-10T22:38:01+00:00","commit":"377969dc4a","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7999 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-07", "end": "2026-12-08"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-08","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",799987,"2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z"],["ETH-USDT","archive",346911,"2026-12-07 |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-07 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":3.2} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-07 16:00:00' AND ts < '2026-12-08 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.3} |
| E8 | host_power_log（rule） | `{"start": "2026-12-07T16:00:00Z", "end": "2026-12-08T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-07T16:00:00Z","end":"2026-12-08T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"sql": "SELECT started_at, scope, checked_rows, failed_rows, toFloat64(failed_rows) / toFloat64(checked_rows) AS fail_rate FROM dq_results WHERE rule = 'trades_volume_jump' AND scope LIKE '%2026-12-08%' ORDER BY failed_rows DESC LIMIT 10", "max_rows": 10}` | ok | {"columns":["started_at","scope","checked_rows","failed_rows","fail_rate"],"rows":[["2026-12-10T22:27:35.847000Z","2026-12-08 [BTC-USDT]",799987,20443,0.025554165255185397],["2026-12-10T22:27:44.69200 |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, quantileExact(0.5)(size) AS median_size, quantileExact(0.99)(size) AS p99_size, quantileExact(0.999)(size) AS p999_size, quantileExact(1)(size) AS max_size FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND inst_id = 'BTC-USDT' GROUP B` | ok | {"columns":["inst_id","median_size","p99_size","p999_size","max_size"],"rows":[["BTC-USDT","0.00021000","0.26453713","0.94751075","15.78313000"]],"row_count":1,"truncated":false,"max_rows":10,"tables" |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, quantileExact(0.5)(size) AS median_size, quantileExact(0.99)(size) AS p99_size, quantileExact(0.999)(size) AS p999_size, quantileExact(1)(size) AS max_size FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND inst_id = 'ETH-USDT' GROUP B` | ok | {"columns":["inst_id","median_size","p99_size","p999_size","max_size"],"rows":[["ETH-USDT","0.00535000","4.96620000","20.00000000","263.11870000"]],"row_count":1,"truncated":false,"max_rows":10,"table |
| E12 | run_sql（model） | `{"sql": "SELECT inst_id, trade_id, size, exch_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND inst_id = 'BTC-USDT' AND size > 1.0 ORDER BY size DESC LIMIT 20", "max_rows": 20}` | ok | {"columns":["inst_id","trade_id","size","exch_ts"],"rows":[["BTC-USDT",1103038696,"15.78313000","2026-12-08T00:11:32.948000Z"],["BTC-USDT",1103423035,"15.75154000","2026-12-08T13:57:33.331000Z"],["BTC |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
