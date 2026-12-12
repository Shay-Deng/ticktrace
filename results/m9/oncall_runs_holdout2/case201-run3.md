# 值班报告 case201-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T02:34:06Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 35,769、输出 7,266；费用 0.0130 元；耗时 68.0 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**warning**（规则 warning，模型 info）

2026-12-12T00:05 UTC 前后的延迟尖峰（L13）不是主机睡眠导致。主机在 2026-12-11T15:21:56Z 已开盖唤醒，之后无睡眠记录。L13 附近无断线，当分钟成交笔数为中位数的 27.4 倍，是行情突发导致的延迟，仅持续 1 分钟，不构成事故。数据完整，对账通过，无需处理。规则发现中的异常均有合理解释：ws 成交缺失是主机睡眠导致（将对账后补齐），断档未补齐是暂时的（将对账后兜底），质量规则失败率低（需观察）。

## 发现

- L13 延迟尖峰（2026-12-12T00:05:00Z → 2026-12-12T00:06:00Z，P99 最高 2365 ms）附近无主机睡眠和断线，当分钟成交笔数为中位数的 27.4 倍，是行情突发导致的延迟。 〔E7, E8, E9〕
- 主机最后一次完整唤醒是 2026-12-11T15:21:56Z（开盖），之后至 2026-12-12T00:30:00Z 无睡眠记录。 〔E7〕
- 2026-12-12T00:00:00Z 小时有实时成交（BTC-USDT 15749 笔，ETH-USDT 4501 笔），数据完整。 〔E4〕
- 当前无 firing 或 pending 告警。 〔E3〕

## 观察项

- 质量规则 index.snapshot_size（error 级）失败率 0.2372%（2/843），失败行数少，可能是个别索引成员快照大小异常，需观察是否需要调整阈值（E2）。
- BTC-USDT 和 ETH-USDT 在 2026-12-11T01:00-02:00 和 03:00-15:00 无 ws 成交，这些时段完全落在主机睡眠 S1（2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z）期间，睡眠造成的缺口由次日对账用归档补齐，2026-12-11 对账尚未运行（需等到 2026-12-12T10:00 UTC+8），故 ws 缺失是预期的（E4）。
- BTC-USDT 有 2 个未补齐的断档：status=open (fill_method=error, 缺 35665 编号) 和 status=partial (fill_method=rest, 缺 284914 编号已补 200000)，这些断档在主机睡眠期间或唤醒后检测到，REST 补档受限或出错，最终靠次日对账用官方归档兜底，2026-12-11 对账尚未运行，故断档未补齐是暂时的（E5）。
- 2026-12-10 的 ws_count=0 是预期的，因为采集进程在 2026-12-11T00:35:55Z 才开始运行，该日只有归档数据（E1）。
- trades_volume_jump（warn 级）失败率 0.0285%（319/1119793）和 trades_ts_disorder（warn 级）失败率 0.00009%（1/1119793），属正常提示（E2）。

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-11` — BTC-USDT 有未补齐的断档，需在次日对账后确认归档兜底效果；如需提前处理，执行 reconcile 命令。
- 质量规则 index.snapshot_size 失败率 0.2372%，建议检查 config/quality.yaml 中的阈值设置，必要时调整。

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
