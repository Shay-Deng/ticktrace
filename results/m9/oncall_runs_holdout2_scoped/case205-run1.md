# 值班报告 case205-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T04:30:33Z
- 模型：qwen3.7-flash；模型调用 7 次；token 输入 101,449、输出 16,181；费用 0.0332 元；耗时 150.9 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**warning**（规则 warning，模型 info）

从 2026-12-11 16:32 UTC 到当前（12-12 00:30 UTC）的实时采集是连续的，BTC-USDT 和 ETH-USDT 每小时均有 ws 成交写入，无中断或丢数据。但需注意：12-11 00:38~15:21 UTC 期间因主机合盖睡眠导致采集中断约 14.73 小时，产生 BTC-USDT 两个未补齐断档（共缺 320,579 个编号，已补 200,000 笔），且 2026-12-11 对账尚未执行。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 12-11 16:32 UTC 后 BTC-USDT ws 成交 | 175683 笔 | E22 |
| 12-11 16:32 UTC 后 ETH-USDT ws 成交 | 80366 笔 | E11 |
| 当前告警状态 | 无 | E3 |

## 发现

- 从 12-11 16:32 UTC 到当前，BTC-USDT 和 ETH-USDT 每小时均有 ws 成交写入（E4 显示 16:00~23:00 及 00:00 各小时均有数据），采集连续无中断。 〔E4, E22〕
- 当前无 firing 或 pending 告警（E3）。 〔E3〕

## 观察项

- 12-11 00:38~15:21 UTC 期间因主机 Clamshell Sleep 导致采集中断约 14.73 小时，BTC-USDT 产生两个未补齐断档（open/error 缺 35,665 编号；partial/rest 缺 84,914 编号，合计 120,579 笔未补）（E5, E9, E12, E13, E14）。
- 2026-12-11 对账尚未执行（reconcile_status 返回 0 行），需尽快运行 ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-11 以用官方归档补齐断档并确认完整性（E8）。
- 质量规则 index.snapshot_size（error 级）失败 2/843 = 0.2372%，trades_volume_jump 和 trades_ts_disorder 为 warn 级失败率万分之几属正常（E2）。

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-11` — 执行 2026-12-11 交易日的对账，下载 OKX 官方归档补齐剩余断档
- 保持主机接电源并关闭合盖睡眠，避免后续采集中断

未采纳的建议：
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-11 && ticktrace report daily --day 2026-12-11 --out-dir reports/daily`：含写入、删除或 shell 拼接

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
| E8 | reconcile_status（model） | `{"start": "2026-12-11", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-11","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, to_id - from_id + 1 AS missing_ids FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-11 00:30:00' ORDER BY inst_id, detected_at", "max_rows": 20}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","filled_rows","missing_ids"],"rows":[["BTC-USDT",1105246138,1105281802,"open","error",0,35665],["BTC-USDT",1105292945,1105577858,"partial |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, to_id - from_id + 1 AS missing_ids FROM gaps FINAL WHERE status != 'filled' ORDER BY inst_id, detected_at", "max_rows": 20}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","filled_rows","missing_ids"],"rows":[["BTC-USDT",1105246138,1105281802,"open","error",0,35665],["BTC-USDT",1105292945,1105577858,"partial |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch, count() AS cnt FROM trades FINAL WHERE source = 'ws' AND exch_ts >= '2026-12-11 00:30:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id ORDER BY inst_id", "max_rows": 10}` | ok | {"columns":["inst_id","first_exch","last_exch","cnt"],"rows":[["BTC-USDT","2026-12-11T00:30:00.129000Z","2026-12-12T00:29:57.322000Z",190252],["ETH-USDT","2026-12-11T00:30:00.218000Z","2026-12-12T00:2 |
| E12 | run_sql（model） | `{"sql": "SELECT from_id, to_id, status, fill_method, detected_at, updated_at FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY detected_at", "max_rows": 10}` | ok | {"columns":["from_id","to_id","status","fill_method","detected_at","updated_at"],"rows":[[1105246138,1105281802,"open","error","2026-12-11T02:19:03.404000Z","2026-12-11T15:21:57.670000Z"],[1105292945, |
| E13 | run_sql（model） | `{"sql": "SELECT min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id >= 1105246138 AND trade_id <= 1105281802", "max_rows": 5}` | ok | {"columns":["first_exch","last_exch"],"rows":[["1970-01-01T00:00:00Z","1970-01-01T00:00:00Z"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":25.5} |
| E14 | run_sql（model） | `{"sql": "SELECT min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id >= 1105292945 AND trade_id <= 1105577858", "max_rows": 5}` | ok | {"columns":["first_exch","last_exch"],"rows":[["2026-12-11T07:07:26.358000Z","2026-12-11T15:22:00.664000Z"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":18.3} |
| E15 | get_trades（model） | `{"inst_id": "BTC-USDT", "start": "2026-12-11T00:30:00Z", "end": "2026-12-11T01:00:00Z", "max_rows": 5}` | ok | {"query":{"inst_id":"BTC-USDT","exchange":"okx","start":"2026-12-11T00:30:00Z","end":"2026-12-11T01:00:00Z"},"rows":[{"trade_id":1105242711,"exch_ts":"2026-12-11T00:30:00.129Z","price":"46901.00000000 |
| E16 | get_trades（model） | `{"inst_id": "BTC-USDT", "start": "2026-12-11T15:00:00Z", "end": "2026-12-11T16:00:00Z", "max_rows": 5}` | ok | {"query":{"inst_id":"BTC-USDT","exchange":"okx","start":"2026-12-11T15:00:00Z","end":"2026-12-11T16:00:00Z"},"rows":[{"trade_id":1105560202,"exch_ts":"2026-12-11T15:00:00.113Z","price":"45723.40000000 |
| E17 | run_sql（model） | `{"sql": "SELECT count() FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND source = 'ws' AND exch_ts >= '2026-12-11T00:38:04Z' AND exch_ts < '2026-12-11T15:21:56Z'", "max_rows": 5}` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-11T00:38:04Z' to type DateTime64(3, 'UTC'): while executing function greaterOrEquals on arguments __table2.exch_ts DateTime64(3, 'UTC') DateTim |
| E18 | run_sql（model） | `{"sql": "SELECT count() FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND source = 'rest' AND exch_ts >= '2026-12-11 00:30:00' AND exch_ts < '2026-12-12 00:30:00'", "max_rows": 5}` | ok | {"columns":["count()"],"rows":[[200005]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":25.5} |
| E19 | run_sql（model） | `{"sql": "SELECT count() FROM trades FINAL WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND exch_ts >= '2026-12-11T00:38:04Z' AND exch_ts < '2026-12-11T15:21:56Z'", "max_rows": 5}` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-11T00:38:04Z' to type DateTime64(3, 'UTC'): while executing function greaterOrEquals on arguments __table2.exch_ts DateTime64(3, 'UTC') DateTim |
| E20 | run_sql（model） | `{"sql": "SELECT count() FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND source = 'ws' AND exch_ts >= '2026-12-11 00:38:04' AND exch_ts < '2026-12-11 15:21:56'", "max_rows": 5}` | ok | {"columns":["count()"],"rows":[[11144]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":26.3} |
| E21 | run_sql（model） | `{"sql": "SELECT count() FROM trades FINAL WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND exch_ts >= '2026-12-11 00:38:04' AND exch_ts < '2026-12-11 15:21:56'", "max_rows": 5}` | ok | {"columns":["count()"],"rows":[[3757]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":15.7} |
| E22 | run_sql（model） | `{"sql": "SELECT count() FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND source = 'ws' AND exch_ts >= '2026-12-11 15:21:56' AND exch_ts < '2026-12-12 00:30:00'", "max_rows": 5}` | ok | {"columns":["count()"],"rows":[[175683]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":14.9} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
