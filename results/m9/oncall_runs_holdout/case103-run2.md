# 值班报告 case103-run2

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T23:01:44Z
- 模型：qwen3.7-flash；模型调用 7 次；token 输入 88,482、输出 8,630；费用 0.0246 元；耗时 91.7 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

12-10 23:00 UTC 采集器两条连接因 pong_timeout 断开，但均在数秒到数分钟内重连恢复。断线期间产生的 6 个断档（BTC-USDT 共 5401 笔、ETH-USDT 共 2535 笔）全部通过 REST 补档补齐（fill_method=rest, status=filled），无未处理断档。对账结果待每日作业跑完后确认。

## 发现

- 2026-12-10T23:00:12Z 两条 WebSocket 连接同时因 pong_timeout 断开，随后在 23:00:13-15Z 内分别重连并恢复；之后在 00:18:34-46Z 和 00:22:43-45Z 又各发生短暂断线，均成功恢复。 〔E12〕
- 断线期间共产生 6 个断档（gaps）：BTC-USDT 3 个（from_id 1105204367→1105207897 补 3531 笔、1105237620→1105238310 补 691 笔、1105238498→1105239676 补 1179 笔），ETH-USDT 3 个（from_id 905735670→905737426 补 1757 笔、905751058→905751309 补 252 笔、905751377→905751902 补 526 笔），全部 fill_method=rest 且 status=filled，无 partial/open/error。 〔E13〕
- 断线时段（23:00 至 00:22 UTC）有 ws 来源成交 BTC-USDT 29909 笔、ETH-USDT 13698 笔，以及 rest 来源成交 BTC-USDT 2141 笔、ETH-USDT 801 笔，数据连续。 〔E11〕
- 查询 gaps FINAL WHERE status != 'filled' 返回 0 行，确认无未补齐断档。 〔E5〕

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":4.8} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | get_candles（model） | `{"exchange": "okx", "end": "2026-12-11T00:30:00Z", "inst_id": "BTC-USDT", "max_rows": 100, "start": "2026-12-10T22:30:00Z"}` | ok | {"query":{"inst_id":"BTC-USDT","exchange":"okx","start":"2026-12-10T22:30:00Z","end":"2026-12-11T00:30:00Z"},"summary":{"bars":0},"rows":[],"row_count":0,"truncated":false} |
| E9 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, dateDiff('minute', exch_ts, '2026-12-11 00:22:00') AS minutes_to_end, count() AS cnt FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 23:00:00' AND exch_ts < '2026-12-11 00:22:00' GROUP BY inst_id ORDER BY inst_id"}` | tool_error | [sql_error] ILLEGAL_TYPE_OF_ARGUMENT：A value of illegal type was provided as 3rd argument 'enddate' to function 'dateDiff'. Expected: Date[32] or DateTime[64], got: String: In scope SELECT inst_id, da |
| E10 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, count() AS cnt FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 23:00:00' AND exch_ts < '2026-12-11 00:22:00' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","cnt"],"rows":[["BTC-USDT",29909],["ETH-USDT",13698]],"row_count":2,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms":8.7} |
| E11 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, source, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-10 23:00:00' AND exch_ts < '2026-12-11 00:22:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt"],"rows":[["BTC-USDT","ws",29909],["BTC-USDT","rest",2141],["ETH-USDT","ws",13698],["ETH-USDT","rest",801]],"row_count":4,"truncated":false,"max_rows":100,"tables": |
| E12 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT ts, kind, detail FROM collector_events WHERE ts >= '2026-12-10 23:00:00' AND ts < '2026-12-11 00:30:00' ORDER BY ts"}` | ok | {"columns":["ts","kind","detail"],"rows":[["2026-12-10T23:00:12.580000Z","disconnect","pong_timeout"],["2026-12-10T23:00:13.320000Z","disconnect","pong_timeout"],["2026-12-10T23:00:13.489000Z","connec |
| E13 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, detected_at, updated_at FROM gaps FINAL WHERE detected_at >= '2026-12-10 23:00:00' AND detected_at < '2026-12-11 00:30:00' ORDER BY inst_id, detected_at"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","filled_rows","detected_at","updated_at"],"rows":[["BTC-USDT",1105204367,1105207897,"filled","rest",3531,"2026-12-10T23:00:15.721000Z","2 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
