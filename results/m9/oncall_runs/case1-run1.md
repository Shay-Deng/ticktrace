# 值班报告 case1-run1

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T18:39:49Z
- 模型：qwen3.7-flash；模型调用 13 次；token 输入 202,258、输出 3,485；费用 0.0432 元；耗时 50.1 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

2026-12-11 凌晨到下午 BTC、ETH 实时采集中断的原因是主机睡眠（Clamshell Sleep）。主机从 2026-12-11T00:38:04Z 开始睡眠，到 2026-12-11T15:21:56Z 唤醒，持续约 14.73 小时。睡眠期间采集进程暂停，导致 BTC-USDT 和 ETH-USDT 在这段时间内没有实时（ws）成交。BTC-USDT 有两个未补齐断档（open/error 35665 笔，partial/rest 剩余 84914 笔），告警 GapNotFilled 因此触发。每日对账完成后，缺失的实时成交将由归档数据补齐。建议保持接电源并关闭合盖睡眠，以避免类似情况。

## 发现

- 主机在 2026-12-11T00:38:04Z 进入 Clamshell Sleep，直到 2026-12-11T15:21:56Z 才唤醒，持续约 14.73 小时。睡眠期间采集进程暂停，不采集也不记录断线事件。 〔E7〕
- BTC-USDT 和 ETH-USDT 在 2026-12-11T01:00:00Z 到 2026-12-11T15:00:00Z 之间没有实时（ws）成交，与主机睡眠时段一致。 〔E4, E9〕
- collector_events 显示最后的事件是 2026-12-11T00:38:34.692Z 的 gaierror 断线，之后直到主机唤醒（15:21:56Z）都没有任何事件，证实采集进程在睡眠期间未运行。 〔E10, E11〕
- BTC-USDT 有两个未补齐断档：open/error（35665 个缺失编号，已补 0 笔）和 partial/rest（284914 个缺失编号，已补 200000 笔，剩余 84914 笔）。告警值 84914.0 对应 partial/rest 断档的剩余缺失笔数。 〔E5, E12, E15〕
- 2026-12-11 这一天还没有对账记录，说明每日作业还没有处理这一天。对账完成后，缺失的实时成交将由归档数据补齐。 〔E13〕
- trades_volume_jump 和 trades_ts_disorder 是 warn 级规则，2026-12-10 的失败率分别为 319/1119793（约 0.029%）和 1/1119793（约 0.00009%），属于正常范围，不是事故。 〔E19〕

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"GapNotFilled","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":84914.0,"threshold":{"op":">","value":0},"for_s":1800,"active_at":" |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","error",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 16:00:00' AND ts < '2026-12-11 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",10,"2026-12-10T17:50:10.991000Z","2026-12-11T15:22:00.616000Z"],["connect","wss://ws.okx.com/ws |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z","min_minutes":10},"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:38:04Z","end":"2026-1 |
| E8 | catalog（model） | `{}` | ok | {"crypto":[{"exchange":"okx","inst_id":"BTC-USDT","trades_first":"2026-12-07T16:00:00.113Z","trades_last":"2026-12-11T15:59:59.149Z","candles_first":"2026-12-07T16:00:00Z","candles_last":"2026-12-10T1 |
| E9 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, hour ORDER BY inst_id, hour"}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-11T00:00:00Z",12692],["BTC-USDT","2026-12-11T02:00:00Z",11142],["BTC-USDT","2026-12-11T15:00:00Z",42842],["ETH-USDT","2026-12-11T |
| E10 | run_sql（model） | `{"max_rows": 30, "sql": "SELECT ts, kind, detail FROM collector_events WHERE ts >= '2026-12-11 00:00:00' AND ts < '2026-12-11 16:00:00' ORDER BY ts"}` | ok | {"columns":["ts","kind","detail"],"rows":[["2026-12-11T00:18:34.997000Z","disconnect","pong_timeout"],["2026-12-11T00:18:36.096000Z","connect","wss://ws.okx.com/ws/v5/business"],["2026-12-11T00:18:36. |
| E11 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT ts, kind, detail FROM collector_events WHERE ts >= '2026-12-11 00:38:04' AND ts < '2026-12-11 15:21:56' ORDER BY ts"}` | ok | {"columns":["ts","kind","detail"],"rows":[["2026-12-11T00:38:33.494000Z","disconnect","ConnectionClosedError"],["2026-12-11T00:38:33.964000Z","disconnect","ConnectionClosedError"],["2026-12-11T00:38:3 |
| E12 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, status, fill_method, from_id, to_id, to_id - from_id + 1 AS missing_ids, filled_rows, detected_at, updated_at FROM gaps FINAL WHERE status != 'filled' AND inst_id = 'BTC-USDT' ORDER BY detected_at"}` | ok | {"columns":["inst_id","status","fill_method","from_id","to_id","missing_ids","filled_rows","detected_at","updated_at"],"rows":[["BTC-USDT","open","error",1105246138,1105281802,35665,0,"2026-12-11T02:1 |
| E13 | reconcile_status（model） | `{"end": "2026-12-11", "start": "2026-12-11"}` | ok | {"query":{"start":"2026-12-11","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E14 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, source, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt"],"rows":[["BTC-USDT","ws",66676],["BTC-USDT","rest",201870],["ETH-USDT","ws",23507],["ETH-USDT","rest",167342]],"row_count":4,"truncated":false,"max_rows":20,"tabl |
| E15 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, status, fill_method, sum(to_id - from_id + 1) AS total_missing_ids, sum(filled_rows) AS total_filled FROM gaps FINAL WHERE status != 'filled' AND inst_id = 'BTC-USDT' GROUP BY inst_id, status, fill_method"}` | ok | {"columns":["inst_id","status","fill_method","total_missing_ids","total_filled"],"rows":[["BTC-USDT","open","error",35665,0],["BTC-USDT","partial","rest",284914,200000]],"row_count":2,"truncated":fals |
| E16 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, status, fill_method, sum(to_id - from_id + 1) AS total_missing_ids, sum(filled_rows) AS total_filled FROM gaps FINAL WHERE status != 'filled' AND inst_id = 'ETH-USDT' GROUP BY inst_id, status, fill_method"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["gaps"],"elapsed_ms":3.6} |
| E17 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT rule, scope, checked_rows, failed_rows, severity FROM dq_results WHERE started_at >= '2026-12-11 02:00:00' AND started_at < '2026-12-11 03:00:00' ORDER BY started_at"}` | ok | {"columns":["rule","scope","checked_rows","failed_rows","severity"],"rows":[["ingest.null_value","baostock/adj_factor/2026-12-11/1796955544174486742.jsonl.gz:42112-47055",15,0,"error"],["ingest.precis |
| E18 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT rule, scope, checked_rows, failed_rows, severity FROM dq_results WHERE rule LIKE 'trades.%' AND started_at >= '2026-12-11 02:00:00' AND started_at < '2026-12-11 03:00:00' ORDER BY started_at"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":20,"tables":["dq_results"],"elapsed_ms":3.3} |
| E19 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT rule, scope, checked_rows, failed_rows, severity, started_at FROM dq_results WHERE rule IN ('trades_volume_jump', 'trades_ts_disorder') AND started_at >= '2026-12-11 02:00:00' AND started_at < '2026-12-11 03:00:00' ORDER BY started_at"}` | ok | {"columns":["rule","scope","checked_rows","failed_rows","severity","started_at"],"rows":[["trades_ts_disorder","2026-12-10",1119793,1,"warn","2026-12-11T02:19:26.857000Z"],["trades_volume_jump","2026- |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
