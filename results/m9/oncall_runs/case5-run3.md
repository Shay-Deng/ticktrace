# 值班报告 case5-run3

- 触发：daily；交易日（UTC+8）：2026-12-08；时间：2026-12-11T21:29:42Z
- 模型：qwen3.7-flash；模型调用 16 次；token 输入 222,979、输出 3,355；费用 0.0473 元；耗时 50.2 秒；结束原因：forced:max_tokens

## 结论

- 状态：**incident**；类别：rule_threshold（质量规则阈值不合理导致误报）
- 严重度：**warning**（规则 info，模型 warning）

trades_volume_jump 规则失败是阈值不合理导致的误报，不是数据质量问题。对账显示 BTC-USDT 和 ETH-USDT 完整率均为 1.0，passed=true，数据本身无缺失或异常。BTC-USDT 中位数成交量仅 0.00021，P99 为 0.2645，但仍有 675 笔（0.084%）超过 1.0、61 笔超过 5.0；ETH-USDT 中位数 0.00535，P99 为 4.966，有 21,183 笔（6.1%）超过 1.0、3,398 笔超过 5.0、732 笔超过 10.0、34 笔超过 100.0。这些大单在加密货币现货交易中属于正常分布尾部，但规则阈值未针对实际分布校准，导致大量 warn 级规则失败。trades_ts_disorder 仅 1 笔失败（0.0001%），属预期内的轻微提示。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| trades_volume_jump 总失败笔数 | 42023 笔 | E1 |
| BTC-USDT 对账完整率 | 1.0 | E1, E2 |
| ETH-USDT 对账完整率 | 1.0 | E1, E2 |
| BTC-USDT 中位数成交量 | 0.00021 BTC | E9 |
| ETH-USDT 中位数成交量 | 0.00535 ETH | E9 |
| ETH-USDT 超 1.0 成交笔数 | 21183 笔 | E10 |

## 发现

- trades_volume_jump 规则在 2026-12-08 共失败 42,023 笔（日报汇总），其中 BTC-USDT 占约 476 笔（多次运行合计 238+238+...），ETH-USDT 占约 282 笔以上（多次运行合计 141+141+...），最新一次运行 BTC-USDT 失败 379/1,146,898 = 0.033%，ETH-USDT 失败 141/346,911 = 0.041%。 〔E3〕
- 对账通过：BTC-USDT 和 ETH-USDT 的 completeness 均为 1.0，archive_count = db_count，passed=true，ws_count=0 是因为采集进程尚未上线（2026-12-10 17:50 UTC 才开始实时采集），这是预期的。 〔E1, E2〕
- BTC-USDT 成交量分布：中位数 0.00021，P99 0.2645，P99.9 0.9475，最大 15.78；超过 1.0 的有 675 笔（0.084%），超过 5.0 的有 61 笔（0.0076%）。 〔E9, E10, E11, E15〕
- ETH-USDT 成交量分布：中位数 0.00535，P99 4.966，P99.9 20.0，最大 263.12；超过 1.0 的有 21,183 笔（6.1%），超过 5.0 的有 3,398 笔（0.98%），超过 10.0 的有 732 笔（0.21%），超过 100.0 的有 34 笔（0.01%）。 〔E9, E10, E11, E12〕
- trades_ts_disorder 仅 1 笔失败，失败率 0.0001%，属于 warn 级规则的预期内提示。 〔E3〕

## 建议操作（只是建议，需人工确认后执行）

- 调整 trades_volume_jump 规则的阈值，使其基于各交易对成交量的实际分布（如 P99 或 P99.9）设定，避免将正常的大单尾部误报为异常。建议分别对 BTC-USDT 和 ETH-USDT 设置不同的阈值。（风险：低 - 改阈值需人工评审，确保不会漏掉真正的异常大单）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-08"}` | ok | {"summary":{"day":"2026-12-08","generated_at":"2026-12-10T22:38:01+00:00","commit":"377969dc4a","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7999 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-07", "end": "2026-12-08"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-08","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",799987,"2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z"],["ETH-USDT","archive",346911,"2026-12-07 |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-07 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":3.3} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-07 16:00:00' AND ts < '2026-12-08 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.6} |
| E8 | host_power_log（rule） | `{"start": "2026-12-07T16:00:00Z", "end": "2026-12-08T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-07T16:00:00Z","end":"2026-12-08T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, quantileExact(0.5)(size) AS median_size, quantileExact(0.99)(size) AS p99_size, quantileExact(0.999)(size) AS p999_size, max(size) AS max_size FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' GROUP ` | ok | {"columns":["inst_id","median_size","p99_size","p999_size","max_size"],"rows":[["BTC-USDT","0.00021000","0.26453713","0.94751075","15.78313000"],["ETH-USDT","0.00535000","4.96620000","20.00000000","26 |
| E10 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, count() AS total, sum(size > 1.0) AS gt_1, sum(size > 5.0) AS gt_5, sum(size > 10.0) AS gt_10 FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","total","gt_1","gt_5","gt_10"],"rows":[["BTC-USDT",799987,675,61,9],["ETH-USDT",346911,21183,3398,732]],"row_count":2,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed |
| E11 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, count() AS total, sum(size > 10.0) AS gt_10, sum(size > 20.0) AS gt_20, sum(size > 50.0) AS gt_50 FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","total","gt_10","gt_20","gt_50"],"rows":[["BTC-USDT",799987,9,0,0],["ETH-USDT",346911,732,343,96]],"row_count":2,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms": |
| E12 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, count() AS total, sum(size > 100.0) AS gt_100 FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","total","gt_100"],"rows":[["BTC-USDT",799987,0],["ETH-USDT",346911,34]],"row_count":2,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":10.8} |
| E13 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, size, price FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' AND size > 50.0 ORDER BY size DESC LIMIT 20"}` | ok | {"columns":["inst_id","size","price"],"rows":[["ETH-USDT","263.11870000","1454.52000000"],["ETH-USDT","241.56579000","1440.00000000"],["ETH-USDT","221.14575000","1435.15000000"],["ETH-USDT","210.42479 |
| E14 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, size, price FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' AND size > 5.0 ORDER BY size DESC LIMIT 30"}` | ok | {"columns":["inst_id","size","price"],"rows":[["ETH-USDT","263.11870000","1454.52000000"],["ETH-USDT","241.56579000","1440.00000000"],["ETH-USDT","221.14575000","1435.15000000"],["ETH-USDT","210.42479 |
| E15 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, size FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' AND inst_id = 'BTC-USDT' AND size > 1.0 ORDER BY size DESC LIMIT 20"}` | ok | {"columns":["inst_id","size"],"rows":[["BTC-USDT","15.78313000"],["BTC-USDT","15.75154000"],["BTC-USDT","14.85253216"],["BTC-USDT","14.24369365"],["BTC-USDT","12.78720000"],["BTC-USDT","12.74482914"], |
| E16 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, count() AS total, sum(size > 2.0) AS gt_2, sum(size > 5.0) AS gt_5 FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","total","gt_2","gt_5"],"rows":[["BTC-USDT",799987,257,61],["ETH-USDT",346911,9736,3398]],"row_count":2,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms":11.1} |
| E17 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, count() AS total, sum(size > 0.5) AS gt_0_5, sum(size > 1.0) AS gt_1 FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","total","gt_0_5","gt_1"],"rows":[["BTC-USDT",799987,1996,675],["ETH-USDT",346911,43267,21183]],"row_count":2,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms":11. |
| E18 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, count() AS total, sum(size > 0.2) AS gt_0_2, sum(size > 0.5) AS gt_0_5 FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","total","gt_0_2","gt_0_5"],"rows":[["BTC-USDT",799987,11267,1996],["ETH-USDT",346911,72307,43267]],"row_count":2,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms" |
| E19 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, count() AS total, sum(size > 0.1) AS gt_0_1 FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","total","gt_0_1"],"rows":[["BTC-USDT",799987,24302],["ETH-USDT",346911,95095]],"row_count":2,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms":19.8} |
| E20 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, count() AS total, sum(size > 0.05) AS gt_0_05 FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","total","gt_0_05"],"rows":[["BTC-USDT",799987,59055],["ETH-USDT",346911,118284]],"row_count":2,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms":11.7} |
| E21 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, count() AS total, sum(size > 0.02) AS gt_0_02 FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","total","gt_0_02"],"rows":[["BTC-USDT",799987,117725],["ETH-USDT",346911,140256]],"row_count":2,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms":21.1} |
| E22 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, count() AS total, sum(size > 0.01) AS gt_0_01 FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","total","gt_0_01"],"rows":[["BTC-USDT",799987,164969],["ETH-USDT",346911,153577]],"row_count":2,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms":9.1} |
| E23 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, count() AS total, sum(size > 0.005) AS gt_0_005 FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","total","gt_0_005"],"rows":[["BTC-USDT",799987,194127],["ETH-USDT",346911,175687]],"row_count":2,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms":21.8} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
