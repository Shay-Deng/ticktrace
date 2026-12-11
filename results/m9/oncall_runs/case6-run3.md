# 值班报告 case6-run3

- 触发：daily；交易日（UTC+8）：2026-12-10；时间：2026-12-11T18:47:39Z
- 模型：qwen3.7-flash；模型调用 1 次；token 输入 11,048、输出 1,418；费用 0.0033 元；耗时 15.6 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

交易日 2026-12-10 对账通过，完整率 100%。BTC-USDT 和 ETH-USDT 的实时链路（ws）当日无数据采集（ws_count=0），但归档数据完整覆盖全天成交，对账 passed=true。无未处理断档（gaps 为空）。质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率分别为 0.0285% 和 0.0001%，属预期内的轻微提示。无活跃告警。

## 发现

- BTC-USDT 和 ETH-USDT 对账通过，完整率 1.0，ws_count=0，全部由 archive 补齐。 〔E1, E2〕
- trades 表中该窗口仅有 archive 来源数据，无 ws/rest 数据。 〔E5〕
- gaps 表无未处理断档（status != 'filled'）。 〔E6〕
- collector_events 在该窗口无任何记录，无法判断实时中断原因。 〔E7〕
- host_power_log 在该窗口无睡眠/唤醒记录。 〔E8〕
- 质量规则 trades_volume_jump warn 级失败 319/1119793=0.0285%，trades_ts_disorder warn 级失败 1/1119793=0.0001%，属手册所述正常范围。 〔E3〕
- 当前无 firing 或 pending 告警。 〔E4〕

## 观察项

- 实时链路在 2026-12-10 全天无数据采集（ws_count=0），但归档完整补齐，对账通过。建议排查采集进程为何当日未运行（无 collector_events 记录，也无主机睡眠记录，可能为进程停止或配置问题）。
- 质量规则 trades_volume_jump 和 trades_ts_disorder 每日均有少量 warn 级失败，失败率极低，属预期行为，无需处理。

## 建议操作（只是建议，需人工确认后执行）

- 排查 2026-12-10 实时链路无数据的原因：检查采集进程是否正常运行、是否有网络中断、主机是否关机或重启。可执行 ticktrace collector status 查看进程状态。（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-10"}` | ok | {"summary":{"day":"2026-12-10","generated_at":"2026-12-11T02:19:31+00:00","commit":"2418abb78b","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7754 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-10"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-10","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-09T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-09T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-09 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",775407,"2026-12-09T16:00:00.082000Z","2026-12-10T15:59:59.249000Z"],["ETH-USDT","archive",344386,"2026-12-09 |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-09 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.7} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-09 16:00:00' AND ts < '2026-12-10 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.0} |
| E8 | host_power_log（rule） | `{"start": "2026-12-09T16:00:00Z", "end": "2026-12-10T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-09T16:00:00Z","end":"2026-12-10T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
