# 值班报告 case3-run3

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-12T03:54:53Z
- 模型：qwen3.7-flash；模型调用 3 次；token 输入 42,621、输出 7,172；费用 0.0143 元；耗时 64.3 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：gap_fill_incomplete（断档补齐不完整（REST 补档上限、窗口或报错））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

BTC-USDT 有两个未补齐断档：一个 fill_method=error（35665 个编号，补档过程出错），一个 partial rest（284914 个编号中已补 200000 笔达到 REST 上限，剩余 84914 笔未补）。告警 GapNotFilled 触发值为 84914。断档由主机合盖睡眠导致采集中断产生，次日对账会用归档兜底补齐。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 中断时长 | 14.73 小时 |  |
| open/error 断档缺失编号 | 35665 个 |  |
| partial/rest 断档剩余未补编号 | 84914 个 |  |
| 告警当前值 | 84914.0 |  |

## 发现

- 主机在 2026-12-11T00:38:04Z 进入 Clamshell Sleep，至 2026-12-11T15:21:56Z 唤醒，时长 14.73 小时。睡眠期间采集进程暂停，无 ws 成交，导致断档产生。 〔E7〕
- BTC-USDT 有两个未补齐断档：open/error 缺 35665 个编号已补 0 笔（补档过程出错）；partial/rest 缺 284914 个编号已补 200000 笔（REST 补档上限），剩余 84914 笔未补。 〔E5〕
- ws 成交在 2026-12-11T01:00:00Z 到 2026-12-11T02:00:00Z 和 2026-12-11T03:00:00Z 到 2026-12-11T15:00:00Z 之间中断，与主机睡眠时段吻合。 〔E4〕
- gaierror 断开发生在 2026-12-11T00:38:34Z，与主机入睡时间一致；之后直到 15:22 才出现新的 connect 事件。 〔E6〕
- 告警 GapNotFilled 当前值 84914.0，对应 partial 断档剩余未补编号数。 〔E3〕

## 建议操作（只是建议，需人工确认后执行）

- 保持主机接电源并关闭合盖睡眠，避免后续类似中断
- 检查 OKX REST 接口是否支持更长时间范围的查询，或考虑其他补档方式处理 fill_method=error 的断档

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
