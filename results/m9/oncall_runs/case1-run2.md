# 值班报告 case1-run2

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-12T01:59:16Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 39,552、输出 8,378；费用 0.0146 元；耗时 74.0 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:35:55Z → 2026-12-11T15:21:56Z（按时间线事件 S2）

2026-12-11T00:03:01Z 至 2026-12-11T15:21:56Z，主机因 Clamshell Sleep 进入睡眠状态，采集进程暂停，导致 BTC-USDT 和 ETH-USDT 实时 ws 成交中断约 15.2 小时。期间产生多个断档，REST 补档受限于 20 万笔上限及一次补档错误，未能完全补齐。次日对账已通过官方归档（archive）将完整率恢复至 1.0。告警 GapNotFilled 反映的是 REST 补档未完成状态，非最终数据缺失。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 中断时长 | 15.2 小时 | E7 |
| 中断起止 | 2026-12-11T00:03:01Z → 2026-12-11T15:21:56Z UTC | E7 |
| 未补断档笔数 (BTC-USDT) | 84914 笔 | E5 |
| 对账完整率 | 1.0 | E1 |
| GapNotFilled 告警值 | 84914 | E3 |

## 发现

- 主机在 2026-12-11 凌晨至下午发生 Clamshell Sleep，累计睡眠约 15.1 小时（S1 19 分钟 + S2 14.77 小时），采集进程在此期间完全暂停。 〔E7〕
- S2 睡眠期间 BTC-USDT 和 ETH-USDT 无任何 ws 成交，与 E4 中 01:00~15:00 无成交一致。 〔E4, E7〕
- 睡眠期间及唤醒后出现多起断线（D4~D7）和延迟尖峰（L8~L11），均归因于睡眠导致。 〔E8, E9〕
- BTC-USDT 存在 2 个未通过 REST 完全补齐的断档（open/error 35,665 笔 + partial/rest 剩余 84,914 笔），由 S2 长时间睡眠导致。 〔E5〕
- 2026-12-10 交易日对账已通过归档补齐，完整率 1.0，最终数据无缺失。 〔E1〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率极低，属预期内提示。 〔E2〕
- L12、L13 延迟尖峰（15:41~15:54 UTC）附近无睡眠/断线，成交笔数为中位数 5.5~31.8 倍，属行情突发，不构成事故。 〔E9〕

## 建议操作（只是建议，需人工确认后执行）

- 防止后续交易日再次因合盖睡眠导致采集中断，建议保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep）。（风险：低）
- 检查系统电源管理设置，禁用自动合盖睡眠策略。（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"GapNotFilled","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":84914.0,"threshold":{"op":">","value":0},"for_s":1800,"active_at":" |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","error",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 16:00:00' AND ts < '2026-12-11 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",10,"2026-12-10T17:50:10.991000Z","2026-12-11T15:22:00.616000Z"],["connect","wss://ws.okx.com/ws |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z","min_minutes":0},"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:03:01Z","end":"2026-12 |
| E8 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 16:00:00' AND ts < '20` | ok | {"columns":["minute","disconnects","recovered","reasons","first_ts","last_ts"],"rows":[["2026-12-10T17:55:00Z",1,1,["fault_injected"],"2026-12-10T17:55:52.429000Z","2026-12-10T17:55:53.729000Z"],["202 |
| E9 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":["inst_id","minute","trades","p99_ms","trades_vs_median"],"rows":[["ETH-USDT","2026-12-10T17:50:00Z",76,1519,0.8],["BTC-USDT","2026-12-10T18:06:00Z",394,1039,1.6],["ETH-USDT","2026-12-10T18 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
