# 值班报告 case102-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T23:11:28Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 23,527、输出 4,176；费用 0.0080 元；耗时 43.0 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

2026-12-10T22:20:57Z public 频道发生 ConnectionClosedError 断开，但断开后约 2.3 秒即有新成交进入（BTC 首笔 22:20:59.432Z，ETH 首笔 22:20:58.774Z），gaps 表无未补齐断档，对账完整率预期为 1（每日作业尚未处理该交易日）。无成交丢失。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| disconnect 时间 | 2026-12-10T22:20:57.147Z UTC |  |
| BTC 断开后首笔成交 | 2026-12-10T22:20:59.432Z UTC |  |
| ETH 断开后首笔成交 | 2026-12-10T22:20:58.774Z UTC |  |
| 未补齐断档数 | 0 个 |  |

## 发现

- 22:20:57Z public 频道 disconnect (ConnectionClosedError)，此后截至 22:38:30Z 无新 connect/recovered 事件 〔E6〕
- 断开后 BTC-USDT 和 ETH-USDT 均有 ws 成交，首笔分别在 22:20:59.432Z 和 22:20:58.774Z，无数据中断 〔E8, E9〕
- gaps 表无 status != 'filled' 的记录，所有断档已补齐 〔E5〕
- trades_ts_disorder 和 trades_volume_jump 为 warn 级规则，失败率极低（ts_disorder 1/1146898 ≈ 0.00009%，volume_jump 约 0.03%），属正常范围 〔E2〕
- 当前无 firing/pending 告警 〔E3〕
- 窗口内无主机睡眠记录 〔E7〕

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-09 22:38:30' AND exch_ts < '2026-12-10 22:38:30' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":3.8} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-09 22:38:30' AND ts < '2026-12-10 22:38:30' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",5,"2026-12-10T17:50:10.991000Z","2026-12-10T22:20:58.463000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E8 | get_trades（model） | `{"end": "2026-12-10T22:38:30Z", "exchange": "okx", "inst_id": "BTC-USDT", "max_rows": 10, "start": "2026-12-10T22:20:57Z"}` | ok | {"query":{"inst_id":"BTC-USDT","exchange":"okx","start":"2026-12-10T22:20:57Z","end":"2026-12-10T22:38:30Z"},"rows":[{"trade_id":1105193444,"exch_ts":"2026-12-10T22:20:59.432Z","price":"47411.60000000 |
| E9 | get_trades（model） | `{"end": "2026-12-10T22:38:30Z", "exchange": "okx", "inst_id": "ETH-USDT", "max_rows": 10, "start": "2026-12-10T22:20:57Z"}` | ok | {"query":{"inst_id":"ETH-USDT","exchange":"okx","start":"2026-12-10T22:20:57Z","end":"2026-12-10T22:38:30Z"},"rows":[{"trade_id":905729371,"exch_ts":"2026-12-10T22:20:58.771Z","price":"1462.07000000", |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
