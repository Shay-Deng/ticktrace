# 值班报告 case3-run2

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T19:07:11Z
- 模型：qwen3.7-flash；模型调用 1 次；token 输入 12,207、输出 2,000；费用 0.0040 元；耗时 19.2 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

BTC-USDT 存在两个未补齐断档（open/error 缺 35665 笔，partial/rest 缺 84914 笔），告警 GapNotFilled 触发。根因是主机在 2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z 期间 Clamshell Sleep（合盖睡眠），采集进程暂停无法执行 REST 补档。唤醒后 REST 补档达到 20 万笔上限，剩余 84914 笔未补；另一断档补档过程出错。这两个断档将在 2026-12-12 的每日对账中用 OKX 官方归档兜底补齐（参考 E1 中 2026-12-10 对账已通过、completeness=1.0）。当前 2026-12-11 的对账尚未执行，故断档仍为 open/partial 状态。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 断档未补齐笔数 | 84914 笔 | E5 |
| open/error 断档缺失笔数 | 35665 笔 | E5 |
| 主机睡眠时长 | 14.73 小时 | E7 |
| 主机睡眠起止 | 2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z | E7 |

## 发现

- BTC-USDT 有两个未补齐断档：open/error 缺 35665 笔（补档出错），partial/rest 缺 84914 笔（REST 补档达上限） 〔E5〕
- 主机在 2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z 期间 Clamshell Sleep，采集进程暂停 〔E7〕
- collector_events 显示 2026-12-11T00:38:34Z 后无事件，15:22:00Z 才重新连接，与睡眠时段一致 〔E6〕
- ws 成交在 2026-12-11T01:00:00Z 到 2026-12-11T15:00:00Z 间断绝，与睡眠时段吻合 〔E4〕
- 2026-12-10 对账已通过（completeness=1.0），证明归档兜底机制正常 〔E1〕
- 告警值 84914.0 对应 partial/rest 断档未补齐笔数（284914-200000=84914） 〔E3, E5〕

## 建议操作（只是建议，需人工确认后执行）

- 无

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
