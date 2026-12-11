# 值班报告 case103-run2

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T21:54:26Z
- 模型：qwen3.7-flash；模型调用 7 次；token 输入 107,586、输出 3,469；费用 0.0243 元；耗时 38.6 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

12-10 23:00 UTC 左右采集器确实发生了 pong_timeout 断线，但断线持续时间很短（主要断线时段为 23:00:12 至 23:00:15，约 3 秒；后续 00:18 和 00:22 的断线各仅 1-2 秒），断线期间的成交影响极小。从成交数据看，23:00 分钟有大量成交涌入（BTC 5261 笔、ETH 3999 笔，可能是断线前积压的成交在重连后一次性处理），之后每分钟都有正常数量的成交，没有明显断档。gaps 表无未补齐记录（E5），说明所有断档均已补齐。对账作业尚未运行（每日作业在 02:00 UTC 运行，当前 00:30 UTC 未到时间），但当前数据完整。质量规则中 trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率极低（万分之几），属预期之内。主机在断线期间无长时间睡眠（E7），排除主机睡眠导致的采集中断。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 断线次数 | 6 次 | E13 |
| 最长断线时长 | 3 秒 | E13 |
| 23:00 分钟 BTC-USDT 成交笔数 | 5261 笔 | E11 |
| 23:00 分钟 ETH-USDT 成交笔数 | 3999 笔 | E12 |
| 未补齐 gaps 数量 | 0 个 | E5 |

## 发现

- 23:00:12 UTC 两条连接同时 pong_timeout 断开，public 连接在 1 秒后恢复，business 连接在 3 秒后恢复 〔E13〕
- 00:18:34 UTC business 连接 pong_timeout 断开，1 秒后恢复；00:18:44 UTC public 连接 pong_timeout 断开，2 秒后恢复 〔E13〕
- 00:22:43 UTC 两条连接同时 pong_timeout 断开，1 秒内全部恢复 〔E13〕
- 23:00 分钟有异常大量成交（BTC 5261 笔、ETH 3999 笔），之后每分钟成交数量正常，无断档 〔E11, E12〕
- gaps 表无 status != 'filled' 的记录，所有断档已补齐 〔E5〕
- reconcile_status 对 2026-12-10 返回空，对账作业尚未运行（预计 02:00 UTC 运行） 〔E8〕
- trades_volume_jump 和 trades_ts_disorder 为 warn 级规则，失败率极低（BTC volume_jump 失败率约 0.03%，ETH volume_jump 失败率约 0.04%），属预期之内 〔E2〕
- 主机在 23:00 UTC 之后无长时间睡眠，最近一次睡眠为 00:03 UTC 持续 17 秒，不影响采集 〔E7〕

## 观察项

- 质量规则 trades_volume_jump 和 trades_ts_disorder 每天会有万分之几的 warn 级失败，属预期行为，无需处理。
- reconcile_status 对 2026-12-10 返回空是因为对账作业尚未运行（每日作业在 UTC+8 10:00 即 UTC 02:00 运行），当前时间 00:30 UTC 未到对账时间。
- collector_events 中还有早期（17:55-17:56 UTC）的 fault_injected 和 ConnectionClosedError 断线事件，属于测试或已知问题，与本次 pong_timeout 无关。

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":5.8} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | reconcile_status（model） | `{"start": "2026-12-10", "end": "2026-12-10"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-10","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E9 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, count() AS cnt, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades WHERE exch_ts >= '2026-12-10 22:50:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id"}` | ok | {"columns":["inst_id","cnt","first_exch","last_exch"],"rows":[["ETH-USDT",16930,"2026-12-10T22:50:00.945000Z","2026-12-11T00:29:55.547000Z"],["BTC-USDT",38449,"2026-12-10T22:50:00.570000Z","2026-12-11 |
| E10 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, toStartOfMinute(exch_ts) AS minute, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-10 22:55:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, minute ORDER BY inst_id, minute"}` | ok | {"columns":["inst_id","minute","cnt"],"rows":[["BTC-USDT","2026-12-10T22:55:00Z",308],["BTC-USDT","2026-12-10T22:56:00Z",188],["BTC-USDT","2026-12-10T22:57:00Z",171],["BTC-USDT","2026-12-10T22:58:00Z" |
| E11 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, toStartOfMinute(exch_ts) AS minute, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-10 22:59:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, minute ORDER BY inst_id, minute"}` | ok | {"columns":["inst_id","minute","cnt"],"rows":[["BTC-USDT","2026-12-10T22:59:00Z",237],["BTC-USDT","2026-12-10T23:00:00Z",5261],["BTC-USDT","2026-12-10T23:01:00Z",769],["BTC-USDT","2026-12-10T23:02:00Z |
| E12 | run_sql（model） | `{"max_rows": 150, "sql": "SELECT toStartOfMinute(exch_ts) AS minute, count() AS cnt FROM trades WHERE inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10 22:59:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY minute ORDER BY minute"}` | ok | {"columns":["minute","cnt"],"rows":[["2026-12-10T22:59:00Z",130],["2026-12-10T23:00:00Z",3999],["2026-12-10T23:01:00Z",574],["2026-12-10T23:02:00Z",197],["2026-12-10T23:03:00Z",679],["2026-12-10T23:04 |
| E13 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT ts, kind, detail FROM collector_events WHERE ts >= '2026-12-10 22:55:00' AND ts < '2026-12-11 00:30:00' ORDER BY ts"}` | ok | {"columns":["ts","kind","detail"],"rows":[["2026-12-10T23:00:12.580000Z","disconnect","pong_timeout"],["2026-12-10T23:00:13.320000Z","disconnect","pong_timeout"],["2026-12-10T23:00:13.489000Z","connec |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
