# 值班报告 case102-run2

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T21:59:38Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 107,030、输出 2,744；费用 0.0236 元；耗时 32.9 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

2026-12-10T22:20:57Z 左右 BTC-USDT 和 ETH-USDT 的 WebSocket 连接断开约 1 秒（ConnectionClosedError），于 22:20:58Z 恢复。断线期间无成交产生，断线前后 trade_id 完全连续，两个交易对均无丢单。当前无活跃告警，无未处理断档。

## 发现

- 2026-12-10T22:20:57Z 发生一条 disconnect 事件（detail=ConnectionClosedError），2026-12-10T22:20:58Z 恢复（recovered），断线持续约 1 秒。 〔E6〕
- 断线窗口 22:20:57-22:20:58 UTC 内 BTC-USDT 和 ETH-USDT 均无成交记录（row_count=0）。 〔E12〕
- 断线前后 trade_id 连续：BTC-USDT 断线前最后 id=1105193443、断线后第一个 id=1105193444；ETH-USDT 断线前最后 id=905729370、断线后第一个 id=905729371。无缺失笔数。 〔E13, E14〕
- gaps 表中无 status != 'filled' 的记录，所有断档均已补齐。 〔E5〕
- 当前无活跃告警。 〔E3〕

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-09 22:38:30' AND exch_ts < '2026-12-10 22:38:30' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":4.1} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-09 22:38:30' AND ts < '2026-12-10 22:38:30' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",5,"2026-12-10T17:50:10.991000Z","2026-12-10T22:20:58.463000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E8 | get_trades（model） | `{"end": "2026-12-10T22:22:00Z", "exchange": "okx", "inst_id": "BTC-USDT", "max_rows": 50, "start": "2026-12-10T22:19:00Z"}` | ok | {"query":{"inst_id":"BTC-USDT","exchange":"okx","start":"2026-12-10T22:19:00Z","end":"2026-12-10T22:22:00Z"},"rows":[{"trade_id":1105193321,"exch_ts":"2026-12-10T22:19:03.336Z","price":"47397.90000000 |
| E9 | get_trades（model） | `{"end": "2026-12-10T22:22:00Z", "exchange": "okx", "inst_id": "ETH-USDT", "max_rows": 50, "start": "2026-12-10T22:19:00Z"}` | ok | {"query":{"inst_id":"ETH-USDT","exchange":"okx","start":"2026-12-10T22:19:00Z","end":"2026-12-10T22:22:00Z"},"rows":[{"trade_id":905729295,"exch_ts":"2026-12-10T22:19:03.648Z","price":"1462.16000000", |
| E10 | get_trades（model） | `{"end": "2026-12-10T22:21:30Z", "exchange": "okx", "inst_id": "BTC-USDT", "max_rows": 30, "start": "2026-12-10T22:20:45Z"}` | ok | {"query":{"inst_id":"BTC-USDT","exchange":"okx","start":"2026-12-10T22:20:45Z","end":"2026-12-10T22:21:30Z"},"rows":[{"trade_id":1105193429,"exch_ts":"2026-12-10T22:20:45.829Z","price":"47413.60000000 |
| E11 | get_trades（model） | `{"end": "2026-12-10T22:21:30Z", "exchange": "okx", "inst_id": "ETH-USDT", "max_rows": 30, "start": "2026-12-10T22:20:45Z"}` | ok | {"query":{"inst_id":"ETH-USDT","exchange":"okx","start":"2026-12-10T22:20:45Z","end":"2026-12-10T22:21:30Z"},"rows":[{"trade_id":905729364,"exch_ts":"2026-12-10T22:20:45.902Z","price":"1462.21000000", |
| E12 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, count() AS cnt FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 22:20:57' AND exch_ts < '2026-12-10 22:20:58' GROUP BY inst_id"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":5.1} |
| E13 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, max(trade_id) AS last_before FROM trades WHERE source = 'ws' AND exch_ts < '2026-12-10 22:20:57' GROUP BY inst_id"}` | ok | {"columns":["inst_id","last_before"],"rows":[["ETH-USDT",905729370],["BTC-USDT",1105193443]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":13.8} |
| E14 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, min(trade_id) AS first_after FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 22:20:58' GROUP BY inst_id"}` | ok | {"columns":["inst_id","first_after"],"rows":[["ETH-USDT",905729371],["BTC-USDT",1105193444]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":9.1} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
