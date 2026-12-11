# 值班报告 case101-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T21:58:32Z
- 模型：qwen3.7-flash；模型调用 1 次；token 输入 10,041、输出 1,480；费用 0.0032 元；耗时 12.5 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

12-10 17:55 前后的 WebSocket 断连是人为注入的测试故障（fault_injected/fault_kill_ws），不是真实网络问题。断连后采集器快速重连恢复，没有数据丢失，gaps 表无未补齐断档。质量规则 trades_volume_jump 和 trades_ts_disorder 的 warn 级失败率极低（约万分之三和十万分之一），属正常提示。无需处理。

## 发现

- 17:55-17:56 期间的断连是人为注入的测试故障，business 通道在 17:55:52.429Z 断开，public 通道在 17:56:17.147Z 断开 〔E6〕
- 断连后采集器快速重连，business 通道在 17:55:53.729Z 恢复，public 通道在 17:56:17.123Z 后也恢复 〔E6〕
- gaps 表没有未补齐的断档（status != 'filled' 的记录数为 0） 〔E5〕
- 17:50-22:38 期间两个交易对每小时都有 ws 成交数据，无中断 〔E4〕
- 主机在窗口内无睡眠记录，采集进程持续运行 〔E7〕
- trades_volume_jump 和 trades_ts_disorder 为 warn 级规则，失败率极低（0.033% 和 0.0001%），属正常提示 〔E2〕

## 观察项

- 实时采集从 2026-12-10 17:50 UTC 开始，此前交易日只有归档数据，reconcile_status 返回空是预期的
- 当前无 Prometheus 告警触发

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-09 22:38:30' AND exch_ts < '2026-12-10 22:38:30' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.8} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-09 22:38:30' AND ts < '2026-12-10 22:38:30' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",5,"2026-12-10T17:50:10.991000Z","2026-12-10T22:20:58.463000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
