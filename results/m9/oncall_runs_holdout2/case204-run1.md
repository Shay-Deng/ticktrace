# 值班报告 case204-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T02:46:33Z
- 模型：qwen3.7-flash；模型调用 4 次；token 输入 74,009、输出 7,165；费用 0.0205 元；耗时 74.3 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**warning**（规则 warning，模型 info）

2026-12-11 22:52 UTC 的断线（D6，ConnectionClosedError）持续仅 1 秒，采集进程在 22:52:40 即恢复连接。断档（trade_id 1105724002–1105724006，共 5 笔）已被 REST 补档自动补齐（status=filled）。BTC-USDT 和 ETH-USDT 在该时段前后成交连续，无数据丢失，无需处理。

## 发现

- D6 断线发生在 22:52:39–22:52:40 UTC，原因 ConnectionClosedError，断开 1 次后 1 秒内恢复。 〔E8, E10, E11〕
- BTC-USDT 和 ETH-USDT 在 22:50–22:54 UTC 每分钟均有成交，trade_id 序列连续，无缺失。 〔E10〕
- 断档 gap (from_id=1105724002, to_id=1105724006, 5 笔) 已在 22:52:40 恢复后立即被 REST 补档标记为 filled，已补 5 笔。 〔E11〕

## 观察项

- 质量规则 index.snapshot_size（error 级）失败率 2/843 = 0.2372%（E2），但触发时间 2026-12-11T16:40:12Z 与本次 22:52 断线无关，属于其他日期的观察项。
- BTC-USDT 和 ETH-USDT 在 2026-12-11T01:00–02:00 UTC 及 03:00–15:00 UTC 无 ws 成交（E4），系主机睡眠 S1/S2 期间采集进程暂停所致，非本次断线造成。
- BTC-USDT 有 2 个未补齐断档：status=open/fill_method=error（缺 35665 笔）和 status=partial/fill_method=rest（缺 284914 笔，已补 200000 笔）（E5），这些断档检测于 02:19 和 15:22 UTC，与本次 22:52 断线无关。
- 当前无告警触发（E3），对账通过（E1）。

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T23:05:00Z", "end": "2026-12-11T23:05:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T23:05:00Z","end":"2026-12-11T23:05:00Z"},"row_count":3,"failed_rows":3,"failed_rules":["index_members.index.snapshot_size","trade |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 23:05:00' AND exch_ts < '2026-12-11 23:05:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T23:00:00Z",16401],["BTC-USDT","2026-12-11T00:00:00Z",12692],["BTC-USDT","2026-12-11T02:00:00Z",11142],["BTC-USDT","2026-12-11T |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","error",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 23:05:00' AND ts < '2026-12-11 23:05:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["disconnect","pong_timeout",4,"2026-12-11T00:18:34.997000Z","2026-12-11T00:22:43.766000Z"],["connect","wss://ws.okx.com/ws/v5/business",5 |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T23:05:00Z", "end": "2026-12-11T23:05:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T23:05:00Z","end":"2026-12-11T23:05:00Z","min_minutes":0},"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:03:01Z","end":"2026-12 |
| E8 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 23:05:00' AND ts < '20` | ok | {"columns":["minute","disconnects","recovered","reasons","first_ts","last_ts"],"rows":[["2026-12-11T00:18:00Z",2,2,["pong_timeout"],"2026-12-11T00:18:34.997000Z","2026-12-11T00:18:46.345000Z"],["2026- |
| E9 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 23:05:00' AND exch_ts < '2026-12-11 23:05:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":["inst_id","minute","trades","p99_ms","trades_vs_median"],"rows":[["BTC-USDT","2026-12-10T23:57:00Z",806,1090,3.8],["ETH-USDT","2026-12-10T23:57:00Z",627,1094,6.7],["BTC-USDT","2026-12-11T0 |
| E10 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, toStartOfMinute(exch_ts) AS minute, count() AS n, min(trade_id) AS first_id, max(trade_id) AS last_id FROM trades WHERE exch_ts >= '2026-12-11 22:50:00' AND exch_ts < '2026-12-11 22:55:00' GROUP BY inst_id, minute ORDER BY inst_id, minute"}` | ok | {"columns":["inst_id","minute","n","first_id","last_id"],"rows":[["BTC-USDT","2026-12-11T22:50:00Z",1085,1105722545,1105723629],["BTC-USDT","2026-12-11T22:51:00Z",226,1105723630,1105723855],["BTC-USDT |
| E11 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, detected_at, updated_at FROM gaps FINAL WHERE detected_at >= '2026-12-11 22:50:00' AND detected_at < '2026-12-11 22:55:00' ORDER BY detected_at"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","detected_at","updated_at"],"rows":[["BTC-USDT",1105724002,1105724006,"filled","rest","2026-12-11T22:52:40.639000Z","2026-12-11T22:52:45. |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
