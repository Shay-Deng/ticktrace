# 值班报告 case3-run1

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T18:41:57Z
- 模型：qwen3.7-flash；模型调用 11 次；token 输入 159,139、输出 3,947；费用 0.0350 元；耗时 47.7 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

BTC-USDT 断档未补齐是因为主机合盖睡眠（Clamshell Sleep）导致采集进程暂停 14.73 小时（2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z）。REST 补档因上限 200,000 笔只补了部分数据，剩余 84,914 笔未补。等次日（2026-12-12）每日作业跑完对账后用官方归档兜底补齐。建议保持笔记本接电源并关闭合盖睡眠。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 主机睡眠时长 | 14.73 小时 | E7, E15 |
| 未补齐断档笔数 | 84914 笔 | E5, E10, E11, E13 |
| REST补档上限 | 200000 笔 | E5, E10, E11 |
| 主机睡眠起止 | 2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z UTC时间 | E7, E15 |

## 发现

- BTC-USDT 有两个未补齐的断档：一个 status=open fill_method=error 缺 35665 笔完全未补；另一个 status=partial fill_method=rest 缺 284914 笔已补 200000 笔，剩余 84914 笔未补。告警值 84914.0 即来自此剩余未补笔数。 〔E3, E5, E10, E11, E13〕
- 主机在 2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z 期间处于 Clamshell Sleep（合盖睡眠），时长 14.73 小时。睡眠期间采集进程暂停，不采集也不记录断线事件。 〔E7, E15〕
- 主机睡眠前出现 ConnectionClosedError 和 gaierror 断线（2026-12-11T00:38:33Z 到 00:38:50Z），之后直到 2026-12-11T15:22:00Z 才重新连接。BTC-USDT 和 ETH-USDT 在 2026-12-11T01:00:00Z 到 2026-12-11T15:00:00Z 之间完全没有 ws 成交。 〔E4, E16, E17〕
- 2026-12-10 交易日对账已通过（completeness=1.0），但 2026-12-11 交易日还没有对账记录。每日作业会在次日（2026-12-12）处理前一交易日数据，届时会用官方归档补齐断档。 〔E1, E8〕
- trades_volume_jump 和 trades_ts_disorder 是 warn 级规则，失败率很低（万分之几），属于正常提示，不是事故。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-11` — 执行对账下载官方归档并补齐断档
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-11` — 生成 1 分钟 K 线
- `ticktrace quality run --date 2026-12-11` — 运行质量规则
- `ticktrace report daily --day 2026-12-11 --out-dir reports/daily` — 生成日报
- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免后续采集中断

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
| E8 | reconcile_status（model） | `{"start": "2026-12-11", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-11","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E9 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, toDate(exch_ts, 'Asia/Shanghai') AS trade_date, count() AS total_trades, sum(source = 'ws') AS ws_count, sum(source = 'rest') AS rest_count, sum(source = 'archive') AS archive_count FROM trades WHERE exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 ` | ok | {"columns":["inst_id","trade_date","total_trades","ws_count","rest_count","archive_count"],"rows":[["BTC-USDT","2026-12-11",374061,167995,206066,0],["ETH-USDT","2026-12-11",242771,73431,169340,0]],"ro |
| E10 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, detected_at, updated_at FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY detected_at"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","filled_rows","detected_at","updated_at"],"rows":[["BTC-USDT",1105246138,1105281802,"open","error",0,"2026-12-11T02:19:03.404000Z","2026- |
| E11 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT from_id, to_id, status, fill_method, filled_rows FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY detected_at"}` | ok | {"columns":["from_id","to_id","status","fill_method","filled_rows"],"rows":[[1105246138,1105281802,"open","error",0],[1105292945,1105577858,"partial","rest",200000]],"row_count":2,"truncated":false,"m |
| E12 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT count() AS cnt FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id >= 1105246138 AND trade_id <= 1105281802"}` | ok | {"columns":["cnt"],"rows":[[0]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":7.9} |
| E13 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT count() AS cnt FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id >= 1105292945 AND trade_id <= 1105577858"}` | ok | {"columns":["cnt"],"rows":[[200000]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":19.0} |
| E14 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, detected_at FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY detected_at"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","filled_rows","detected_at"],"rows":[["BTC-USDT",1105246138,1105281802,"open","error",0,"2026-12-11T02:19:03.404000Z"],["BTC-USDT",110529 |
| E15 | host_power_log（model） | `{"end": "2026-12-11T16:00:00Z", "include_darkwake": false, "max_events": 5, "min_minutes": 10, "start": "2026-12-11T00:00:00Z"}` | ok | {"query":{"start":"2026-12-11T00:00:00Z","end":"2026-12-11T16:00:00Z","min_minutes":10},"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:38:04Z","end":"2026-1 |
| E16 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT kind, detail, ts FROM collector_events WHERE ts >= '2026-12-11T00:38:00Z' AND ts < '2026-12-11T15:30:00Z' ORDER BY ts"}` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-11T00:38:00Z' to type DateTime64(3, 'UTC'): while executing function greaterOrEquals on arguments __table2.ts DateTime64(3, 'UTC') DateTime64(s |
| E17 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT kind, detail, ts FROM collector_events WHERE ts >= '2026-12-11 00:38:00' AND ts < '2026-12-11 15:30:00' ORDER BY ts"}` | ok | {"columns":["kind","detail","ts"],"rows":[["disconnect","ConnectionClosedError","2026-12-11T00:38:33.494000Z"],["disconnect","ConnectionClosedError","2026-12-11T00:38:33.964000Z"],["disconnect","gaier |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
