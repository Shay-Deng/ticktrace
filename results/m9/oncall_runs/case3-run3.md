# 值班报告 case3-run3

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T22:19:35Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 26,695、输出 4,926；费用 0.0093 元；耗时 44.3 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

BTC-USDT 存在两个未通过 REST 补齐的断档（一个 open/error 缺 35665 笔，一个 partial/rest 缺 84914 笔中剩余未补），由主机合盖睡眠导致。主机在 2026-12-11T00:38:04Z 到 2026-12-11T15:21:56Z 期间 Clamshell Sleep，采集进程暂停，WebSocket 连接断开产生断档。REST 补档尝试失败（fill_method=error 和 partial）。虽然次日对账已通过官方归档兜底（completeness=1.0，passed=true），但断档本身未通过实时补档机制补齐，符合 incident 定义。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 主机睡眠时长 | 14.73 小时 | E7 |
| 未补齐断档数量 | 2 个 | E5 |
| open/error 断档缺失笔数 | 35665 笔 | E5 |
| partial/rest 断档剩余缺失笔数 | 84914 笔 | E5 |
| 对账完整率 | 1.0 % | E1 |

## 发现

- BTC-USDT 有两个未通过 REST 补齐的断档：一个 status=open fill_method=error 缺 35665 笔已补 0 笔，一个 status=partial fill_method=rest 缺 284914 笔中已补 200000 笔剩余 84914 笔 〔E5〕
- 主机在 2026-12-11T00:38:04Z 到 2026-12-11T15:21:56Z 期间处于 Clamshell Sleep，时长 14.73 小时，采集进程在此期间暂停 〔E7〕
- collector_events 显示 2026-12-11T00:38:34Z 开始 gaierror 断线，2026-12-11T15:22:01Z 才 recovered，与睡眠时间吻合 〔E6〕
- BTC-USDT 和 ETH-USDT 在 2026-12-11T01:00:00Z 到 2026-12-11T15:00:00Z 之间没有 ws 成交，证实采集中断 〔E4〕
- GapNotFilled 告警正在触发，当前值 84914.0，对应 partial 断档剩余未补笔数 〔E3〕
- 2026-12-10 交易日的对账 passed=true，completeness=1.0，归档数据已兜底补齐所有缺失 〔E1〕

## 建议操作（只是建议，需人工确认后执行）

- 避免后续类似情况，保持笔记本接电源并关闭合盖睡眠功能，确保采集进程持续运行（风险：低）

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

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
