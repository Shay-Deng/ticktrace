# 值班报告 case204-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T02:49:45Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 36,781、输出 6,024；费用 0.0122 元；耗时 59.5 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:35:55Z → 2026-12-11T15:21:56Z（按时间线事件 S2）

D6（22:52 UTC）BTC/ETH 成交连接断开 1 秒后自动恢复，未造成成交丢失，无需处理。主要问题为 S2 主机睡眠 14.73 小时（00:38~15:21 UTC）导致 ws 采集中断，BTC-USDT 存在 2 个未补齐断档（open/error 缺 35,665 编号；partial/rest 缺 284,914 编号仅补 200,000 笔）。断档将在次日对账用归档兜底补齐。另有一处 error 级质量规则误报（index.snapshot_size 失败率 0.2372%）需调整阈值。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| D6 断线时长 | 1 秒 | E8 |
| S2 睡眠时长 | 14.73 小时 | E7 |
| BTC-USDT open 断档编号数 | 35665 编号 | E5 |
| BTC-USDT partial 断档编号数 | 284914 编号 | E5 |
| index.snapshot_size 失败率 | 0.2372 % | E2 |

## 发现

- D6 断线仅持续 1 秒，已自动恢复，22:00-23:00 UTC 两小时均有正常 ws 成交，未丢数据。 〔E8, E4〕
- S2 主机睡眠 14.73 小时（00:38~15:21 UTC），期间采集进程暂停，BTC/ETH 无 ws 成交。 〔E7, E4〕
- BTC-USDT 有 2 个未补齐断档：open/error 缺 35,665 编号；partial/rest 缺 284,914 编号仅补 200,000 笔（REST 上限）。 〔E5〕
- index.snapshot_size 规则失败率 0.2372%（2/843），属阈值不合理误报。 〔E2〕
- 多个延迟尖峰（L2-L5）落在 S1/S2 睡眠期间或唤醒后 10 分钟内，根因为 host_sleep；L6-L15 附近无睡眠断线，成交笔数升高为行情突发所致，不构成事故。 〔E9, E8, E7〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-11` — S2 睡眠造成的断档需通过次日对账归档补齐；如需提前处理可手动执行 reconcile。
- 修复 index.snapshot_size 规则阈值，避免误报。
- 保持笔记本接电源并关闭合盖睡眠，防止后续采集中断。

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T23:05:00Z", "end": "2026-12-11T23:05:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T23:05:00Z","end":"2026-12-11T23:05:00Z"},"row_count":3,"failed_rows":3,"failed_rules":["index_members.index.snapshot_size","trade |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 23:05:00' AND exch_ts < '2026-12-11 23:05:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T23:00:00Z",16401],["BTC-USDT","2026-12-11T00:00:00Z",12692],["BTC-USDT","2026-12-11T02:00:00Z",11142],["BTC-USDT","2026-12-11T |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","error",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 23:05:00' AND ts < '2026-12-11 23:05:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["disconnect","pong_timeout",4,"2026-12-11T00:18:34.997000Z","2026-12-11T00:22:43.766000Z"],["connect","wss://ws.okx.com/ws/v5/business",5 |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T23:05:00Z", "end": "2026-12-11T23:05:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T23:05:00Z","end":"2026-12-11T23:05:00Z","min_minutes":0},"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:03:01Z","end":"2026-12 |
| E8 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 23:05:00' AND ts < '20` | ok | {"columns":["minute","disconnects","recovered","reasons","first_ts","last_ts"],"rows":[["2026-12-11T00:18:00Z",2,2,["pong_timeout"],"2026-12-11T00:18:34.997000Z","2026-12-11T00:18:46.345000Z"],["2026- |
| E9 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 23:05:00' AND exch_ts < '2026-12-11 23:05:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":["inst_id","minute","trades","p99_ms","trades_vs_median"],"rows":[["BTC-USDT","2026-12-10T23:57:00Z",806,1090,3.8],["ETH-USDT","2026-12-10T23:57:00Z",627,1094,6.7],["BTC-USDT","2026-12-11T0 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
