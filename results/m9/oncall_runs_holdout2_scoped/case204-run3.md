# 值班报告 case204-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T04:40:45Z
- 模型：qwen3.7-flash；模型调用 9 次；token 输入 118,214、输出 10,993；费用 0.0324 元；耗时 126.8 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**warning**（规则 warning，模型 info）

2026-12-11T22:52:39Z 发生一次 ConnectionClosedError 断线，持续约 1 秒后自动重连。BTC-USDT 有 5 笔成交（trade_id 1105724002-1105724006）因断线缺失，已通过 REST 补档自动补齐（E9、E12）。ETH-USDT 在 22:52 附近未检测到 gap 记录，推测未受影响。当前无告警触发（E8）。本次断线为短暂网络波动，数据已自动恢复，无需紧急处理。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 断线持续时间 | 1 秒 |  |
| BTC-USDT 丢失笔数 | 5 笔 |  |
| 补档方式 | rest |  |

## 发现

- 22:52:39Z 发生 ConnectionClosedError 断线，22:52:40Z 重连成功，持续时间约 1 秒 〔E9〕
- BTC-USDT 有 5 笔成交因断线缺失（trade_id 1105724002-1105724006），已通过 REST 补档补齐，status=filled 〔E12〕
- ETH-USDT 在 22:52 附近未检测到 gap 记录，推测未受影响 〔E12〕
- 当前无告警触发 〔E8〕

## 观察项

- 主机于 00:38:04Z 进入 Clamshell Sleep 至 15:21:56Z（14.73 小时），期间采集进程暂停，导致 BTC/ETH 在 01:00-02:00 和 03:00-15:00 无 ws 成交（E4、E7），属预期行为，由次日对账用归档补齐
- BTC-USDT 存在两个历史未完全补齐断档：一个 status=open fill_method=error 缺 35665 笔，一个 status=partial fill_method=rest 缺 284914 笔已补 200000 笔（E5），系 REST 补档上限所致，需在对账时兜底处理
- 质量规则 index.snapshot_size 失败 2/843=0.2372%（E2），为 error 级规则，需关注阈值合理性
- 2026-12-11 的对账尚未运行（E11 返回空），需等待每日作业或手动触发 reconcile

## 建议操作（只是建议，需人工确认后执行）

- 处理 BTC-USDT 历史未补齐断档，等每日作业跑完对账后确认完整率为 1；如需提前处理可执行 reconcile 命令（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T23:05:00Z", "end": "2026-12-11T23:05:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T23:05:00Z","end":"2026-12-11T23:05:00Z"},"row_count":3,"failed_rows":3,"failed_rules":["index_members.index.snapshot_size","trade |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 23:05:00' AND exch_ts < '2026-12-11 23:05:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T23:00:00Z",16401],["BTC-USDT","2026-12-11T00:00:00Z",12692],["BTC-USDT","2026-12-11T02:00:00Z",11142],["BTC-USDT","2026-12-11T |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","error",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 23:05:00' AND ts < '2026-12-11 23:05:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["disconnect","pong_timeout",4,"2026-12-11T00:18:34.997000Z","2026-12-11T00:22:43.766000Z"],["connect","wss://ws.okx.com/ws/v5/business",5 |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T23:05:00Z", "end": "2026-12-11T23:05:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T23:05:00Z","end":"2026-12-11T23:05:00Z","min_minutes":10},"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:38:04Z","end":"2026-1 |
| E8 | active_alerts（model） | `{"include_rules": false}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E9 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT ts, kind, detail FROM collector_events WHERE ts >= '2026-12-11 22:40:00' AND ts < '2026-12-11 23:05:00' ORDER BY ts"}` | ok | {"columns":["ts","kind","detail"],"rows":[["2026-12-11T22:52:39.409000Z","disconnect","ConnectionClosedError"],["2026-12-11T22:52:40.459000Z","connect","wss://ws.okx.com/ws/v5/business"],["2026-12-11T |
| E10 | get_trades（model） | `{"end": "2026-12-11T22:53:00Z", "exchange": "okx", "inst_id": "BTC-USDT", "max_rows": 10, "start": "2026-12-11T22:50:00Z"}` | ok | {"query":{"inst_id":"BTC-USDT","exchange":"okx","start":"2026-12-11T22:50:00Z","end":"2026-12-11T22:53:00Z"},"rows":[{"trade_id":1105722545,"exch_ts":"2026-12-11T22:50:00.056Z","price":"46830.70000000 |
| E11 | reconcile_status（model） | `{"end": "2026-12-11", "max_rows": 20, "start": "2026-12-11"}` | ok | {"query":{"start":"2026-12-11","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E12 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, detected_at FROM gaps FINAL WHERE detected_at >= '2026-12-11 22:40:00' AND detected_at < '2026-12-11 23:05:00' ORDER BY detected_at"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","filled_rows","detected_at"],"rows":[["BTC-USDT",1105724002,1105724006,"filled","rest",5,"2026-12-11T22:52:40.639000Z"]],"row_count":1,"t |
| E13 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, count() AS cnt FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11T22:52:39Z' AND exch_ts < '2026-12-11T22:52:41Z' GROUP BY inst_id"}` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-11T22:52:39Z' to type DateTime64(3, 'UTC'): while executing function greaterOrEquals on arguments __table2.exch_ts DateTime64(3, 'UTC') DateTim |
| E14 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, count() AS cnt FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 22:52:39' AND exch_ts < '2026-12-11 22:52:41' GROUP BY inst_id"}` | ok | {"columns":["inst_id","cnt"],"rows":[["BTC-USDT",4]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":9.4} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
