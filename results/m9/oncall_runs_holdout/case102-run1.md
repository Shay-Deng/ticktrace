# 值班报告 case102-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T23:09:50Z
- 模型：qwen3.7-flash；模型调用 4 次；token 输入 42,200、输出 4,495；费用 0.0120 元；耗时 46.9 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

2026-12-10T22:20:57Z 出现一次 ConnectionClosedError 导致的 WS 断线，持续约 1~2 秒后自动重连恢复。BTC-USDT 和 ETH-USDT 在该时段及之后的成交均完整入库（22:20~22:38 分别有 2,281 笔和 1,768 笔 ws 成交），无数据丢失。对账尚未运行（当日采集刚开始）、无未补齐断档、无主机睡眠、无活跃告警；质量规则 warn 级失败属日常预期。

## 发现

- 22:20:57Z 发生 ConnectionClosedError 断线，1~2 秒后恢复 〔E6, E9〕
- 断线前后 BTC/ETH 成交完整，无丢失 〔E8〕
- 无未补齐断档（gaps FINAL 为空） 〔E5〕
- 窗口内无主机睡眠 〔E7〕
- 无活跃告警 〔E3〕
- 质量规则 trades_ts_disorder / trades_volume_jump 失败率为 warn 级，属日常预期 〔E2〕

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
| E8 | run_sql（model） | `{"sql": "SELECT inst_id, source, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-10 22:20:00' AND exch_ts < '2026-12-10 22:38:30' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 20}` | ok | {"columns":["inst_id","source","cnt"],"rows":[["BTC-USDT","ws",2281],["ETH-USDT","ws",1768]],"row_count":2,"truncated":false,"max_rows":20,"tables":["trades"],"elapsed_ms":9.3} |
| E9 | run_sql（model） | `{"sql": "SELECT ts, kind, detail FROM collector_events WHERE ts >= '2026-12-10 22:20:00' ORDER BY ts", "max_rows": 20}` | ok | {"columns":["ts","kind","detail"],"rows":[["2026-12-10T22:20:57.147000Z","disconnect","ConnectionClosedError"],["2026-12-10T22:20:58.463000Z","connect","wss://ws.okx.com/ws/v5/public"],["2026-12-10T22 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
