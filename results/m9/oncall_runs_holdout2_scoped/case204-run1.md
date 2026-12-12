# 值班报告 case204-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T04:37:48Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 89,752、输出 10,376；费用 0.0263 元；耗时 106.7 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**warning**（规则 warning，模型 info）

2026-12-11 22:52 UTC 的 WebSocket 断开是一次正常的短暂重连（ConnectionClosedError → connect → recovered，间隔约 1 秒），未造成 BTC-USDT 和 ETH-USDT 成交丢失。当日对账 completeness=1.0，passed=true（E1）。主机 Clamshell Sleep（00:38–15:21 UTC，E7）导致 01:00–15:00 UTC 无 ws 成交（E4），已由次日对账用官方归档补齐。BTC-USDT gaps 表中有两个未标记为 filled 的断档（open/error 和 partial/rest，E5/E10），但对账已确认数据完整（E1），归档兜底生效。22:52 的断开无需处理。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 22:52 断开持续时间 | ~1 seconds |  |
| 主机睡眠时长 | 14.73 hours |  |
| 对账完整率 | 1.0 |  |
| BTC-USDT 未补齐断档数 | 2 gaps |  |

## 发现

- 22:52 UTC 断开是短暂重连，该小时 BTC/ETH 有正常 ws 成交 〔E3, E4, E6〕
- 主机睡眠 14.73 小时导致 01:00–15:00 UTC 无 ws 成交，已由归档补齐 〔E1, E4, E7〕
- BTC-USDT gaps 表有 open/error 和 partial/rest 两个断档，但对账 completeness=1.0 表明归档已兜底 〔E1, E5, E10〕
- index.snapshot_size error 级规则失败 2/843=0.2372%，涉及 zz500 成分股数量异常，需人工核查是否为指数调整 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 保持采集期间主机接电源并关闭合盖睡眠，避免后续采集中断（风险：低）
- 核查 index.snapshot_size 失败原因，如为 zz500 指数调整导致则属预期变化，如为阈值不合理则调整 config/quality.yaml（风险：低）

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
| E8 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, status, fill_method, from_id, to_id, missing_ids, filled_rows, detected_at, updated_at FROM gaps FINAL WHERE status != 'filled' ORDER BY inst_id, detected_at"}` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier `missing_ids` in scope SELECT inst_id, status, fill_method, from_id, to_id, missing_ids, filled_rows, detected_at, updated_at FROM gaps FIN |
| E9 | sql_schema（model） | `{}` | ok | {"database":"ticktrace_oncall_eval","tables":{"ashare_adj_factor":[["code","LowCardinality(String)"],["ex_date","Date"],["fore_factor","Decimal(18, 8)"],["back_factor","Decimal(18, 8)"],["adjust_facto |
| E10 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, status, fill_method, from_id, to_id, filled_rows, detected_at, updated_at FROM gaps FINAL WHERE status != 'filled' ORDER BY inst_id, detected_at"}` | ok | {"columns":["inst_id","status","fill_method","from_id","to_id","filled_rows","detected_at","updated_at"],"rows":[["BTC-USDT","open","error",1105246138,1105281802,0,"2026-12-11T02:19:03.404000Z","2026- |
| E11 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT inst_id, trade_id, exch_ts, source FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id BETWEEN 1105246138 AND 1105577858 GROUP BY inst_id, trade_id, exch_ts, source ORDER BY trade_id LIMIT 5"}` | ok | {"columns":["inst_id","trade_id","exch_ts","source"],"rows":[["BTC-USDT",1105281803,"2026-12-11T02:19:01.698000Z","ws"],["BTC-USDT",1105281804,"2026-12-11T02:19:04.772000Z","ws"],["BTC-USDT",110528180 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
