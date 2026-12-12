# 值班报告 case101-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T04:26:59Z
- 模型：qwen3.7-flash；模型调用 1 次；token 输入 9,978、输出 3,816；费用 0.0050 元；耗时 40.0 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

12-10 17:55 前后确实发生了两次 WebSocket 断连（business 通道 fault_injected 断连约 25 秒，public 通道随后也被 kill），但这是人为注入的测试故障，非真实故障。断连期间可能有少量成交丢失，但 gaps 表无未补齐记录（[E5]），对账将在次日 UTC+8 10:00 运行后确认完整性。质量规则 warn 级失败率为万分之几，属正常范围。无需立即处理。

## 发现

- 17:55:52-17:56:17 期间 business 通道发生 fault_injected 断连，持续约 25 秒；17:56:17 public 通道也被 fault_kill_ws 终止并断连 〔E6〕
- gaps 表无未补齐断档（status != 'filled' 的记录数为 0），说明断连未造成持久性数据缺失 〔E5〕
- 主机在窗口内无睡眠记录，进程未被挂起 〔E7〕
- 当前无活跃告警 〔E3〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率分别为 0.03% 和 0.0001%，属预期之内 〔E2〕

## 观察项

- reconcile_status 查询 12-09 至 12-11 结果为空，因为每日作业尚未运行（当前 UTC+8 时间为 06:38，作业在 10:00 运行）
- 17:00 小时 BTC-USDT 1569 笔、ETH-USDT 739 笔，成交量偏低可能是正常波动或断连影响，需等对账确认

## 建议操作（只是建议，需人工确认后执行）

- 待每日作业运行后，通过 reconcile_status 确认 12-10 对账完整率是否为 1（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-09 22:38:30' AND exch_ts < '2026-12-10 22:38:30' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":6.7} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-09 22:38:30' AND ts < '2026-12-10 22:38:30' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",5,"2026-12-10T17:50:10.991000Z","2026-12-10T22:20:58.463000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
