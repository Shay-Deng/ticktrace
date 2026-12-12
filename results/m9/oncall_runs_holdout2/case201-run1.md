# 值班报告 case201-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T02:31:23Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 35,805、输出 8,290；费用 0.0138 元；耗时 85.5 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：gap_fill_incomplete（断档补齐不完整（REST 补档上限、窗口或报错））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:35:55Z → 2026-12-11T15:21:56Z（按时间线事件 S1）

BTC-USDT 存在 2 个未补齐断档（1 个 open/error 缺 35,665 编号，1 个 partial/rest 缺 284,914 编号已补 200,000 笔），由 2026-12-11T00:38Z 至 15:21Z 主机长时间睡眠导致 REST 补档失败/达上限。需次日对账用官方归档兜底。另，00:05 UTC 延迟尖峰系行情突发（成交 27.4 倍中位数）导致，非主机睡眠，不构成事故。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 未补齐断档数 | 2 个 | E5 |
| open 断档缺失编号 | 35665 笔 | E5 |
| partial 断档缺失编号 | 284914 笔 | E5 |
| partial 断档已补笔数 | 200000 笔 | E5 |
| 主机睡眠时长 | 14.73 小时 | E7 |
| ws 成交缺失时段 | 01:00-02:00Z 和 03:00-15:00Z | E4 |

## 发现

- BTC-USDT 有 1 个 open/error 断档（缺 35,665 编号，已补 0 笔）和 1 个 partial/rest 断档（缺 284,914 编号，已补 200,000 笔），REST 补档因上限 200,000 笔或报错未能完成。 〔E5〕
- 主机 S1 于 2026-12-11T00:38:04Z 至 15:21:56Z 睡眠 14.73 小时（Clamshell Sleep），导致该时段 ws 成交缺失（E4）、延迟尖峰 L1/L2 及断线 D1/D2。 〔E7, E4, E9, E8〕
- 质量规则 index.snapshot_size（error 级）失败率 0.2372%（2/843），疑似阈值不合理，需人工检查 config/quality.yaml。 〔E2〕
- 2026-12-12T00:05 UTC 延迟尖峰（P99 2,365 ms）由行情突发导致成交笔数达中位数 27.4 倍，附近无睡眠/断线，不构成事故。 〔E9〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-11` — BTC-USDT 断档 REST 补档失败/达上限，需手动触发对账用官方归档补齐
- 修复 index.snapshot_size 规则误报，需检查并调整 config/quality.yaml 中的阈值（风险：修改阈值需人工评审，确保不影响真实异常检测）
- 保持接电并关闭合盖睡眠以避免采集中断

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
