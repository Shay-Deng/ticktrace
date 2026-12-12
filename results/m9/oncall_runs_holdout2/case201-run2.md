# 值班报告 case201-run2

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T02:32:49Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 34,998、输出 8,106；费用 0.0135 元；耗时 77.7 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**warning**（规则 warning，模型 info）

2026-12-12T00:05 UTC 前后 BTC/ETH 采集延迟 P99 达到 2 秒以上，经排查不是主机睡眠导致。主机已于 2026-12-11T15:21:56Z 唤醒并正常运行超过 9 小时。延迟原因是行情突发（当分钟成交笔数达中位数 27.4 倍），导致交易所推送和本机处理变慢。该延迟仅持续 1 分钟，撑不满告警 15 分钟阈值，且附近无睡眠或断线事件，不构成事故。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 延迟持续时间 | 1 分钟 | E9 |
| 最高延迟 | 2365 ms | E9 |
| 成交笔数 vs 中位数 | 27.4 倍 | E9 |
| 主机唤醒时间 | 2026-12-11T15:21:56Z UTC | E7 |
| 距唤醒时长 | 9.5 小时 | E7 |

## 发现

- L13 延迟事件（2026-12-12T00:05:00Z → 2026-12-12T00:06:00Z，最高 2,365 ms）附近无主机睡眠和断线事件，成交笔数激增 27.4 倍，属于行情突发导致的短暂延迟，不构成事故。 〔E7, E8, E9〕
- 主机自 2026-12-11T15:21:56Z 唤醒后正常运行，当前时间 2026-12-12T00:30:00Z 距唤醒已超 9 小时，无睡眠迹象。 〔E7〕
- 对账通过（E1），数据完整；质量规则 index.snapshot_size 失败率 0.2372%（error 级），trades_volume_jump 和 trades_ts_disorder 为 warn 级提示，失败率低。 〔E1, E2〕
- BTC-USDT 存在未补齐断档（E5）：status=open/fill_method=error（缺 35,665 编号）和 status=partial/fill_method=rest（缺 284,914 编号，已补 200,000 笔），这些是之前睡眠期间产生的，次日对账会兜底补齐。 〔E5〕

## 观察项

- BTC-USDT 有两个未补齐断档：status=open/fill_method=error（缺 35,665 编号）和 status=partial/fill_method=rest（缺 284,914 编号，已补 200,000 笔），需关注后续对账是否兜底补齐。
- 质量规则 index.snapshot_size 为 error 级，失败率 0.2372%，detail 显示是 zz500 成分股数量变化（n=499），建议检查阈值是否需调整。
- trades_volume_jump 和 trades_ts_disorder 为 warn 级规则，每天万分之几的失败是预期的，记为观察项。
- BTC/ETH 在 2026-12-11T01:00:00Z 到 2026-12-11T15:00:00Z 之间没有 ws 成交，是主机睡眠（S1）期间的正常现象，次日对账会兜底。

## 建议操作（只是建议，需人工确认后执行）

- 确认 BTC-USDT 未补齐断档是否在次日对账中被归档兜底补齐（风险：低）
- 检查 index.snapshot_size 规则阈值是否需调整以适应 zz500 成分股数量变化（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-11T00:30:00Z", "end": "2026-12-12T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-11T00:30:00Z","end":"2026-12-12T00:30:00Z"},"row_count":3,"failed_rows":3,"failed_rules":["index_members.index.snapshot_size","trade |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 00:30:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-11T00:00:00Z",3427],["BTC-USDT","2026-12-11T02:00:00Z",11142],["BTC-USDT","2026-12-11T15:00:00Z",42842],["BTC-USDT","2026-12-11T1 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","error",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-11 00:30:00' AND ts < '2026-12-12 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["disconnect","ConnectionClosedError",5,"2026-12-11T00:38:33.494000Z","2026-12-11T22:52:39.409000Z"],["disconnect","gaierror",10,"2026-12- |
| E7 | host_power_log（rule） | `{"start": "2026-12-11T00:30:00Z", "end": "2026-12-12T00:30:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-11T00:30:00Z","end":"2026-12-12T00:30:00Z","min_minutes":0},"counts":{"sleep":2381,"wake":3,"darkwake":2378},"asleep_periods":[{"start":"2026-12-11T00:35:55Z","end":"2026-12 |
| E8 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-11 00:30:00' AND ts < '20` | ok | {"columns":["minute","disconnects","recovered","reasons","first_ts","last_ts"],"rows":[["2026-12-11T00:38:00Z",12,0,["ConnectionClosedError","gaierror"],"2026-12-11T00:38:33.494000Z","2026-12-11T00:38 |
| E9 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 00:30:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":["inst_id","minute","trades","p99_ms","trades_vs_median"],"rows":[["BTC-USDT","2026-12-11T00:35:00Z",280,6945,1.4],["ETH-USDT","2026-12-11T00:35:00Z",135,5539,1.5],["BTC-USDT","2026-12-11T0 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
