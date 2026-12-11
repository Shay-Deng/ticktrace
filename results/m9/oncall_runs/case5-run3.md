# 值班报告 case5-run3

- 触发：daily；交易日（UTC+8）：2026-12-08；时间：2026-12-11T19:17:07Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 81,985、输出 2,476；费用 0.0184 元；耗时 29.9 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：rule_threshold（质量规则阈值不合理导致误报）
- 严重度：**warning**（规则 info，模型 warning）

交易日 2026-12-08 的 trades_volume_jump 规则失败 42,023 笔主要由 quarantine 截断引起（早期两次运行各约 20,443 笔，quarantine_truncated=true），非真实数据异常。后续运行修正后 BTC-USDT 失败 238/799987=0.03%、ETH-USDT 失败 141/346911=0.04%，属 warn 级规则预期范围内的提示。对账完整性 100%，无采集中断或断档。需调整 trades_volume_jump 规则阈值或 quarantine 机制以减少误报。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| BTC-USDT 对账完整率 | 1.0 |  |
| ETH-USDT 对账完整率 | 1.0 |  |
| trades_volume_jump 早期运行失败笔数（quarantine 截断） | 20443 笔 |  |
| trades_volume_jump 后续运行 BTC 失败率 | 0.0298 % |  |
| trades_volume_jump 后续运行 ETH 失败率 | 0.0406 % |  |

## 发现

- 对账完全通过，BTC-USDT 和 ETH-USDT 完整率均为 1.0，数据无缺失 〔E1, E2〕
- trades_volume_jump 最早两次运行（2026-12-10T22:27:35Z 和 22:27:44Z）各失败约 20,443 笔，quarantine_truncated=true，说明是 quarantine 截断导致的误报而非真实异常 〔E3, E10〕
- 后续运行（22:28:00 之后）BTC-USDT 失败 238/799987=0.0298%，ETH-USDT 失败 141/346911=0.0406%，属于 warn 级规则的正常波动范围 〔E3, E10〕
- 成交量分布正常：BTC-USDT 中位数 0.00021、P99 0.2645；ETH-USDT 中位数 0.00535、P99 4.966，大单属于正常交易行为 〔E9〕
- trades_ts_disorder 仅 1/1146898=0.0001% 失败，完全正常 〔E3〕
- 无采集中断：collector_events 为空，host_power_log 无睡眠记录，gaps 无未补齐断档 〔E6, E7, E8〕

## 建议操作（只是建议，需人工确认后执行）

- 调整 trades_volume_jump 规则阈值或 quarantine 机制，减少因 quarantine 截断导致的误报（风险：降低误报率，避免值班人员误判数据异常）
- 确认 quarantine 截断的具体逻辑，确保规则能正确处理大成交量场景（风险：无风险，仅改进规则准确性）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-08"}` | ok | {"summary":{"day":"2026-12-08","generated_at":"2026-12-10T22:38:01+00:00","commit":"377969dc4a","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7999 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-07", "end": "2026-12-08"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-08","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",799987,"2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z"],["ETH-USDT","archive",346911,"2026-12-07 |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-07 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.6} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-07 16:00:00' AND ts < '2026-12-08 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.1} |
| E8 | host_power_log（rule） | `{"start": "2026-12-07T16:00:00Z", "end": "2026-12-08T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-07T16:00:00Z","end":"2026-12-08T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS total, sum(size) AS total_size, quantileExact(0.5)(size) AS median_size, quantileExact(0.99)(size) AS p99_size, quantileExact(0.999)(size) AS p999_size FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' GR` | ok | {"columns":["inst_id","total","total_size","median_size","p99_size","p999_size"],"rows":[["BTC-USDT",799987,"12552.86712693","0.00021000","0.26453713","0.94751075"],["ETH-USDT",346911,"106813.77716500 |
| E10 | quality_results（model） | `{"rule": "trades_volume_jump", "start": "2026-12-10T22:27:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 20}` | ok | {"query":{"target":null,"rule":"trades_volume_jump","passed":null,"start":"2026-12-10T22:27:00Z","end":"2026-12-10T22:38:30Z"},"row_count":7,"failed_rows":7,"failed_rules":["trades.trades_volume_jump" |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, size FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' AND size > 1 ORDER BY size DESC LIMIT 50", "max_rows": 50}` | ok | {"columns":["inst_id","size"],"rows":[["ETH-USDT","263.11870000"],["ETH-USDT","241.56579000"],["ETH-USDT","221.14575000"],["ETH-USDT","210.42479800"],["ETH-USDT","193.95970900"],["ETH-USDT","183.15943 |
| E12 | run_sql（model） | `{"sql": "SELECT inst_id, size FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' AND size > 0.5 ORDER BY size DESC LIMIT 30", "max_rows": 30}` | ok | {"columns":["inst_id","size"],"rows":[["ETH-USDT","263.11870000"],["ETH-USDT","241.56579000"],["ETH-USDT","221.14575000"],["ETH-USDT","210.42479800"],["ETH-USDT","193.95970900"],["ETH-USDT","183.15943 |
| E13 | run_sql（model） | `{"sql": "SELECT inst_id, size FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' AND inst_id = 'BTC-USDT' AND size > 0.3 ORDER BY size DESC LIMIT 30", "max_rows": 30}` | ok | {"columns":["inst_id","size"],"rows":[["BTC-USDT","15.78313000"],["BTC-USDT","15.75154000"],["BTC-USDT","14.85253216"],["BTC-USDT","14.24369365"],["BTC-USDT","12.78720000"],["BTC-USDT","12.74482914"], |
| E14 | run_sql（model） | `{"sql": "SELECT count() FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' AND inst_id = 'BTC-USDT'", "max_rows": 5}` | ok | {"columns":["count()"],"rows":[[799987]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":10.0} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
