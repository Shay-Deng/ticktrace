# 值班报告 case205-run2

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T02:36:49Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 34,861、输出 5,713；费用 0.0115 元；耗时 53.2 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**warning**（规则 warning，模型 info）

从 2026-12-11 16:32 UTC 开始到现在（00:30 UTC），BTC-USDT 和 ETH-USDT 的实时采集没有中断，每个小时都有稳定的 ws 成交（E4）。规则发现中提到的其他异常均属于 16:32 之前的事件或独立问题，已写进 observations。

## 发现

- 从 16:32 UTC 开始到现在，两个交易对每小时都有稳定的 ws 成交，没有中断 〔E4〕

## 观察项

- BTC-USDT 和 ETH-USDT 在 01:00-02:00 和 03:00-15:00 没有 ws 成交，是因为主机睡眠（S1，00:38:04Z→15:21:56Z）造成的（E7），这些时段在 16:32 之前
- BTC-USDT 有两个未补齐的断档：open/error 缺 35665 笔，partial/rest 缺 284914 笔已补 200000 笔，这些断档是在 02:19 和 15:22 检测到的，在 16:32 之前，需要等次日对账用官方归档兜底（E5）
- index.snapshot_size 规则失败 2/843=0.2372%，detail 显示 zz500 成分股数量为 499，可能是指数调整期间的正常现象，失败率低（0.24%），不构成大量失败（E2）
- trades_volume_jump 和 trades_ts_disorder 是 warn 级规则，失败是正常的观察项（E2）
- 所有延迟尖峰和断线都发生在主机睡眠期间或唤醒后不久，根因是主机睡眠（E7、E8、E9）
- 2026-12-10 的对账已通过，completeness=1.0（E1）

## 建议操作（只是建议，需人工确认后执行）

- 等次日对账后用 reconcile_status 确认断档已补齐（风险：无）
- 检查 index.snapshot_size 规则阈值，确认 zz500 成分股数量 499 是否是预期值（风险：低）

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
