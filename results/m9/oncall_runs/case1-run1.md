# 值班报告 case1-run1

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-12T01:57:57Z
- 模型：qwen3.7-flash；模型调用 3 次；token 输入 63,472、输出 8,650；费用 0.0196 元；耗时 79.2 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:35:55Z → 2026-12-11T15:21:56Z（按时间线事件 S2）

主机合盖睡眠（Clamshell Sleep）导致 BTC-USDT 和 ETH-USDT 实时采集中断约 14.73 小时（2026-12-11T00:35:55Z → 2026-12-11T15:21:56Z UTC）。中断期间产生 2 个未补齐断档（open 35665 编号、partial 284914 编号已补 200000），GapNotFilled 告警触发（值 84914）。对账尚未执行（交易日 2026-12-11 的对账将在 2026-12-12T02:00:00Z 运行），届时归档将兜底补齐所有断档。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 中断时长 | 14.73 hours |  |
| 中断时段 | 2026-12-11T00:35:55Z → 2026-12-11T15:21:56Z |  |
| 未补齐断档数 | 2 gaps |  |
| open gap 缺失编号 | 35665 |  |
| partial gap 剩余未补笔数 | 84914 |  |

## 发现

- 主机在 2026-12-11T00:35:55Z 进入 Clamshell Sleep（合盖睡眠），持续至 2026-12-11T15:21:56Z，共 14.73 小时。采集进程在此期间完全暂停，不采集也不记录断线事件。 〔E7〕
- BTC-USDT 和 ETH-USDT 的实时（ws）成交在 2026-12-11T00:35:55Z 到 2026-12-11T15:21:56Z 期间中断，对应主机睡眠 S2 时段。 〔E4, E7〕
- 中断期间产生 2 个未补齐断档：1 个 status=open/fill_method=error 缺 35665 编号，1 个 status=partial/fill_method=rest 缺 284914 编号已补 200000 笔（REST 上限）。 〔E5〕
- GapNotFilled 告警正在触发（warning），标签 inst=BTC-USDT，当前值 84914，反映 partial gap 剩余未补笔数。 〔E3〕
- 延迟尖峰 L8-L11 落在 S1/S2 期间或唤醒后 10 分钟内，由主机睡眠导致采集进程暂停、唤醒后积压成交集中到达引起。 〔E9〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 失败率极低（0.028% 和 0.00009%），severity=warn，属正常提示。 〔E2〕
- 2026-12-10 交易日对账已通过（completeness=1.0），但 2026-12-11 交易日对账尚未执行（将在 2026-12-12T02:00:00Z 运行），断档将由归档兜底补齐。 〔E1〕

## 建议操作（只是建议，需人工确认后执行）

- 保持主机接电源并关闭合盖睡眠（Clamshell Sleep），避免后续采集中断（风险：低）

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
