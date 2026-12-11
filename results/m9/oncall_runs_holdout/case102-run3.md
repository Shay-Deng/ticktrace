# 值班报告 case102-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T22:00:11Z
- 模型：qwen3.7-flash；模型调用 3 次；token 输入 31,540、输出 1,286；费用 0.0073 元；耗时 17.1 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

2026-12-10T22:20:57Z BTC/ETH 采集器发生一次 ConnectionClosedError 断线，持续约 1.3 秒后自动重连并恢复（recovered at 22:20:58.902Z）。断线期间成交数据连续，无任何 gaps 产生，也未导致成交丢失。质量规则 trades_volume_jump 和 trades_ts_disorder 的少量失败为 warn 级正常波动（失败率远低于千分之一），不构成事故。

## 发现

- 22:20:57Z 发生 ConnectionClosedError 断线，1.3 秒后重连恢复，无成交缺失 〔E8〕
- 断线前后 BTC-USDT 和 ETH-USDT 成交连续，无 gaps 〔E9〕
- 当前无未补齐的 gaps（status != filled） 〔E5〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率极低，属正常波动 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-09 22:38:30' AND exch_ts < '2026-12-10 22:38:30' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":4.0} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-09 22:38:30' AND ts < '2026-12-10 22:38:30' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",5,"2026-12-10T17:50:10.991000Z","2026-12-10T22:20:58.463000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E8 | run_sql（model） | `{"sql": "SELECT kind, detail, ts FROM collector_events WHERE ts >= '2026-12-10T22:15:00' AND ts < '2026-12-10T22:30:00' ORDER BY ts", "max_rows": 20}` | ok | {"columns":["kind","detail","ts"],"rows":[["disconnect","ConnectionClosedError","2026-12-10T22:20:57.147000Z"],["connect","wss://ws.okx.com/ws/v5/public","2026-12-10T22:20:58.463000Z"],["recovered","f |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS cnt, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10T22:20:00' AND exch_ts < '2026-12-10T22:22:00' GROUP BY inst_id ORDER BY inst_id", "max_rows": 10}` | ok | {"columns":["inst_id","cnt","first_exch","last_exch"],"rows":[["BTC-USDT",124,"2026-12-10T22:20:00.562000Z","2026-12-10T22:21:59.464000Z"],["ETH-USDT",110,"2026-12-10T22:20:00.193000Z","2026-12-10T22: |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
