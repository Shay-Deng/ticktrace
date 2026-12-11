# 值班报告 case6-run1

- 触发：daily；交易日（UTC+8）：2026-12-10；时间：2026-12-11T18:47:08Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 23,199、输出 1,662；费用 0.0060 元；耗时 18.3 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

交易日 2026-12-10 数据完整，对账通过。ws_count=0 和 ws_completeness=0.0 是预期行为，因为采集进程从 2026-12-10T17:50 UTC 才开始，而该交易日的 UTC 窗口为 2026-12-09T16:00Z 至 2026-12-10T16:00Z，实时采集尚未启动，全部成交由归档补齐（completeness=1.0）。质量规则 trades_volume_jump 失败率 0.0285%、trades_ts_disorder 失败率 0.0001%，均为 warn 级提示规则，失败率在预期范围内（万分之几），属正常波动。当前无告警触发，无断档未处理，主机无睡眠记录。

## 发现

- BTC-USDT 和 ETH-USDT 对账均通过，completeness=1.0，archive_count 与 db_count 一致 〔E1, E2〕
- ws_count=0 是预期行为：采集进程从 2026-12-10T17:50 UTC 开始，晚于该交易日 UTC 窗口结束时间 2026-12-10T16:00Z 〔E1, E2, E5, E9〕
- 质量规则 trades_volume_jump (warn) 失败率 319/1119793=0.0285%，trades_ts_disorder (warn) 失败率 1/1119793=0.0001%，均在预期范围内 〔E3〕
- 当前无 firing 或 pending 告警 〔E4〕
- 该时段内无未关闭的断档（gaps 查询为空） 〔E6〕
- 该时段内无 collector_events 记录（采集尚未开始） 〔E7〕
- 该时段内主机无睡眠记录 〔E8〕

## 观察项

- 采集进程已于 2026-12-10T17:50 UTC 开始运行，BTC-USDT 和 ETH-USDT 均有 ws 和 rest 来源的成交数据 [E9]
- 质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级提示规则，每日有少量失败属正常现象，无需干预

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-10"}` | ok | {"summary":{"day":"2026-12-10","generated_at":"2026-12-11T02:19:31+00:00","commit":"2418abb78b","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7754 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-10"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-10","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-09T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-09T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-09 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",775407,"2026-12-09T16:00:00.082000Z","2026-12-10T15:59:59.249000Z"],["ETH-USDT","archive",344386,"2026-12-09 |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-09 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.8} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-09 16:00:00' AND ts < '2026-12-10 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.3} |
| E8 | host_power_log（rule） | `{"start": "2026-12-09T16:00:00Z", "end": "2026-12-10T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-09T16:00:00Z","end":"2026-12-10T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-10 17:50:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","ws",114475,"2026-12-10T17:50:10.985000Z","2026-12-11T02:20:24.598000Z"],["BTC-USDT","rest",6066,"2026-12-10T17:52:10. |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
