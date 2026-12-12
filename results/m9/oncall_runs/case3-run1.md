# 值班报告 case3-run1

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-12T02:01:12Z
- 模型：qwen3.7-flash；模型调用 7 次；token 输入 135,523、输出 14,217；费用 0.0385 元；耗时 138.3 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：gap_fill_incomplete（断档补齐不完整（REST 补档上限、窗口或报错））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:35:55Z → 2026-12-11T15:21:56Z（按时间线事件 S2）

BTC-USDT 存在两个未补齐的断档（一个 open/error 缺 35665 笔，一个 partial/rest 缺 84914 笔），GapNotFilled 告警持续触发。根因是主机 S2 睡眠（14.77 小时）导致采集进程暂停，REST 补档受限于每断档最多 200000 笔的上限和补档出错未能完全补齐。但每日对账已通过（completeness=1.0），归档数据已兜底补齐所有缺失成交，数据最终完整。需执行 reconcile 命令手动补齐断档或等待次日对账自动处理。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 未补齐断档数量 | 2 个 |  |
| 断档 1 缺失笔数 | 35665 笔 |  |
| 断档 2 缺失笔数 | 284914 笔 |  |
| 断档 2 已补笔数 | 200000 笔 |  |
| 断档 2 剩余未补笔数 | 84914 笔 |  |
| 主机 S2 睡眠时长 | 14.77 小时 |  |
| 对账完整率 | 1.0 |  |

## 发现

- BTC-USDT 有两个未补齐的断档：断档 1（from_id=1105246138, to_id=1105281802）status=open, fill_method=error，缺 35665 笔，已补 0 笔；断档 2（from_id=1105292945, to_id=1105577858）status=partial, fill_method=rest，缺 284914 笔，已补 200000 笔，剩余 84914 笔未补。 〔E5, E12〕
- 两个断档的成交时间均落在主机 S2 睡眠期间（2026-12-11T00:35:55Z → 15:21:56Z），断档 1 成交时间 00:38:05Z→02:19:01Z，断档 2 成交时间 07:07:26Z→15:22:00Z。 〔E7, E13〕
- REST 补档对断档 2 只补了 200000 笔（达到每断档上限），断档 1 补档过程出错（fill_method=error）。 〔E5, E12〕
- 2026-12-10 交易日 BTC-USDT 对账已通过，completeness=1.0，archive_count=db_count=775407，归档数据已补齐所有缺失成交。 〔E1, E11〕
- GapNotFilled 告警在 2026-12-11T15:52:01Z 触发，当前值 84914.0（对应断档 2 的剩余未补笔数），持续 30 分钟后触发。 〔E3, E14〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-11` — 执行 reconcile 命令下载官方归档并补齐断档，然后运行 quality 和 report 命令完成当日作业。

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"GapNotFilled","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":84914.0,"threshold":{"op":">","value":0},"for_s":1800,"active_at":" |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","error",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 16:00:00' AND ts < '2026-12-11 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",10,"2026-12-10T17:50:10.991000Z","2026-12-11T15:22:00.616000Z"],["connect","wss://ws.okx.com/ws |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z","min_minutes":0},"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:03:01Z","end":"2026-12 |
| E8 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 16:00:00' AND ts < '20` | ok | {"columns":["minute","disconnects","recovered","reasons","first_ts","last_ts"],"rows":[["2026-12-10T17:55:00Z",1,1,["fault_injected"],"2026-12-10T17:55:52.429000Z","2026-12-10T17:55:53.729000Z"],["202 |
| E9 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":["inst_id","minute","trades","p99_ms","trades_vs_median"],"rows":[["ETH-USDT","2026-12-10T17:50:00Z",76,1519,0.8],["BTC-USDT","2026-12-10T18:06:00Z",394,1039,1.6],["ETH-USDT","2026-12-10T18 |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id, status", "max_rows": 50}` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows"],"rows":[["BTC-USDT","open","error",1,35665,0],["BTC-USDT","partial","rest",1,284914,200000]],"row_count":2,"truncated": |
| E11 | reconcile_status（model） | `{"start": "2026-12-10", "end": "2026-12-12", "inst_id": "BTC-USDT"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":"BTC-USDT","passed":null},"row_count":1,"passed":1,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","arch |
| E12 | run_sql（model） | `{"sql": "SELECT from_id, to_id, detected_at, status, fill_method, filled_rows FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY detected_at", "max_rows": 10}` | ok | {"columns":["from_id","to_id","detected_at","status","fill_method","filled_rows"],"rows":[[1105246138,1105281802,"2026-12-11T02:19:03.404000Z","open","error",0],[1105292945,1105577858,"2026-12-11T15:2 |
| E13 | run_sql（model） | `{"sql": "SELECT from_id, to_id, detected_at, status, fill_method, filled_rows, (SELECT min(exch_ts) FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id >= from_id) AS first_trade_time, (SELECT max(exch_ts) FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id <= to_id) AS last_trade_time F` | ok | {"columns":["from_id","to_id","detected_at","status","fill_method","filled_rows","first_trade_time","last_trade_time"],"rows":[[1105246138,1105281802,"2026-12-11T02:19:03.404000Z","open","error",0,"20 |
| E14 | active_alerts（model） | `{"include_rules": false}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"GapNotFilled","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":84914.0,"threshold":{"op":">","value":0},"for_s":1800,"active_at":" |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
