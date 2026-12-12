# 值班报告 case103-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T04:22:41Z
- 模型：qwen3.7-flash；模型调用 3 次；token 输入 35,589、输出 6,842；费用 0.0126 元；耗时 66.5 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

12-10 23:00 UTC 采集器因 pong_timeout 发生多次短暂断线（每次几秒至几十秒），REST 补档成功补齐全部 6 个断档（共约 7,936 笔成交），数据完整无缺失，不构成事故。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 断线次数 | 6 次 pong_timeout | E9 |
| 断档总数 | 6 个 | E10 |
| 补全成交笔数 | 7936 笔 | E10 |
| 补全方式 | rest | E10 |
| 补全状态 | 全部 filled | E10 |

## 发现

- 23:00 UTC 起两个 WebSocket 连接（public + business）因 pong_timeout 多次断开，每次断线持续 1~10 秒后自动重连恢复 〔E9〕
- 断线期间产生 6 个断档（BTC-USDT 3 个 + ETH-USDT 3 个），全部通过 REST 补档补齐，status 均为 filled 〔E10〕
- 23:00~23:30 UTC 期间 ws 成交数据连续（BTC 13,919 笔、ETH 9,336 笔），无整段缺失 〔E8〕
- 主机在断线时段无长时间睡眠，采集进程持续运行 〔E7〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率极低（分别约 0.03% 和 0.0001%），属预期之内 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- pong_timeout 频繁发生可能与网络波动有关，建议检查采集器所在主机的网络稳定性，必要时调整 WebSocket ping/pong 超时阈值（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":3.9} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, count() AS cnt FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 23:00:00' AND exch_ts < '2026-12-10 23:30:00' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","cnt"],"rows":[["BTC-USDT",13919],["ETH-USDT",9336]],"row_count":2,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":8.3} |
| E9 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT kind, detail, ts FROM collector_events WHERE ts >= '2026-12-10 22:50:00' AND ts < '2026-12-11 00:30:00' ORDER BY ts"}` | ok | {"columns":["kind","detail","ts"],"rows":[["disconnect","pong_timeout","2026-12-10T23:00:12.580000Z"],["disconnect","pong_timeout","2026-12-10T23:00:13.320000Z"],["connect","wss://ws.okx.com/ws/v5/pub |
| E10 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, detected_at, updated_at FROM gaps FINAL WHERE detected_at >= '2026-12-10 22:50:00' AND detected_at < '2026-12-11 00:30:00' ORDER BY detected_at"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","filled_rows","detected_at","updated_at"],"rows":[["BTC-USDT",1105204367,1105207897,"filled","rest",3531,"2026-12-10T23:00:15.721000Z","2 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
