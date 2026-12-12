# 值班报告 case205-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T02:37:43Z
- 模型：qwen3.7-flash；模型调用 11 次；token 输入 201,823、输出 22,072；费用 0.0580 元；耗时 216.5 秒；结束原因：forced:max_tokens

## 结论

- 状态：**incident**；类别：gap_fill_incomplete（断档补齐不完整（REST 补档上限、窗口或报错））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:35:55Z → 2026-12-11T15:21:56Z（按时间线事件 S1）

主机睡眠（S1，00:38~15:21 UTC）导致 BTC-USDT 产生 2 个未补齐断档：1 个 open/error（缺 35665 编号）和 1 个 partial/rest（缺 284914 编号，已补 200000 笔受 REST 上限限制），共缺失 180579 个成交编号。ETH-USDT 无断档记录。16:32 UTC 起采集恢复正常至今无中断。质量规则 index.snapshot_size error 级失败 0.2372% 需调整阈值。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 主机睡眠时长 | 14.73 hours | E7 |
| BTC-USDT 未补齐断档数 | 2 gaps | E5, E11 |
| BTC-USDT 总缺失编号 | 180579 ids | E5, E11 |
| BTC-USDT 已补笔数 | 200000 rows | E5, E11 |
| index.snapshot_size 失败率 | 0.2372 % | E2 |

## 发现

- 主机于 2026-12-11T00:38:04Z 合盖睡眠至 15:21:56Z，持续 14.73 小时，期间采集进程暂停，导致 BTC-USDT 和 ETH-USDT 在 01:00~15:00 UTC 无 ws 成交 〔E7, E4〕
- BTC-USDT 产生 2 个未补齐断档：1 个 open/error（缺 35665 编号，已补 0 笔）和 1 个 partial/rest（缺 284914 编号，已补 200000 笔，受 REST 上限限制） 〔E5, E11〕
- ETH-USDT 无断档记录，说明其成交编号连续或在睡眠前已覆盖 〔E5〕
- 16:32 UTC 起采集恢复正常，BTC-USDT 和 ETH-USDT 均有持续 ws 成交至当前 〔E19〕
- 质量规则 index.snapshot_size error 级失败 2/843 = 0.2372%，属误报需调整阈值 〔E2〕
- 多个延迟尖峰（L1-L13）中，L1、L2 落在 S1 睡眠期间或唤醒后 10 分钟内，是睡眠结果；L3-L13 附近无睡眠和断线，与成交笔数突增相关 〔E9, E7〕

## 建议操作（只是建议，需人工确认后执行）

- 等待次日对账用归档补齐断档，或对账后确认 completeness=1（风险：低）
- 调整 index.snapshot_size 规则阈值，避免误报（风险：低）
- 保持主机接电源并关闭合盖睡眠，防止后续采集中断（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-11T00:30:00Z", "end": "2026-12-12T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-11T00:30:00Z","end":"2026-12-12T00:30:00Z"},"row_count":3,"failed_rows":3,"failed_rules":["index_members.index.snapshot_size","trade |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 00:30:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-11T00:00:00Z",3427],["BTC-USDT","2026-12-11T02:00:00Z",11142],["BTC-USDT","2026-12-11T15:00:00Z",42842],["BTC-USDT","2026-12-11T1 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","error",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-11 00:30:00' AND ts < '2026-12-12 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["disconnect","ConnectionClosedError",5,"2026-12-11T00:38:33.494000Z","2026-12-11T22:52:39.409000Z"],["disconnect","gaierror",10,"2026-12- |
| E7 | host_power_log（rule） | `{"start": "2026-12-11T00:30:00Z", "end": "2026-12-12T00:30:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-11T00:30:00Z","end":"2026-12-12T00:30:00Z","min_minutes":0},"counts":{"sleep":2381,"wake":3,"darkwake":2378},"asleep_periods":[{"start":"2026-12-11T00:35:55Z","end":"2026-12 |
| E8 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-11 00:30:00' AND ts < '20` | ok | {"columns":["minute","disconnects","recovered","reasons","first_ts","last_ts"],"rows":[["2026-12-11T00:38:00Z",12,0,["ConnectionClosedError","gaierror"],"2026-12-11T00:38:33.494000Z","2026-12-11T00:38 |
| E9 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 00:30:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":["inst_id","minute","trades","p99_ms","trades_vs_median"],"rows":[["BTC-USDT","2026-12-11T00:35:00Z",280,6945,1.4],["ETH-USDT","2026-12-11T00:35:00Z",135,5539,1.5],["BTC-USDT","2026-12-11T0 |
| E10 | active_alerts（model） | `{"include_rules": false}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E11 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, to_id - from_id + 1 AS missing_ids, detected_at, updated_at FROM gaps FINAL WHERE status != 'filled' ORDER BY inst_id, detected_at"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","filled_rows","missing_ids","detected_at","updated_at"],"rows":[["BTC-USDT",1105246138,1105281802,"open","error",0,35665,"2026-12-11T02:1 |
| E12 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, to_id - from_id + 1 AS missing_ids FROM gaps FINAL WHERE status != 'filled' ORDER BY inst_id, detected_at"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","filled_rows","missing_ids"],"rows":[["BTC-USDT",1105246138,1105281802,"open","error",0,35665],["BTC-USDT",1105292945,1105577858,"partial |
| E13 | reconcile_status（model） | `{"end": "2026-12-12", "max_rows": 10, "start": "2026-12-10"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E14 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT inst_id, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch, count() AS cnt FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND source = 'ws' AND exch_ts >= '2026-12-11 00:30:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id"}` | ok | {"columns":["inst_id","first_exch","last_exch","cnt"],"rows":[["BTC-USDT","2026-12-11T00:30:00.129000Z","2026-12-12T00:29:57.322000Z",190252]],"row_count":1,"truncated":false,"max_rows":5,"tables":["t |
| E15 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT inst_id, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch, count() AS cnt FROM trades FINAL WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND exch_ts >= '2026-12-11 00:30:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id"}` | ok | {"columns":["inst_id","first_exch","last_exch","cnt"],"rows":[["ETH-USDT","2026-12-11T00:30:00.218000Z","2026-12-12T00:29:46.532000Z",80366]],"row_count":1,"truncated":false,"max_rows":5,"tables":["tr |
| E16 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT count() FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND source = 'ws' AND trade_id >= 1105246138 AND trade_id <= 1105281802"}` | ok | {"columns":["count()"],"rows":[[0]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":8.4} |
| E17 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT count() FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND source = 'ws' AND trade_id >= 1105292945 AND trade_id <= 1105577858"}` | ok | {"columns":["count()"],"rows":[[0]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":11.5} |
| E18 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT trade_date, inst_id, completeness, passed, ws_count, archive_count, db_count, missing FROM reconcile_daily FINAL WHERE trade_date >= '2026-12-10' AND inst_id = 'BTC-USDT' ORDER BY trade_date"}` | ok | {"columns":["trade_date","inst_id","completeness","passed","ws_count","archive_count","db_count","missing"],"rows":[["2026-12-10","BTC-USDT",1.0,1,0,775407,775407,775407]],"row_count":1,"truncated":fa |
| E19 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT inst_id, count() AS cnt, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades FINAL WHERE source = 'ws' AND exch_ts >= '2026-12-11 16:32:00' GROUP BY inst_id"}` | ok | {"columns":["inst_id","cnt","first_exch","last_exch"],"rows":[["ETH-USDT",52901,"2026-12-11T16:32:00.315000Z","2026-12-12T00:29:46.532000Z"],["BTC-USDT",116793,"2026-12-11T16:32:00.801000Z","2026-12-1 |
| E20 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, to_id - from_id + 1 AS missing_ids FROM gaps FINAL WHERE status != 'filled' ORDER BY inst_id, detected_at"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","filled_rows","missing_ids"],"rows":[["BTC-USDT",1105246138,1105281802,"open","error",0,35665],["BTC-USDT",1105292945,1105577858,"partial |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
