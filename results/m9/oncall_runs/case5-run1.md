# 值班报告 case5-run1

- 触发：daily；交易日（UTC+8）：2026-12-08；时间：2026-12-11T22:43:18Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 73,846、输出 10,393；费用 0.0231 元；耗时 99.8 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：rule_threshold（质量规则阈值不合理导致误报）
- 严重度：**warning**（规则 info，模型 warning）
- 影响时段（UTC）：2026-12-07T16:00:00Z → 2026-12-08T16:00:00Z

2026-12-08 交易日 trades_volume_jump 规则失败 42,023 笔（日报汇总值）是规则阈值设置不合理导致的误报，不是数据质量问题。对账已通过（completeness=1.0），数据分布正常（p999=0.831，最大 15.783 为真实大额交易）。规则最高单次失败率达 2.55%，远超手册所述"万分之几正常"范围。需调高阈值以减少误报。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 对账完整率 | 1.0 | E1, E2 |
| trades_volume_jump 最高单次失败率 | 2.5554 % | E3 |
| BTC-USDT 当日成交笔数 | 799987 笔 | E5 |
| BTC-USDT size p999 | 0.831 | E9 |
| BTC-USDT size max | 15.783 | E9 |

## 发现

- 对账通过，数据完整，无断档、无主机睡眠、无连接中断 〔E1, E2, E5, E6, E7, E8〕
- trades_volume_jump 规则在多个 run 中失败，最高单次失败率 2.5554%（20443/799987），远超 warn 级规则预期的万分之几正常水平 〔E3〕
- BTC-USDT 当日成交量分布：p50=0.00021、p90=0.032、p99=0.214、p999=0.831、max=15.783，大单为分散的真实交易 〔E9, E11, E12〕
- trades_ts_disorder 仅失败 1 笔（0.0001%），属正常范围 〔E3〕

## 建议操作（只是建议，需人工确认后执行）

- trades_volume_jump 规则阈值过低，导致大量正常大额交易被误报。建议查看 config/quality.yaml 中该规则的阈值配置，根据实际数据分布（p999≈0.83）适当提高阈值，使失败率回到万分之几的正常范围。（风险：调高阈值后可能漏检真正的异常大单，建议先观察调整后几天的失败率再微调。）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-08"}` | ok | {"summary":{"day":"2026-12-08","generated_at":"2026-12-10T22:38:01+00:00","commit":"377969dc4a","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7999 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-07", "end": "2026-12-08"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-08","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",799987,"2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z"],["ETH-USDT","archive",346911,"2026-12-07 |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-07 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.5} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-07 16:00:00' AND ts < '2026-12-08 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.1} |
| E8 | host_power_log（rule） | `{"start": "2026-12-07T16:00:00Z", "end": "2026-12-08T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-07T16:00:00Z","end":"2026-12-08T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"sql": "SELECT quantile(0.5)(size) AS p50, quantile(0.9)(size) AS p90, quantile(0.99)(size) AS p99, quantile(0.999)(size) AS p999, max(size) AS max_size, count() AS total FROM trades WHERE inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'ar` | ok | {"columns":["p50","p90","p99","p999","max_size","total"],"rows":[["0.00021000","0.03199758","0.21357495","0.83082033","15.78313000",799987]],"row_count":1,"truncated":false,"max_rows":10,"tables":["tr |
| E10 | run_sql（model） | `{"sql": "SELECT count() AS cnt, size FROM trades WHERE inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' AND size > 1.0 ORDER BY size DESC LIMIT 20", "max_rows": 20}` | tool_error | [sql_error] NOT_AN_AGGREGATE：Column 'ticktrace_oncall_eval.trades.size' is not under aggregate function and not in GROUP BY keys. In query SELECT count() AS cnt, size FROM trades WHERE (inst_id = 'BTC |
| E11 | run_sql（model） | `{"sql": "SELECT size, count() AS cnt FROM trades WHERE inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' AND size > 1.0 GROUP BY size ORDER BY size DESC LIMIT 20", "max_rows": 20}` | ok | {"columns":["size","cnt"],"rows":[["15.78313000",1],["15.75154000",1],["14.85253216",1],["14.24369365",1],["12.78720000",1],["12.74482914",1],["12.21870291",1],["12.21707158",1],["10.68950193",1],["9. |
| E12 | run_sql（model） | `{"sql": "SELECT count() AS cnt, size FROM trades WHERE inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' AND size > 5.0 GROUP BY size ORDER BY size DESC LIMIT 30", "max_rows": 30}` | ok | {"columns":["cnt","size"],"rows":[[1,"15.78313000"],[1,"15.75154000"],[1,"14.85253216"],[1,"14.24369365"],[1,"12.78720000"],[1,"12.74482914"],[1,"12.21870291"],[1,"12.21707158"],[1,"10.68950193"],[1," |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
