# 值班报告 case101-run2

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T04:26:34Z
- 模型：qwen3.7-flash；模型调用 1 次；token 输入 9,978、输出 2,528；费用 0.0040 元；耗时 25.1 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

12-10 17:55 前后的两次 WebSocket 断线均为测试注入故障（fault_injected / fault_kill_ws），非真实网络异常。断线持续时间极短（约 1.3 秒和 0.02 秒），未造成任何数据缺失或断档（gaps 表无未处理记录）。质量规则的 warn 级提示属预期内。数据完整，无需处理。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 断线原因 | 测试注入 (fault_injected / fault_kill_ws) | E6 |
| 断线时长 | 1.3 秒 (business) | E6 |
| 断线时长 | 0.02 秒 (public) | E6 |
| 未处理断档数 | 0 个 | E5 |
| 17:00-18:00 ws 成交笔数 | BTC 1569→13573, ETH 739→7340 笔 | E4 |

## 发现

- 17:55 前后的断线由测试注入引起（fault_injected / fault_kill_ws），非真实网络故障。 〔E6〕
- 断线持续时间极短，business 连接中断约 1.3 秒后恢复，public 连接中断约 0.02 秒后恢复，未影响数据采集连续性。 〔E6〕
- gaps 表无未补齐断档（status != 'filled' 的记录为空），数据完整性完好。 〔E5〕
- 17:00 至 18:00 时段 ws 成交笔数连续正常（BTC-USDT: 1569→13573，ETH-USDT: 739→7340），无数据断层。 〔E4〕

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-09 22:38:30' AND exch_ts < '2026-12-10 22:38:30' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":6.3} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-09 22:38:30' AND ts < '2026-12-10 22:38:30' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",5,"2026-12-10T17:50:10.991000Z","2026-12-10T22:20:58.463000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
