# 值班报告 case1-run1

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-12T03:49:48Z
- 模型：qwen3.7-flash；模型调用 5 次；token 输入 66,926、输出 9,427；费用 0.0209 元；耗时 88.8 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

2026-12-11 主机合盖睡眠（Clamshell Sleep）导致 BTC-USDT/ETH-USDT 实时采集中断约 14.73 小时（00:38–15:21 UTC）。中断期间采集进程暂停，产生 2 个未补齐断档（open/error 35665 编号 + partial/rest 284914 编号已补 200000 笔）。REST 补档受 2000 页上限限制无法完全补齐，需依赖次日对账用官方归档兜底。2026-12-10 交易日对账已通过（completeness=1.0），2026-12-11 交易日对账尚未执行。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 中断时长 | 14.73 小时 | E7 |
| 入睡时间 | 2026-12-11T00:38:04Z | E7 |
| 唤醒时间 | 2026-12-11T15:21:56Z | E7 |
| 未补齐断档数 | 2 | E5 |
| open断档缺失编号 | 35665 | E5 |
| partial断档缺失编号 | 284914 | E5 |
| partial断档已补笔数 | 200000 | E5 |

## 发现

- 主机合盖睡眠导致采集进程从 00:38:04Z 到 15:21:56Z 暂停，期间无实时成交采集 〔E7, E4〕
- 02:19 左右 darkwake 短暂唤醒使采集进程重连收到部分成交（02:19–02:44），但随后主机再次入睡 〔E8, E9〕
- BTC-USDT 有 2 个未补齐断档：open/error（35665 编号）和 partial/rest（284914 编号，REST 上限补了 200000 笔） 〔E5〕
- GapNotFilled 告警因 BTC-USDT 未补齐断档触发（E3），值为 84914 〔E3〕
- 2026-12-10 交易日对账已通过（completeness=1.0），2026-12-11 交易日对账尚未执行 〔E1, E10〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 均为 warn 级，失败率极低（0.028% 和 0.00009%），属正常提示 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程因主机睡眠而暂停
- 2026-12-12 10:00 UTC+8 每日作业会自动处理 2026-12-11 交易日，用官方归档补齐断档；如需提前处理可执行 ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-11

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
| E8 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, count() AS cnt, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 02:00:00' AND exch_ts < '2026-12-11 03:00:00' GROUP BY inst_id ORDER BY inst_id"}` | ok | {"columns":["inst_id","cnt","first_exch","last_exch"],"rows":[["BTC-USDT",11142,"2026-12-11T02:19:01.698000Z","2026-12-11T02:44:56.037000Z"],["ETH-USDT",3757,"2026-12-11T02:19:03.848000Z","2026-12-11T |
| E9 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT ts, kind, detail FROM collector_events WHERE ts >= '2026-12-11 02:18:00' AND ts < '2026-12-11 02:25:00' ORDER BY ts"}` | ok | {"columns":["ts","kind","detail"],"rows":[["2026-12-11T02:19:02.313000Z","disconnect","TimeoutError"],["2026-12-11T02:19:03.225000Z","connect","wss://ws.okx.com/ws/v5/business"],["2026-12-11T02:19:03. |
| E10 | reconcile_status（model） | `{"end": "2026-12-11", "start": "2026-12-11"}` | ok | {"query":{"start":"2026-12-11","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
