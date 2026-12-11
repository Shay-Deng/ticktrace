# 值班报告 case102-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T21:58:44Z
- 模型：qwen3.7-flash；模型调用 9 次；token 输入 156,539、输出 4,571；费用 0.0350 元；耗时 53.4 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

2026-12-10T22:20:57Z BTC-USDT public 通道发生 ConnectionClosedError 断连，持续约 1.7 秒后恢复。经核查，BTC-USDT 和 ETH-USDT 的 trade_id 在断连前后均连续，无成交丢失。gaps 表无未处理断档，主机未睡眠，质量规则失败率为 warn 级正常波动。对账尚未运行（每日作业未覆盖当日），但数据完整性证据充分。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 断连持续时间 | 1.7 秒 |  |
| BTC-USDT 断连时段 | 2026-12-10T22:20:57Z 至 2026-12-10T22:20:58Z |  |
| ETH-USDT 断连时段 | 2026-12-10T22:20:57Z 至 2026-12-10T22:20:58Z |  |
| BTC-USDT 确认存在的成交笔数 | 19 笔 |  |
| 未处理断档数 | 0 个 |  |

## 发现

- BTC-USDT 在 22:20:57Z 发生 ConnectionClosedError 断连，约 1.7 秒后恢复 〔E6〕
- BTC-USDT trade_id 1105193422-1105193440 共 19 笔成交存在于 trades 表中，source=ws，trade_id 连续无缺失 〔E13〕
- ETH-USDT trade_id 在断连前后连续，无缺失 〔E15〕
- gaps 表无未处理断档（status != filled 的记录为空） 〔E5〕
- 主机在窗口内无睡眠记录，采集进程一直运行 〔E7〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率分别为 0.033% 和 0.0001%，属正常波动 〔E2〕
- 当前无 firing 或 pending 告警 〔E3〕

## 观察项

- 对账尚未运行（reconcile_status 查询 2026-12-09 至 2026-12-11 返回空结果），每日作业可能还未处理 2026-12-10 交易日。
- collector_events 中 business 通道在 17:55 也发生过 fault_injected 断连，但已自动恢复且 gaps 已补齐。

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-09 22:38:30' AND exch_ts < '2026-12-10 22:38:30' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.4} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-09 22:38:30' AND ts < '2026-12-10 22:38:30' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",5,"2026-12-10T17:50:10.991000Z","2026-12-10T22:20:58.463000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E8 | get_trades（model） | `{"end": "2026-12-10T22:25:00Z", "exchange": "okx", "inst_id": "BTC-USDT", "max_rows": 20, "start": "2026-12-10T22:18:00Z"}` | ok | {"query":{"inst_id":"BTC-USDT","exchange":"okx","start":"2026-12-10T22:18:00Z","end":"2026-12-10T22:25:00Z"},"rows":[{"trade_id":1105193195,"exch_ts":"2026-12-10T22:18:01.062Z","price":"47401.60000000 |
| E9 | get_trades（model） | `{"end": "2026-12-10T22:22:00Z", "exchange": "okx", "inst_id": "BTC-USDT", "max_rows": 30, "start": "2026-12-10T22:20:00Z"}` | ok | {"query":{"inst_id":"BTC-USDT","exchange":"okx","start":"2026-12-10T22:20:00Z","end":"2026-12-10T22:22:00Z"},"rows":[{"trade_id":1105193392,"exch_ts":"2026-12-10T22:20:00.562Z","price":"47397.70000000 |
| E10 | get_trades（model） | `{"end": "2026-12-10T22:25:00Z", "exchange": "okx", "inst_id": "BTC-USDT", "max_rows": 30, "start": "2026-12-10T22:20:55Z"}` | ok | {"query":{"inst_id":"BTC-USDT","exchange":"okx","start":"2026-12-10T22:20:55Z","end":"2026-12-10T22:25:00Z"},"rows":[{"trade_id":1105193441,"exch_ts":"2026-12-10T22:20:55.701Z","price":"47414.90000000 |
| E11 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, detected_at, updated_at FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND from_id >= 1105193422 AND to_id <= 1105193440 ORDER BY from_id"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["gaps"],"elapsed_ms":3.5} |
| E12 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, detected_at, updated_at FROM gaps FINAL WHERE inst_id = 'BTC-USDT' ORDER BY detected_at DESC LIMIT 20"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","detected_at","updated_at"],"rows":[["BTC-USDT",1105127652,1105127841,"filled","rest","2026-12-10T17:58:23.418000Z","2026-12-10T17:58:34. |
| E13 | run_sql（model） | `{"max_rows": 25, "sql": "SELECT trade_id, exch_ts, recv_ts, source FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id >= 1105193422 AND trade_id <= 1105193440 ORDER BY trade_id"}` | ok | {"columns":["trade_id","exch_ts","recv_ts","source"],"rows":[[1105193422,"2026-12-10T22:20:35.749000Z","2026-12-10T22:20:35.839775Z","ws"],[1105193423,"2026-12-10T22:20:36.366000Z","2026-12-10T22:20:3 |
| E14 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT trade_id, exch_ts, recv_ts, source FROM trades FINAL WHERE inst_id = 'ETH-USDT' AND trade_id >= (SELECT max(trade_id) FROM trades FINAL WHERE inst_id = 'ETH-USDT' AND exch_ts < '2026-12-10T22:20:57Z') - 5 AND trade_id <= (SELECT min(trade_id) FROM trades FINAL WHERE i` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-10T22:20:57Z' to type DateTime64(3, 'UTC'): while executing function less on arguments __table1.exch_ts DateTime64(3, 'UTC') DateTime64(size =  |
| E15 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT trade_id, exch_ts, recv_ts, source FROM trades FINAL WHERE inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10 22:20:50' AND exch_ts < '2026-12-10 22:22:00' ORDER BY trade_id"}` | ok | {"columns":["trade_id","exch_ts","recv_ts","source"],"rows":[[905729367,"2026-12-10T22:20:52.098000Z","2026-12-10T22:20:52.188303Z","ws"],[905729368,"2026-12-10T22:20:52.098000Z","2026-12-10T22:20:52. |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
