# 值班报告 case205-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T02:35:15Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 110,976、输出 9,691；费用 0.0299 元；耗时 94.4 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：gap_fill_incomplete（断档补齐不完整（REST 补档上限、窗口或报错））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:35:55Z → 2026-12-11T15:21:56Z（按时间线事件 S1）

BTC-USDT 有 2 个未补齐断档（open/error 缺 35665 笔 + partial/rest 缺 84914 笔，共 120579 个成交编号），由主机睡眠 S1（00:35:55Z→15:21:56Z，14.73 小时）导致。REST 补档上限 20 万笔无法补齐大断档，open 状态断档补档出错。今日 10:00 UTC+8 每日作业将用官方归档兜底补齐。16:32 UTC 之后采集连续无中断。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 未补齐断档数 | 2 gaps | E5 |
| 未补齐成交编号总数 | 120579 trade_ids | E5 |
| 主机睡眠时长 | 14.73 hours | E7 |
| 16:32 后采集中断 | 0 intervals | E10, E13 |

## 发现

- BTC-USDT 有 1 个 open 断档（fill_method=error），缺 35665 个编号，已补 0 笔 〔E5〕
- BTC-USDT 有 1 个 partial 断档（fill_method=rest），缺 284914 个编号，已补 200000 笔（REST 上限） 〔E5〕
- 主机睡眠 S1（Clamshell Sleep）00:35:55Z→15:21:56Z，期间采集进程暂停，产生断档 〔E7〕
- 16:32 UTC 之后采集连续，ETH-USDT 52901 笔全为 ws，BTC-USDT 116793 笔 ws + 5 笔 rest 〔E10, E13〕
- index.snapshot_size 质量规则失败 2/843=0.2372%（error 级），需关注阈值 〔E2〕

## 观察项

- D4 断线（22:52:39Z）仅持续 1 秒，恢复正常，不影响采集连续性
- L4-L13 延迟尖峰附近无睡眠和断线，当分钟成交笔数为中位数的 3.9-38.1 倍，属行情突发导致的短暂延迟
- trades_volume_jump 和 trades_ts_disorder 为 warn 级规则，失败率较低，属正常提示

## 建议操作（只是建议，需人工确认后执行）

- 等今日 10:00 UTC+8 每日作业自动用归档补齐断档，对账后 completeness 应为 1（风险：无风险）
- 保持笔记本接电源并关闭合盖睡眠，避免采集进程暂停（风险：无风险）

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
| E10 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, count() AS total_trades, countIf(source = 'ws') AS ws_count, countIf(source = 'rest') AS rest_count, countIf(source = 'archive') AS archive_count FROM trades WHERE exch_ts >= '2026-12-11 16:32:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id"}` | ok | {"columns":["inst_id","total_trades","ws_count","rest_count","archive_count"],"rows":[["ETH-USDT",52901,52901,0,0],["BTC-USDT",116798,116793,5,0]],"row_count":2,"truncated":false,"max_rows":10,"tables |
| E11 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, count() AS total_trades, countIf(source = 'ws') AS ws_count, countIf(source = 'rest') AS rest_count FROM trades WHERE exch_ts >= '2026-12-11 00:30:00' AND exch_ts < '2026-12-11 16:32:00' GROUP BY inst_id"}` | ok | {"columns":["inst_id","total_trades","ws_count","rest_count"],"rows":[["ETH-USDT",194029,27465,166564],["BTC-USDT",273459,73459,200000]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades |
| E12 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, exch_ts, recv_ts, source FROM trades WHERE source = 'rest' AND exch_ts >= '2026-12-11 16:32:00' AND exch_ts < '2026-12-12 00:30:00' ORDER BY exch_ts"}` | ok | {"columns":["inst_id","exch_ts","recv_ts","source"],"rows":[["BTC-USDT","2026-12-11T22:52:39.364000Z","2026-12-11T22:52:45.898038Z","rest"],["BTC-USDT","2026-12-11T22:52:39.364000Z","2026-12-11T22:52: |
| E13 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, toStartOfMinute(exch_ts) AS minute, count() AS trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 16:32:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id, minute ORDER BY inst_id, minute LIMIT 100"}` | ok | {"columns":["inst_id","minute","trades"],"rows":[["BTC-USDT","2026-12-11T16:32:00Z",232],["BTC-USDT","2026-12-11T16:33:00Z",233],["BTC-USDT","2026-12-11T16:34:00Z",178],["BTC-USDT","2026-12-11T16:35:0 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
