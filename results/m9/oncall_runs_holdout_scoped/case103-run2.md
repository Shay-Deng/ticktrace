# 值班报告 case103-run2

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T04:23:47Z
- 模型：qwen3.7-flash；模型调用 7 次；token 输入 99,396、输出 8,237；费用 0.0265 元；耗时 86.2 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

12-10 23:00 UTC 两条连接因 pong_timeout 断开，但均在 3 秒内恢复。断档（BTC 5401笔 + ETH 2535笔 = 7936笔）已通过 REST 补档全部补齐，无数据缺失。主机未睡眠，非主机原因导致。质量规则 warn 级失败属预期内。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 首次断线时长 | 3 秒 | E11 |
| 断档总笔数 | 7936 笔 | E12 |
| 已补齐笔数 | 7936 笔 | E12 |

## 发现

- 2026-12-10T23:00:12Z 两条 WebSocket 连接因 pong_timeout 断开，但 public 连接在 ~1.5 秒内（23:00:13.489Z）恢复，business 连接在 ~3 秒内（23:00:15.721Z）恢复。 〔E6, E11〕
- 断线前后检测到的断档（BTC-USDT 3个共5401笔、ETH-USDT 3个共2535笔）均已通过 REST 补档补齐，status 均为 filled，无 open/partial/error 状态断档。 〔E12〕
- 23:00 之后每分钟均有 ws 成交，无数据缺失；23:00 分钟内也有 rest 来源成交（603笔），印证断档补档。 〔E4, E13〕
- 23:00 UTC 时主机未睡眠（最近 Clamshell Sleep 从 00:03:01Z 开始），断线非主机睡眠导致。 〔E7〕

## 观察项

- E2: trades_ts_disorder 和 trades_volume_jump 质量规则失败，但均为 warn 级别，按手册属预期内提示（每天万分之几失败正常），不构成事故。

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.6} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, toStartOfMinute(exch_ts) AS minute, count() AS trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 23:00:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, minute ORDER BY inst_id, minute LIMIT 50"}` | ok | {"columns":["inst_id","minute","trades"],"rows":[["BTC-USDT","2026-12-10T23:00:00Z",4658],["BTC-USDT","2026-12-10T23:01:00Z",769],["BTC-USDT","2026-12-10T23:02:00Z",506],["BTC-USDT","2026-12-10T23:03: |
| E9 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, toStartOfMinute(exch_ts) AS minute, count() AS trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 23:50:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, minute ORDER BY inst_id, minute"}` | ok | {"columns":["inst_id","minute","trades"],"rows":[["BTC-USDT","2026-12-10T23:50:00Z",146],["BTC-USDT","2026-12-10T23:51:00Z",1029],["BTC-USDT","2026-12-10T23:52:00Z",247],["BTC-USDT","2026-12-10T23:53: |
| E10 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-10 23:00:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt"],"rows":[["BTC-USDT","ws",32933],["BTC-USDT","rest",2473],["ETH-USDT","ws",14349],["ETH-USDT","rest",961]],"row_count":4,"truncated":false,"max_rows":50,"tables":[ |
| E11 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT ts, kind, detail FROM collector_events WHERE ts >= '2026-12-10 22:55:00' AND ts < '2026-12-11 00:30:00' ORDER BY ts"}` | ok | {"columns":["ts","kind","detail"],"rows":[["2026-12-10T23:00:12.580000Z","disconnect","pong_timeout"],["2026-12-10T23:00:13.320000Z","disconnect","pong_timeout"],["2026-12-10T23:00:13.489000Z","connec |
| E12 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows FROM gaps FINAL WHERE detected_at >= '2026-12-10 22:55:00' AND detected_at < '2026-12-11 00:30:00' GROUP BY inst_id, status, fill_method ORDER BY in` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows"],"rows":[["BTC-USDT","filled","rest",3,5401,5401],["ETH-USDT","filled","rest",3,2535,2535]],"row_count":2,"truncated":fa |
| E13 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, toStartOfMinute(exch_ts) AS minute, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-10 23:00:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, source, minute ORDER BY inst_id, minute, source LIMIT 30"}` | ok | {"columns":["inst_id","source","minute","cnt"],"rows":[["BTC-USDT","ws","2026-12-10T23:00:00Z",4658],["BTC-USDT","rest","2026-12-10T23:00:00Z",603],["BTC-USDT","ws","2026-12-10T23:01:00Z",769],["BTC-U |
| E14 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT trade_date, inst_id, completeness, passed, db_count, archive_count, missing FROM reconcile_daily FINAL WHERE trade_date >= '2026-12-09' AND trade_date <= '2026-12-11' ORDER BY trade_date, inst_id"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["reconcile_daily"],"elapsed_ms":3.0} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
