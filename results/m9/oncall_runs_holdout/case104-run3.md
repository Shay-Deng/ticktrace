# 值班报告 case104-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T21:47:30Z
- 模型：qwen3.7-flash；模型调用 8 次；token 输入 113,241、输出 5,163；费用 0.0268 元；耗时 51.6 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：latency（延迟超标）
- 严重度：**warning**（规则 info，模型 warning）
- 影响时段（UTC）：2026-12-11T00:00:00Z → 2026-12-11T00:30:00Z

2026-12-11T00:00:00Z 至 00:30:00Z 期间，ETH-USDT 实时采集 P99 延迟从正常的 ~987ms 飙升至 ~47616ms（约 47.6 秒）。根因是 WebSocket 连接在此期间因 pong_timeout 发生多次断线（4 次 disconnect），重连后收到的成交数据中部分成交的 exch_ts 早于断线时刻，而 recv_ts 为重连后才记录，导致延迟计算值异常升高。时钟偏差（±13ms）和 RTT（~180ms）均正常，排除时钟问题。

## 发现

- 00:00–00:30 窗口内 ETH-USDT ws 成交 P99 延迟为 47616ms，远高于正常时段的 987ms。 〔E10, E11〕
- 该窗口内发生 4 次 pong_timeout 断线和 4 次 recovered，连接不稳定导致部分成交 recv_ts 远晚于 exch_ts。 〔E12〕
- clock_offsets 显示时钟偏差仅 ±13ms，RTT ~180ms，排除时钟或网络往返时间问题。 〔E13〕
- BTC-USDT 和 ETH-USDT 在 01:00–02:00 及 03:00–15:00 期间均无 ws 成交，是后续主机睡眠（00:38–15:22）导致的连锁后果。 〔E4, E7〕
- BTC-USDT 存在 1 个 open 断档（缺 35665 编号，fill_method=error）和 1 个 partial 断档（缺 284914 编号，已补 200000 笔），需次日对账用归档兜底。 〔E5〕

## 观察项

- 质量规则 trades_volume_jump 和 trades_ts_disorder 在 2026-12-10 有少量失败（319/1119793 和 1/1119793），均为 warn 级，属预期之内的提示（E2）。
- reconcile_status 显示 2026-12-10 两个交易对 completeness=1.0、passed=true，归档对账已通过（E1）。
- 当前 active_alerts 无 firing 或 pending 告警（E3）。

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程在夜间暂停。（风险：低）
- 检查 WebSocket 连接的 pong/heartbeat 配置，适当缩短 timeout 间隔或增加重试策略，减少 pong_timeout 导致的断线。（风险：低）
- 对 BTC-USDT 的 open 和 partial 断档，等每日作业跑完对账后用 reconcile_status 确认完整率为 1；如需提前处理可执行 ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-11。（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","error",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 16:00:00' AND ts < '2026-12-11 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",10,"2026-12-10T17:50:10.991000Z","2026-12-11T15:22:00.616000Z"],["connect","wss://ws.okx.com/ws |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z","min_minutes":10},"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:38:04Z","end":"2026-1 |
| E8 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, count() AS n, quantileExactWeighted(0.99)(recv_ts - exch_ts) AS p99_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id"}` | tool_error | [sql_error] NUMBER_OF_ARGUMENTS_DOESNT_MATCH：Aggregate function quantileExactWeighted requires two arguments. (NUMBER_OF_ARGUMENTS_DOESNT_MATCH)) |
| E9 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, count() AS n, quantile(0.99)(recv_ts - exch_ts) AS p99_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id"}` | ok | {"columns":["inst_id","n","p99_ms"],"rows":[["ETH-USDT",2418,"47.616641"]],"row_count":1,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms":14.0} 注意：这条 SQL 把两个时间列直接相减，ClickHouse 给出的单位是秒 |
| E10 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, count() AS n, quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id"}` | ok | {"columns":["inst_id","n","p99_ms"],"rows":[["ETH-USDT",2418,47616.379999999874]],"row_count":1,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms":6.3} |
| E11 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, count() AS n, quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10 23:00:00' AND exch_ts < '2026-12-11 00:00:00' GROUP BY inst_id"}` | ok | {"columns":["inst_id","n","p99_ms"],"rows":[["ETH-USDT",11934,987.0900000000001]],"row_count":1,"truncated":false,"max_rows":100,"tables":["trades"],"elapsed_ms":10.1} |
| E12 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-11 00:00:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts"}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["disconnect","pong_timeout",4,"2026-12-11T00:18:34.997000Z","2026-12-11T00:22:43.766000Z"],["connect","wss://ws.okx.com/ws/v5/business",2 |
| E13 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT ts, offset_ms, rtt_ms FROM clock_offsets WHERE ts >= '2026-12-11 00:00:00' AND ts < '2026-12-11 00:30:00' ORDER BY ts LIMIT 10"}` | ok | {"columns":["ts","offset_ms","rtt_ms"],"rows":[["2026-12-11T00:00:15.800000Z",-1.843017578125,174.205836],["2026-12-11T00:05:32.330000Z",4.8671875,174.871716],["2026-12-11T00:10:34.313000Z",4.97070312 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
