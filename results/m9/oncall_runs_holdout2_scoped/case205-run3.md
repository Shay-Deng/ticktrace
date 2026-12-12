# 值班报告 case205-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T04:36:00Z
- 模型：qwen3.7-flash；模型调用 7 次；token 输入 98,333、输出 10,508；费用 0.0281 元；耗时 103.1 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**warning**（规则 warning，模型 info）

从 2026-12-11T16:32 UTC 开始的连续采集期间（至 2026-12-12T00:30 UTC），BTC-USDT 和 ETH-USDT 均有连续的 ws 成交数据，无中断或丢数据。采集期间仅发生一次短暂的网络断开（ConnectionClosedError，约 1.2 秒后自动恢复）。此前的主机睡眠（00:38~15:21）和产生的断档均在采集开始时间 16:32 之前，不影响本次值班问题的结论。

## 发现

- BTC-USDT 在采集期间有 116,793 笔 ws 成交，时间从 16:32:00 到 00:29:57 〔E10〕
- ETH-USDT 在采集期间有 52,901 笔 ws 成交，时间从 16:32:00 到 00:29:46 〔E10〕
- 采集期间 collector_events 仅记录一次短暂 disconnect（ConnectionClosedError），约 1.2 秒后 recovered 〔E11〕
- 两个未补齐的断档（trade_id 1105246138~1105577858）对应时间 02:19~15:22，在采集开始时间 16:32 之前，与本次值班问题无关 〔E17, E16〕

## 观察项

- 质量规则 index.snapshot_size（error 级）失败率 2/843=0.2372% [E2]，失败率低且非采集相关规则，不构成事故。
- trades_volume_jump 和 trades_ts_disorder 为 warn 级规则，失败属预期之内提示 [E2]。
- BTC/ETH 在 2026-12-11T01:00~02:00 和 03:00~15:00 无 ws 成交 [E4]，系主机 Clamshell Sleep（00:38~15:21）导致 [E7]，发生在采集开始时间 16:32 之前，不属于本次值班问题范围。
- BTC-USDT 有两个未补齐断档：status=open/fill_method=error（缺 35,665 编号）和 status=partial/fill_method=rest（缺 284,914 编号，已补 200,000 笔）[E5]，断档产生于主机睡眠期间，在采集开始时间 16:32 之前，由次日对账归档兜底补齐。
- 2026-12-11 交易日尚无日报生成 [E14]。
- 当前无 Prometheus 告警触发 [E3]。

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-11T00:30:00Z", "end": "2026-12-12T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-11T00:30:00Z","end":"2026-12-12T00:30:00Z"},"row_count":3,"failed_rows":3,"failed_rules":["index_members.index.snapshot_size","trade |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 00:30:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-11T00:00:00Z",3427],["BTC-USDT","2026-12-11T02:00:00Z",11142],["BTC-USDT","2026-12-11T15:00:00Z",42842],["BTC-USDT","2026-12-11T1 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","error",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-11 00:30:00' AND ts < '2026-12-12 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["disconnect","ConnectionClosedError",5,"2026-12-11T00:38:33.494000Z","2026-12-11T22:52:39.409000Z"],["disconnect","gaierror",10,"2026-12- |
| E7 | host_power_log（rule） | `{"start": "2026-12-11T00:30:00Z", "end": "2026-12-12T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-11T00:30:00Z","end":"2026-12-12T00:30:00Z","min_minutes":10},"counts":{"sleep":2381,"wake":3,"darkwake":2378},"asleep_periods":[{"start":"2026-12-11T00:38:04Z","end":"2026-1 |
| E8 | get_trades（model） | `{"end": "2026-12-12T00:30:00Z", "exchange": "okx", "inst_id": "BTC-USDT", "max_rows": 5, "start": "2026-12-11T16:32:00Z"}` | ok | {"query":{"inst_id":"BTC-USDT","exchange":"okx","start":"2026-12-11T16:32:00Z","end":"2026-12-12T00:30:00Z"},"rows":[{"trade_id":1105636749,"exch_ts":"2026-12-11T16:32:00.801Z","price":"46773.50000000 |
| E9 | get_trades（model） | `{"end": "2026-12-12T00:30:00Z", "exchange": "okx", "inst_id": "ETH-USDT", "max_rows": 5, "start": "2026-12-11T16:32:00Z"}` | ok | {"query":{"inst_id":"ETH-USDT","exchange":"okx","start":"2026-12-11T16:32:00Z","end":"2026-12-12T00:30:00Z"},"rows":[{"trade_id":905946586,"exch_ts":"2026-12-11T16:32:00.315Z","price":"1444.68000000", |
| E10 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, count() AS cnt, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades FINAL WHERE source = 'ws' AND exch_ts >= '2026-12-11 16:32:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id"}` | ok | {"columns":["inst_id","cnt","first_ts","last_ts"],"rows":[["ETH-USDT",52901,"2026-12-11T16:32:00.315000Z","2026-12-12T00:29:46.532000Z"],["BTC-USDT",116793,"2026-12-11T16:32:00.801000Z","2026-12-12T00 |
| E11 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-11 16:32:00' AND ts < '2026-12-12 00:30:00' GROUP BY kind, detail ORDER BY first_ts"}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["disconnect","ConnectionClosedError",1,"2026-12-11T22:52:39.409000Z","2026-12-11T22:52:39.409000Z"],["connect","wss://ws.okx.com/ws/v5/bu |
| E12 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, detected_at FROM gaps FINAL WHERE status != 'filled' AND inst_id = 'BTC-USDT' ORDER BY from_id"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","filled_rows","detected_at"],"rows":[["BTC-USDT",1105246138,1105281802,"open","error",0,"2026-12-11T02:19:03.404000Z"],["BTC-USDT",110529 |
| E13 | reconcile_status（model） | `{"end": "2026-12-12", "start": "2026-12-11"}` | ok | {"query":{"start":"2026-12-11","end":"2026-12-12","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E14 | daily_report（model） | `{"day": "2026-12-11"}` | tool_error | [not_found] 没有 2026-12-11 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E15 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT from_id, to_id, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id >= 1105246138 AND trade_id <= 1105577858 GROUP BY from_id, to_id"}` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier `from_id` in scope SELECT from_id, to_id, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades FINAL WHERE (inst_id = 'BTC-USD |
| E16 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, count() AS cnt, min(trade_id) AS first_id, max(trade_id) AS last_id FROM trades FINAL WHERE source = 'ws' AND exch_ts >= '2026-12-11 16:32:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id"}` | ok | {"columns":["inst_id","cnt","first_id","last_id"],"rows":[["ETH-USDT",52901,905946586,905999486],["BTC-USDT",116793,1105636749,1105753546]],"row_count":2,"truncated":false,"max_rows":10,"tables":["tra |
| E17 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id >= 1105246138 AND trade_id <= 1105577858"}` | ok | {"columns":["first_exch","last_exch"],"rows":[["2026-12-11T02:19:01.698000Z","2026-12-11T15:22:00.664000Z"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":19.0} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
