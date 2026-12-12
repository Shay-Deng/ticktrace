# 值班报告 case103-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T04:25:14Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 22,488、输出 4,442；费用 0.0081 元；耗时 43.6 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

2026-12-10T23:00:12Z 左右两条 WebSocket 连接因 pong_timeout 断开，产生断档 BTC-USDT 3,531 笔、ETH-USDT 1,757 笔。断档已在检测到后 18~30 秒内通过 REST 补档补齐（status=filled, fill_method=rest），数据完整无缺失。后续 00:18-00:22 因主机短暂 Clamshell Sleep 又产生少量断档，同样已 REST 补齐。质量规则 warn 级失败属正常范围。

## 发现

- 23:00 UTC pong_timeout 断线产生两个 gap，均已通过 REST 补档补齐 〔E6, E8〕
- BTC-USDT gap 3,531 笔，从 23:00:15Z 检测到 23:00:33Z 补齐；ETH-USDT gap 1,757 笔，从 23:00:15Z 检测到 23:00:45Z 补齐 〔E8〕
- 当前无未补齐的断档（status != 'filled' 的 gaps 为空） 〔E5〕
- 23:00 小时段 ws 成交数量正常，无整小时缺失 〔E4〕
- 断线时主机未睡眠，为网络层 pong_timeout 导致 〔E7〕

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":6.0} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, detected_at, updated_at FROM gaps FINAL WHERE detected_at >= '2026-12-10 22:00:00' AND detected_at < '2026-12-11 01:00:00' ORDER BY detected_at"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","detected_at","updated_at"],"rows":[["BTC-USDT",1105204367,1105207897,"filled","rest","2026-12-10T23:00:15.721000Z","2026-12-10T23:00:33. |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
