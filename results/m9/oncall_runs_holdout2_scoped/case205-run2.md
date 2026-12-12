# 值班报告 case205-run2

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T04:33:04Z
- 模型：qwen3.7-flash；模型调用 7 次；token 输入 115,000、输出 18,883；费用 0.0381 元；耗时 176.7 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**warning**（规则 warning，模型 info）

从 2026-12-11 16:32 UTC 开始的连续采集期间，BTC-USDT 和 ETH-USDT 的 ws 成交每小时都有数据（E12），无小时级别缺失。仅有一次 22:52:39-22:52:40 的短暂断线（约 1 秒），已自动恢复（E9），未造成数据丢失。因此针对"采集有没有中断或丢数据"的问题，答案为否。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 采集启动时间 | 2026-12-11T16:32:00Z UTC |  |
| 排查截止时间 | 2026-12-12T00:30:00Z UTC |  |
| 短暂断线次数 | 1 次 |  |
| 短暂断线时长 | 1 秒 |  |
| 主机睡眠时长 | 14.73 小时 |  |
| BTC-USDT 未补齐断档数 | 2 个 |  |

## 发现

- 从 16:32 UTC 到 00:30 UTC，BTC-USDT 和 ETH-USDT 每个小时都有 ws 成交，无数据缺失。 〔E12〕
- 22:52:39 发生一次 ConnectionClosedError 断线，1 秒后恢复，未影响数据连续性。 〔E9〕
- BTC-USDT 的两个未补齐断档（open/error 缺 35665 笔、partial/rest 缺 84914 笔）均在 16:32 采集启动前检测到（02:19 和 15:22），属于主机睡眠期间产生的历史断档，不影响当前采集。 〔E5, E11〕
- 主机 2026-12-11 00:38:04-15:21:56 期间 Clamshell Sleep（14.73 小时），导致采集进程暂停，是断档产生的根因。 〔E7〕
- ETH-USDT 在 01:00-02:00 和 03:00-15:00 无 ws 成交，与 BTC-USDT 情况一致，均为主机睡眠期间采集暂停所致。 〔E4〕
- index.snapshot_size error 级规则失败 2/843=0.2372%，属 index_members 元数据检查，与交易数据采集无关。 〔E2〕

## 观察项

- 主机合盖睡眠导致 00:38-15:21 期间采集完全暂停，产生两个未补齐断档。建议保持接电源并关闭合盖睡眠。
- index.snapshot_size error 级规则失败需人工评审阈值（config/quality.yaml）。
- trades_volume_jump (warn) 和 trades_ts_disorder (warn) 失败率分别为 319/1119793=0.0285% 和 1/1119793=0.00009%，属正常提示。
- 2026-12-11 对账尚未运行（每日作业 10:00 UTC+8 即 02:00 UTC 执行，当前 UTC 00:30 未到时间），属预期行为。
- E15 显示 16:00-16:32 之间已有 16048 笔 BTC-USDT ws 成交，说明实际 ws 连接在 16:32 之前已恢复（15:22 开盖后即恢复），问题中'16:32 开始'可能指特定监控窗口。

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程因主机睡眠而暂停。（风险：低）
- 评审 config/quality.yaml 中 index.snapshot_size 规则的阈值，当前 error 级误报 0.2372%。（风险：低）
- 2026-12-11 对账运行后，用 reconcile_status 确认断档是否已由归档补齐。如仍未补齐，需手动执行 ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-11。（风险：低）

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
| E9 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-11 16:32:00' AND ts < '2026-12-12 00:30:00' GROUP BY kind, detail ORDER BY first_ts"}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["disconnect","ConnectionClosedError",1,"2026-12-11T22:52:39.409000Z","2026-12-11T22:52:39.409000Z"],["connect","wss://ws.okx.com/ws/v5/bu |
| E10 | get_trades（model） | `{"end": "2026-12-11T17:00:00Z", "exchange": "okx", "inst_id": "BTC-USDT", "max_rows": 5, "start": "2026-12-11T16:32:00Z"}` | ok | {"query":{"inst_id":"BTC-USDT","exchange":"okx","start":"2026-12-11T16:32:00Z","end":"2026-12-11T17:00:00Z"},"rows":[{"trade_id":1105636749,"exch_ts":"2026-12-11T16:32:00.801Z","price":"46773.50000000 |
| E11 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, detected_at FROM gaps FINAL WHERE status != 'filled' ORDER BY detected_at"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","filled_rows","detected_at"],"rows":[["BTC-USDT",1105246138,1105281802,"open","error",0,"2026-12-11T02:19:03.404000Z"],["BTC-USDT",110529 |
| E12 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, toDate(exch_ts) AS d, toHour(exch_ts) AS h, count() AS cnt FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 16:32:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id, d, h ORDER BY inst_id, d, h"}` | ok | {"columns":["inst_id","d","h","cnt"],"rows":[["BTC-USDT","2026-12-11",16,9168],["BTC-USDT","2026-12-11",17,19073],["BTC-USDT","2026-12-11",18,10983],["BTC-USDT","2026-12-11",19,13541],["BTC-USDT","202 |
| E13 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT trade_id, exch_ts FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id IN (1105246138, 1105281802, 1105292945, 1105577858) ORDER BY trade_id"}` | ok | {"columns":["trade_id","exch_ts"],"rows":[[1105577858,"2026-12-11T15:22:00.664000Z"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":10.7} |
| E14 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT min(trade_id) AS first_id, max(trade_id) AS last_id FROM trades FINAL WHERE source = 'ws' AND exch_ts >= '2026-12-11 16:32:00' AND exch_ts < '2026-12-12 00:30:00' AND inst_id = 'BTC-USDT'"}` | ok | {"columns":["first_id","last_id"],"rows":[[1105636749,1105753546]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":6.7} |
| E15 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT count() FROM trades FINAL WHERE source = 'ws' AND inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-11 16:00:00' AND exch_ts < '2026-12-11 16:32:00'"}` | ok | {"columns":["count()"],"rows":[[16048]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":15.1} |
| E16 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-11 15:00:00' AND ts < '2026-12-11 16:32:00' GROUP BY kind, detail ORDER BY first_ts"}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["disconnect","ConnectionClosedError",2,"2026-12-11T15:21:59.702000Z","2026-12-11T15:21:59.966000Z"],["connect","wss://ws.okx.com/ws/v5/pu |
| E17 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT trade_id, exch_ts, recv_ts, source, ingested_at FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND source = 'ws' AND exch_ts >= '2026-12-11 16:00:00' AND exch_ts < '2026-12-11 16:32:00' ORDER BY exch_ts LIMIT 5"}` | ok | {"columns":["trade_id","exch_ts","recv_ts","source","ingested_at"],"rows":[[1105620701,"2026-12-11T16:00:00.072000Z","2026-12-11T16:00:00.153131Z","ws","2026-12-11T16:00:01.116000Z"],[1105620702,"2026 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
