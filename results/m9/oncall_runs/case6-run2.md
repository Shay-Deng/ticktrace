# 值班报告 case6-run2

- 触发：daily；交易日（UTC+8）：2026-12-10；时间：2026-12-11T21:37:42Z
- 模型：qwen3.7-flash；模型调用 1 次；token 输入 11,048、输出 1,016；费用 0.0030 元；耗时 10.1 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

交易日 2026-12-10 数据完整，对账通过（completeness=1.0，passed=true）。ws_count=0 为预期行为（采集进程于 2026-12-10T17:50 UTC 启动，晚于该交易日 UTC 窗口 2026-12-09T16:00~2026-12-10T16:00）。质量规则 trades_volume_jump（warn 级，失败率 0.0285%）和 trades_ts_disorder（warn 级，失败率 0.0001%）失败率在手册规定的正常范围内，属轻微提示。当前无告警触发。

## 发现

- BTC-USDT 和 ETH-USDT 对账均通过，completeness=1.0，数据由 archive 源完整覆盖。 〔E1, E2, E5〕
- 采集进程在该交易日窗口内未运行（ws_count=0），无 collector_events，主机无睡眠记录，符合采集启动时间晚于交易日的预期。 〔E1, E5, E7, E8〕
- trades_volume_jump（warn 级）失败率 319/1119793=0.0285%，trades_ts_disorder（warn 级）失败率 1/1119793=0.0001%，均在手册所述万分之几的正常范围内。 〔E3〕
- 当前无 Prometheus 告警触发。 〔E4〕

## 观察项

- 质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，每日有少量失败属预期，无需处理。
- 采集进程于 2026-12-10T17:50 UTC 启动，此前交易日只有归档数据，ws_count=0 为正常现象。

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
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-09 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":3.0} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-09 16:00:00' AND ts < '2026-12-10 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.2} |
| E8 | host_power_log（rule） | `{"start": "2026-12-09T16:00:00Z", "end": "2026-12-10T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-09T16:00:00Z","end":"2026-12-10T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
