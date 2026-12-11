# 值班报告 case3-run2

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T21:17:57Z
- 模型：qwen3.7-flash；模型调用 5 次；token 输入 72,867、输出 5,445；费用 0.0189 元；耗时 57.2 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：gap_fill_incomplete（断档补齐不完整（REST 补档上限、窗口或报错））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

BTC-USDT 有两个未补齐的断档：一个 open/error（35,665 编号未补），一个 partial/rest（284,914 编号中已补 200,000，剩余 84,914 未补）。REST 补档上限 200,000 笔导致部分断档无法完全补齐；另一个断档补档过程出错。这些断档是由主机合盖睡眠（Clamshell Sleep）从 2026-12-11T00:38:04Z 到 2026-12-11T15:21:56Z 期间采集进程暂停形成的。2026-12-10 交易日对账已通过（completeness=1.0），但 2026-12-11 交易日对账尚未运行，需等待每日作业或手动 reconcile 兜底。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 主机睡眠时长 | 14.73 小时 | E7 |
| 未补齐断档编号数 | 84914 个 | E5, E10 |
| open/error 断档编号数 | 35665 个 | E5, E10 |
| partial/rest 断档总编号数 | 284914 个 | E5, E10 |
| partial/rest 断档已补笔数 | 200000 笔 | E5, E10 |

## 发现

- 主机合盖睡眠导致采集进程暂停，形成大断档 〔E7, E4, E6〕
- REST 补档达到上限 200,000 笔，无法完全补齐 284,914 个编号的断档 〔E5, E10〕
- 另一个断档补档过程出错（fill_method=error） 〔E5, E10〕
- 2026-12-10 交易日对账已通过，completeness=1.0 〔E1〕
- 2026-12-11 交易日对账尚未运行 〔E8〕
- 告警 GapNotFilled 触发值 84914 对应 partial/rest 断档未补齐部分 〔E3, E5〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-11` — 手动下载归档并补齐 2026-12-11 交易日数据
- 保持接电源并关闭合盖睡眠，避免后续采集中断（风险：主机睡眠会导致采集进程暂停，形成断档）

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
| E9 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT source, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY source ORDER BY cnt DESC"}` | ok | {"columns":["source","cnt"],"rows":[["rest",375406],["ws",241426]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":19.5} |
| E10 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT from_id, to_id, status, fill_method, filled_rows, (to_id - from_id + 1) AS missing_ids FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY from_id"}` | ok | {"columns":["from_id","to_id","status","fill_method","filled_rows","missing_ids"],"rows":[[1105246138,1105281802,"open","error",0,35665],[1105292945,1105577858,"partial","rest",200000,284914]],"row_co |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
