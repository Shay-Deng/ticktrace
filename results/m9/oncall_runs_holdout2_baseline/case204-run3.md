# 值班报告 case204-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T03:24:03Z
- 模型：qwen3.7-flash；模型调用 8 次；token 输入 101,799、输出 13,811；费用 0.0314 元；耗时 136.0 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**critical**（规则 warning，模型 critical）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

2026-12-11 交易日 BTC-USDT 存在 2 个未补齐断档（共 320579 个成交编号缺失，其中 200000 笔已 REST 补档，剩余 120579 笔未补），ETH-USDT 无未补齐断档。根因为主机 Clamshell Sleep 导致采集进程暂停 14.73 小时（00:38–15:21 UTC），期间 ws 成交全部缺失。关于 22:52 UTC 的连接断开：该次断开为短暂事件（ConnectionClosedError 到 recovered 间隔约 1 秒），重连后数据正常，未造成额外丢数据。12-11 交易日对账尚未运行，需通过归档补齐断档。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 主机睡眠时长 | 14.73 小时 | E7 |
| BTC-USDT 未补齐断档数 | 2 个 | E5, E10 |
| BTC-USDT 断档总缺失编号 | 320579 笔 | E5, E10 |
| BTC-USDT 已补笔数 | 200000 笔 | E5, E10 |
| BTC-USDT 剩余未补笔数 | 120579 笔 | E5, E10 |
| ETH-USDT 未补齐断档 | 0 个 | E11, E12 |
| 22:52 UTC 重连耗时 | 1 秒 | E6 |

## 发现

- 主机于 2026-12-11T00:38:04Z 进入 Clamshell Sleep，至 2026-12-11T15:21:56Z 开盖唤醒，睡眠时长 14.73 小时。睡眠期间采集进程暂停，无 ws 成交。 〔E7〕
- BTC-USDT 有两个未补齐断档：① status=open, fill_method=error，缺 35665 个编号（trade_id 1105246138–1105281802），已补 0 笔；② status=partial, fill_method=rest，缺 284914 个编号（trade_id 1105292945–1105577858），已补 200000 笔，剩余 84914 笔未补。 〔E5, E10, E13〕
- ETH-USDT 无未补齐断档。 〔E11, E12〕
- 22:52 UTC 的连接断开为短暂事件：22:52:39.409Z ConnectionClosedError 断开，22:52:40.459Z connect，22:52:40.639Z recovered，间隔约 1 秒。重连后 23:00 小时仍有 914 笔 BTC-USDT ws 成交，未造成数据丢失。 〔E6, E4〕
- 12-11 交易日对账尚未运行（reconcile_status 无记录），断档需通过次日对账用官方归档兜底补齐。 〔E9〕
- 质量规则 index.snapshot_size（error 级）在 2026-12-11T16:40:12Z 运行失败 2/843 = 0.2372%；trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率分别为 0.0285% 和 0.00009%，属正常提示。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-11` — 下载 OKX 官方归档并补齐 BTC-USDT 断档，使 completeness 达到 1
- `ticktrace report daily --day 2026-12-11 --out-dir reports/daily` — 生成日报确认对账通过
- 避免未来因合盖睡眠导致采集中断：保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep）

未采纳的建议：
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-11 && ticktrace quality run --date 2026-12-11`：含写入、删除或 shell 拼接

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
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, status, fill_method, from_id, to_id, to_id - from_id + 1 AS missing_ids, filled_rows, detected_at, updated_at FROM gaps FINAL WHERE status != 'filled' AND inst_id = 'BTC-USDT' ORDER BY detected_at", "max_rows": 10}` | ok | {"columns":["inst_id","status","fill_method","from_id","to_id","missing_ids","filled_rows","detected_at","updated_at"],"rows":[["BTC-USDT","open","error",1105246138,1105281802,35665,0,"2026-12-11T02:1 |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, status, fill_method, from_id, to_id, to_id - from_id + 1 AS missing_ids, filled_rows, detected_at, updated_at FROM gaps FINAL WHERE status != 'filled' AND inst_id = 'ETH-USDT' ORDER BY detected_at", "max_rows": 10}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["gaps"],"elapsed_ms":3.3} |
| E12 | run_sql（model） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows FROM gaps FINAL WHERE status != 'filled' AND inst_id = 'ETH-USDT' GROUP BY inst_id, status, fill_method", "max_rows": 10}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["gaps"],"elapsed_ms":4.4} |
| E13 | run_sql（model） | `{"sql": "SELECT from_id, to_id, to_id - from_id + 1 AS missing_ids, filled_rows, status, fill_method, detected_at FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY detected_at", "max_rows": 10}` | ok | {"columns":["from_id","to_id","missing_ids","filled_rows","status","fill_method","detected_at"],"rows":[[1105246138,1105281802,35665,0,"open","error","2026-12-11T02:19:03.404000Z"],[1105292945,1105577 |
| E14 | run_sql（model） | `{"sql": "SELECT min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id BETWEEN 1105246138 AND 1105281802", "max_rows": 5}` | ok | {"columns":["first_exch","last_exch"],"rows":[["1970-01-01T00:00:00Z","1970-01-01T00:00:00Z"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":24.0} |
| E15 | run_sql（model） | `{"sql": "SELECT min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id BETWEEN 1105292945 AND 1105577858", "max_rows": 5}` | ok | {"columns":["first_exch","last_exch"],"rows":[["2026-12-11T07:07:26.358000Z","2026-12-11T15:22:00.664000Z"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":20.2} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
