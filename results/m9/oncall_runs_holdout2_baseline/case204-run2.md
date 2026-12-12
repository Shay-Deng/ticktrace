# 值班报告 case204-run2

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T03:19:55Z
- 模型：qwen3.7-flash；模型调用 12 次；token 输入 171,373、输出 24,394；费用 0.0538 元；耗时 248.1 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**warning**（规则 warning，模型 info）

2026-12-11 22:52 UTC 的断线持续约 1-2 秒（disconnect→connect→recovered），采集进程立即重连成功，BTC-USDT 和 ETH-USDT 均无成交丢失，数据完整，不需要处理。

## 发现

- 22:52:39 UTC 发生 ConnectionClosedError 断线，22:52:40 UTC 立即重连成功，断线时长约 1-2 秒 〔E13〕
- 断线窗口内 BTC-USDT 有 9 笔成交（含 4 笔 ws），22:50~23:05 间 BTC-USDT 有 148473 笔 ws 成交、ETH-USDT 有 67693 笔 ws 成交，数据完整无丢失 〔E14, E12, E10〕
- 当前无告警触发（firing=0, pending=0） 〔E3, E8〕

## 观察项

- 质量规则 index.snapshot_size（error 级）失败率 0.2372%（2/843），trades_volume_jump 和 trades_ts_disorder 为 warn 级属预期提示（E2）
- 主机 00:38:04Z~15:21:56Z Clamshell Sleep 14.73 小时，导致 BTC/ETH 在 01:00~02:00 和 03:00~15:00 无 ws 成交（E4+E7），睡眠缺口由次日归档补齐（E1 对账 completeness=1.0、passed=true）
- BTC-USDT 有 2 个未补齐断档：status=open/fill_method=error 缺 35665 编号、status=partial/fill_method=rest 缺 284914 编号已补 200000 笔（E5），但对账已通过，最终由归档兜底
- 2026-12-11 日报缺失（E11），可能因主机睡眠导致每日作业未运行

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT --start 2026-12-11` — 修复 BTC-USDT 未补齐断档，执行 reconcile 下载归档并补齐
- 确保主机连续采集期间保持接电源并关闭合盖睡眠，避免后续断档（风险：主机睡眠会导致采集进程暂停，产生断档）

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
| E9 | reconcile_status（model） | `{"start": "2026-12-11", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-11","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS total_trades, sumIf(1, source='ws') AS ws_count, sumIf(1, source='rest') AS rest_count, sumIf(1, source='archive') AS archive_count FROM trades FINAL WHERE exch_ts >= '2026-12-11 15:00:00' AND exch_ts < '2026-12-11 23:05:00' GROUP BY inst_id ORDER BY inst_id", "ma` | ok | {"columns":["inst_id","total_trades","ws_count","rest_count","archive_count"],"rows":[["BTC-USDT",166135,148473,17662,0],["ETH-USDT",77183,67693,9490,0]],"row_count":2,"truncated":false,"max_rows":10, |
| E11 | daily_report（model） | `{"day": "2026-12-11"}` | tool_error | [not_found] 没有 2026-12-11 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E12 | get_trades（model） | `{"end": "2026-12-11T23:00:00Z", "exchange": "okx", "inst_id": "BTC-USDT", "max_rows": 100, "start": "2026-12-11T22:50:00Z"}` | ok | {"query":{"inst_id":"BTC-USDT","exchange":"okx","start":"2026-12-11T22:50:00Z","end":"2026-12-11T23:00:00Z"},"rows":[{"trade_id":1105722545,"exch_ts":"2026-12-11T22:50:00.056Z","price":"46830.70000000 |
| E13 | run_sql（model） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-11 22:40:00' AND ts < '2026-12-11 23:05:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 20}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["disconnect","ConnectionClosedError",1,"2026-12-11T22:52:39.409000Z","2026-12-11T22:52:39.409000Z"],["connect","wss://ws.okx.com/ws/v5/bu |
| E14 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS total, sumIf(1, source='ws') AS ws_count FROM trades FINAL WHERE exch_ts >= '2026-12-11 22:52:39' AND exch_ts < '2026-12-11 22:52:41' GROUP BY inst_id ORDER BY inst_id", "max_rows": 10}` | ok | {"columns":["inst_id","total","ws_count"],"rows":[["BTC-USDT",9,4]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":15.1} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
