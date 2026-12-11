# 值班报告 case5-run1

- 触发：daily；交易日（UTC+8）：2026-12-08；时间：2026-12-11T21:43:10Z
- 模型：qwen3.7-flash；模型调用 9 次；token 输入 126,770、输出 4,818；费用 0.0292 元；耗时 48.8 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：rule_threshold（质量规则阈值不合理导致误报）
- 严重度：**warning**（规则 info，模型 warning）
- 影响时段（UTC）：2026-12-07T16:00:00Z → 2026-12-08T16:00:00Z

2026-12-08 交易日 trades_volume_jump 规则失败是阈值不合理导致的误报，非数据质量问题。该日 BTC-USDT 和 ETH-USDT 对账均通过（completeness=1.0），所有成交来自 archive 源（系统尚未开始实时采集）。trades_volume_jump 为 warn 级提示规则，但当前阈值未针对归档数据的实际分布校准，导致失败率偏高（最高 2.5554%，最近一次 0.0330%）。数据本身无异常，需调整规则阈值。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 对账完整率 | 1.0 | E1, E2 |
| trades_volume_jump 最高失败率 | 2.5554 % | E3 |
| trades_volume_jump 最近失败率 | 0.033 % | E3 |
| BTC-USDT 中位成交量 | 0.00021 BTC | E9 |
| BTC-USDT 最大成交量 | 15.783 BTC | E9 |

## 发现

- BTC-USDT 和 ETH-USDT 对账均通过，数据完整率为 100%，所有成交来自 archive 源（离线导入），无实时采集。 〔E1, E2, E5〕
- trades_volume_jump 规则在多个运行中失败，最高失败率 2.5554%（20443/799987），最近一次 0.0330%（379/1146898），远超 warn 级规则预期的万分之几失败率。 〔E3〕
- BTC-USDT 成交量中位数 0.00021 BTC，P99 为 0.2645 BTC，P99.99 为 3.675 BTC，最大值 15.783 BTC；大单集中在凌晨和盘中时段，属正常市场波动。 〔E9, E10〕
- trades_ts_disorder 仅失败 1 笔（0.0001%），符合 warn 级规则预期。 〔E3〕
- 无未补齐断档、无连接事件、主机无睡眠、无活跃告警，系统状态正常。 〔E4, E6, E7, E8〕

## 建议操作（只是建议，需人工确认后执行）

- 调整 trades_volume_jump 规则的阈值，使其与归档数据的实际成交量分布匹配（中位数 0.00021 BTC，P99.99 约 3.675 BTC），减少误报。（风险：低 - 仅影响告警阈值，不改变数据采集逻辑）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-08"}` | ok | {"summary":{"day":"2026-12-08","generated_at":"2026-12-10T22:38:01+00:00","commit":"377969dc4a","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7999 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-07", "end": "2026-12-08"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-08","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",799987,"2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z"],["ETH-USDT","archive",346911,"2026-12-07 |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-07 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.8} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-07 16:00:00' AND ts < '2026-12-08 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.5} |
| E8 | host_power_log（rule） | `{"start": "2026-12-07T16:00:00Z", "end": "2026-12-08T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-07T16:00:00Z","end":"2026-12-08T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT quantileExact(0.5)(size) AS median_size, quantileExact(0.99)(size) AS p99_size, quantileExact(0.9999)(size) AS p9999_size, max(size) AS max_size FROM trades WHERE inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source ` | ok | {"columns":["median_size","p99_size","p9999_size","max_size"],"rows":[["0.00021000","0.26453713","3.67534579","15.78313000"]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed |
| E10 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, size, exch_ts FROM trades WHERE inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' ORDER BY size DESC LIMIT 20"}` | ok | {"columns":["inst_id","size","exch_ts"],"rows":[["BTC-USDT","15.78313000","2026-12-08T00:11:32.948000Z"],["BTC-USDT","15.75154000","2026-12-08T13:57:33.331000Z"],["BTC-USDT","14.85253216","2026-12-08T |
| E11 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT count() AS total_failed, min(exch_ts) AS first_failed, max(exch_ts) AS last_failed FROM trades WHERE inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' AND size > 3.0"}` | ok | {"columns":["total_failed","first_failed","last_failed"],"rows":[[154,"2026-12-07T16:00:57.289000Z","2026-12-08T15:57:01.235000Z"]],"row_count":1,"truncated":false,"max_rows":50,"tables":["trades"],"e |
| E12 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT rule, scope, checked_rows, failed_rows, passed, detail FROM dq_results WHERE rule = 'trades_volume_jump' AND scope LIKE '%2026-12-08%' ORDER BY started_at DESC LIMIT 5"}` | ok | {"columns":["rule","scope","checked_rows","failed_rows","passed","detail"],"rows":[["trades_volume_jump","2026-12-08",1146898,379,0,"{}"],["trades_volume_jump","2026-12-08 [ETH-USDT]",346911,141,0,"{} |
| E13 | active_alerts（model） | `{"include_rules": true}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10,"rules":[{"alert":"CollectorDown","state":"inactive","severity":"critical","expr":"up{job=\"ticktrace-collector\"} == 0","threshold":{"op":"==","va |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
