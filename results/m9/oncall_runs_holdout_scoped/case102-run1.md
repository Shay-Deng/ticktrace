# 值班报告 case102-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T04:27:39Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 20,462、输出 3,943；费用 0.0072 元；耗时 38.5 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

2026-12-10T22:20:57Z 确实发生了一次 ConnectionClosedError 导致的 WS 连接断开，但断线仅持续约 1~2 秒，在 22:20:58Z 即重新连接并恢复（[E6]）。断线后采集正常继续，22:20:57~23:00 区间 BTC-USDT 写入 2229 笔 ws 成交、ETH-USDT 写入 1719 笔（[E8]）。无未补齐断档（[E5]），主机未睡眠（[E7]）。质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率分别为 0.033% 和 0.00009%，属预期之内（[E2]）。本次断线未造成成交丢失。

## 发现

- 22:20:57Z 发生 ConnectionClosedError 断线，约 1 秒后重连并 recovered 〔E6〕
- 断线后成交正常写入，22:20:57~23:00 区间 BTC 2229 笔、ETH 1719 笔 〔E8〕
- 无未补齐断档（gaps 中 status != 'filled' 的记录为空） 〔E5〕
- 主机在 22:38:30Z 前后 24 小时窗口内无睡眠记录 〔E7〕
- trades_volume_jump 和 trades_ts_disorder 为 warn 级规则，失败率极低（0.033% 和 0.00009%），属预期提示 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-09 22:38:30' AND exch_ts < '2026-12-10 22:38:30' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":3.4} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-09 22:38:30' AND ts < '2026-12-10 22:38:30' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",5,"2026-12-10T17:50:10.991000Z","2026-12-10T22:20:58.463000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E8 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, count() AS cnt FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 22:20:57' AND exch_ts < '2026-12-10 23:00:00' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","cnt"],"rows":[["BTC-USDT",2229],["ETH-USDT",1719]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":14.2} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
