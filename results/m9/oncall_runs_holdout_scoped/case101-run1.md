# 值班报告 case101-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T04:25:59Z
- 模型：qwen3.7-flash；模型调用 1 次；token 输入 9,977、输出 3,328；费用 0.0047 元；耗时 34.7 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

12-10 17:55 前后的 WebSocket 断连是 fault_injected 注入的测试故障，非真实网络问题。断连时间仅数秒，已自动恢复；gaps 表无未补齐断档，每小时成交数据连续，无数据丢失。无需处理。

## 发现

- collector_events 显示 business 连接在 17:55:52Z 被 fault_kill_ws 触发后 disconnect (fault_injected)，17:55:53Z 即 recovered；public 连接在 17:56:17Z 被 fault_kill_ws 触发后 disconnect (ConnectionClosedError)，也很快 recovered。 〔E6〕
- gaps 表查询无未补齐断档（status != 'filled' 的记录数为 0），所有断连对应的断档均已处理。 〔E5〕
- trades 按小时统计显示 17:00-22:00 每个小时 BTC-USDT 和 ETH-USDT 均有成交数据，无缺失时段。 〔E4〕
- host_power_log 显示窗口内主机无睡眠记录，采集进程持续运行。 〔E7〕
- active_alerts 无 firing 或 pending 告警。 〔E3〕

## 观察项

- 质量规则 trades_ts_disorder (1/1146898 失败) 和 trades_volume_jump (379/1146898 ≈ 0.033% 失败) 均为 warn 级别，失败率在预期范围内，属正常提示。
- reconcile_status 在 2026-12-09 至 2026-12-11 无记录，因实时采集于 2026-12-10 17:50 UTC 才开始，首日对账尚未完成，属预期状态。

## 建议操作（只是建议，需人工确认后执行）

- 确认 fault_injected 断连是否为计划内测试，如非计划需排查注入源（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-09 22:38:30' AND exch_ts < '2026-12-10 22:38:30' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.3} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-09 22:38:30' AND ts < '2026-12-10 22:38:30' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",5,"2026-12-10T17:50:10.991000Z","2026-12-10T22:20:58.463000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
