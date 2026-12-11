# 值班报告 case3-run2

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T22:18:46Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 26,401、输出 5,252；费用 0.0095 元；耗时 48.8 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：gap_fill_incomplete（断档补齐不完整（REST 补档上限、窗口或报错））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

BTC-USDT 存在两个未补齐的断档（一个 status=open fill_method=error 缺 35,665 笔，一个 status=partial fill_method=rest 缺 284,914 笔已补 200,000 笔达到 REST 上限），导致 GapNotFilled 告警持续触发。根本原因是主机合盖睡眠（Clamshell Sleep）14.73 小时导致采集中断，唤醒后 REST 补档未能完全补齐。但 2026-12-10 交易日的对账已通过官方归档兜底补齐（completeness=1.0, passed=true），实际数据完整性不受影响。gaps 表状态未随对账更新为 filled 是告警持续触发的直接原因。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 主机睡眠时长 | 14.73 小时 |  |
| open 断档缺失笔数 | 35665 笔 |  |
| partial 断档缺失笔数 | 284914 笔 |  |
| partial 断档已补笔数 | 200000 笔 |  |
| 对账完整率 | 1.0 |  |

## 发现

- BTC-USDT 有两个未补齐的断档：一个 status=open fill_method=error 缺 35,665 笔已补 0 笔，一个 status=partial fill_method=rest 缺 284,914 笔已补 200,000 笔（REST 上限 20 万笔） 〔E5〕
- 主机在 2026-12-11T00:38:04Z 到 2026-12-11T15:21:56Z 期间处于 Clamshell Sleep，时长 14.73 小时，导致采集中断 〔E7〕
- collector_events 显示 00:38:34Z 出现 gaierror 断开，02:19:02Z 出现 TimeoutError 断开，之后直到 15:22:00Z 才重新连接，与主机睡眠时段吻合 〔E6〕
- ws 成交在 01:00-02:00 和 03:00-15:00 时段缺失，与主机睡眠时段一致 〔E4〕
- 2026-12-10 交易日 BTC-USDT 对账通过（completeness=1.0, passed=true），归档数据已补齐所有缺失 〔E1〕
- GapNotFilled 告警正在触发，当前值 84914.0 〔E3〕

## 建议操作（只是建议，需人工确认后执行）

- 保持采集主机接电源并关闭合盖睡眠，避免后续出现类似采集中断（风险：低）
- 检查 gaps 表状态是否在对账通过后应更新为 filled，若未更新需排查对账流程中 gaps 状态更新的逻辑（风险：低）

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
