# 值班报告 case4-run1

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T17:49:03Z
- 模型：qwen3.7-flash；模型调用 18 次；token 输入 216,052、输出 3,639；费用 0.0461 元；耗时 60.0 秒；结束原因：forced:max_tokens

## 结论

- 状态：**insufficient_evidence**；类别：unknown（原因不明）
- 严重度：**warning**（规则 warning，模型 warning）

ETH-USDT 延迟告警（P99 1214ms > 1000ms）已触发，但现有证据不足以确定根因。trades 表计算的 recv_ts - exch_ts P99 仅约 0.03ms，与 Prometheus histogram 报告的 1214ms 差异巨大；clock_offsets 显示本机时钟偏差仅 ~12ms、RTT ~180ms，均正常。最近有多次 pong_timeout 断线重连（00:18-00:22 UTC），但无法确认是否与延迟升高直接相关。需要进一步排查：Prometheus histogram 指标的具体定义和采集方式、断线期间延迟分布、以及交易所侧推送延迟。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 告警持续时间 | 900 seconds |  |
| 当前 P99 延迟 | 1214 ms |  |
| trades 表 P99 延迟 | 0.03 ms |  |
| clock offset | 12 ms |  |

## 发现

- Prometheus LatencyP99High 告警 firing：ETH-USDT P99 = 1214ms，阈值 >1000ms，从 00:10 UTC 开始持续超过 900 秒。 〔E3, E4〕
- collector_events 显示 00:18-00:22 UTC 有多次 pong_timeout 导致的 disconnect/reconnect，连接在几秒内恢复。 〔E17〕
- trades 表计算 ETH-USDT ws 数据 recv_ts - exch_ts 的 P99 仅约 0.03ms，远低于告警值。 〔E19, E20〕
- clock_offsets 显示本机时钟偏差约 12ms、RTT 约 180ms，无异常。 〔E21〕
- reconcile_status 在 2026-12-09 至 2026-12-11 区间返回 0 行，说明每日对账作业尚未生成结果。 〔E1〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 有失败，但均为 warn 级别，属于预期之内的提示性告警。 〔E2〕

## 还缺的证据

- Prometheus histogram 指标 ticktrace_latency_ms_bucket 的具体定义和计算方式
- 断线期间（00:18-00:22 UTC）的延迟详细分布
- 交易所 OKX 侧的推送延迟情况
- 采集进程内部处理队列是否有积压

## 观察项

- 质量规则 trades_volume_jump 和 trades_ts_disorder 失败率为 warn 级别，eth-usdt btc-usdt 均有少量失败，属正常现象。
- collector_events 中 00:18-00:22 UTC 出现多次 pong_timeout 断线，每次恢复时间在几秒内，未触发 CollectorDown 或 WebSocketDisconnected 告警。
- latency_daily 表中尚无 ETH-USDT 在 2026-12-10 之后的数据，说明每日作业尚未完成延迟计算。

## 建议操作（只是建议，需人工确认后执行）

- 确认 Prometheus histogram 指标 ticktrace_latency_ms_bucket 的定义，区分是交易所时间差还是内部处理延迟，以便正确解读告警。（风险：低）
- 检查采集进程内部处理队列状态，确认是否有消息积压导致延迟升高。（风险：低）
- 联系 OKX 或检查网络层 RTT，确认是否为交易所侧推送延迟问题。（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"ETH-USDT"},"value":1214.0,"threshold":{"op":">","value":1000},"for_s":900,"active_at |
| E4 | active_alerts（model） | `{"include_rules": true}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"ETH-USDT"},"value":1214.0,"threshold":{"op":">","value":1000},"for_s":900,"active_at |
| E5 | run_sql（model） | `{"sql": "SELECT inst, hour, p50, p99, p999 FROM latency_daily WHERE inst = 'ETH-USDT' AND date >= '2026-12-10' ORDER BY hour", "max_rows": 50}` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier `inst` in scope SELECT inst, hour, p50, p99, p999 FROM latency_daily WHERE (inst = 'ETH-USDT') AND (date >= '2026-12-10') ORDER BY hour ASC |
| E6 | run_sql（model） | `{"sql": "SELECT kind, detail, duration_ms, exch_ts FROM collector_events FINAL WHERE inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10T16:00:00Z' ORDER BY exch_ts DESC LIMIT 30", "max_rows": 50}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E7 | sql_schema（model） | `{}` | ok | {"database":"ticktrace_oncall_eval","tables":{"ashare_adj_factor":[["code","LowCardinality(String)"],["ex_date","Date"],["fore_factor","Decimal(18, 8)"],["back_factor","Decimal(18, 8)"],["adjust_facto |
| E8 | run_sql（model） | `{"sql": "SELECT trade_date, inst_id, hour, p50_ms, p99_ms, p999_ms, max_ms FROM latency_daily WHERE inst_id = 'ETH-USDT' AND trade_date >= '2026-12-10' ORDER BY trade_date, hour", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["latency_daily"],"elapsed_ms":5.2} |
| E9 | run_sql（model） | `{"sql": "SELECT ts, kind, detail, duration_ms FROM collector_events FINAL WHERE ts >= '2026-12-10T16:00:00Z' ORDER BY ts DESC LIMIT 30", "max_rows": 50}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E10 | run_sql（model） | `{"sql": "SELECT ts, kind, detail FROM collector_events FINAL WHERE ts >= '2026-12-10T16:00:00Z' ORDER BY ts DESC LIMIT 20", "max_rows": 30}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E11 | run_sql（model） | `{"sql": "SELECT count() FROM collector_events FINAL WHERE ts >= '2026-12-10T16:00:00Z'", "max_rows": 5}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E12 | run_sql（model） | `{"sql": "SELECT count() FROM collector_events WHERE ts >= '2026-12-10T16:00:00Z'", "max_rows": 5}` | tool_error | [sql_error] TYPE_MISMATCH：Cannot convert string '2026-12-10T16:00:00Z' to type DateTime64(3, 'UTC'): while executing function greaterOrEquals on arguments __table2.ts DateTime64(3, 'UTC') DateTime64(s |
| E13 | run_sql（model） | `{"sql": "SELECT count() FROM collector_events WHERE ts >= toDateTime64('2026-12-10 16:00:00', 3, 'UTC')", "max_rows": 5}` | ok | {"columns":["count()"],"rows":[[35]],"row_count":1,"truncated":false,"max_rows":5,"tables":["collector_events"],"elapsed_ms":7.6} |
| E14 | run_sql（model） | `{"sql": "SELECT ts, kind, detail, duration_ms FROM collector_events FINAL WHERE ts >= toDateTime64('2026-12-10 16:00:00', 3, 'UTC') ORDER BY ts DESC LIMIT 30", "max_rows": 50}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E15 | run_sql（model） | `{"sql": "SELECT ts, kind FROM collector_events FINAL WHERE ts >= toDateTime64('2026-12-10 16:00:00', 3, 'UTC') ORDER BY ts DESC LIMIT 10", "max_rows": 20}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E16 | run_sql（model） | `{"sql": "SELECT ts, kind FROM collector_events WHERE ts >= toDateTime64('2026-12-10 16:00:00', 3, 'UTC') ORDER BY ts DESC LIMIT 10", "max_rows": 20}` | ok | {"columns":["ts","kind"],"rows":[["2026-12-11T00:22:45.132000Z","recovered"],["2026-12-11T00:22:44.782000Z","recovered"],["2026-12-11T00:22:44.707000Z","connect"],["2026-12-11T00:22:44.614000Z","conne |
| E17 | run_sql（model） | `{"sql": "SELECT ts, kind, detail FROM collector_events WHERE ts >= toDateTime64('2026-12-10 16:00:00', 3, 'UTC') ORDER BY ts DESC LIMIT 50", "max_rows": 60}` | ok | {"columns":["ts","kind","detail"],"rows":[["2026-12-11T00:22:45.132000Z","recovered","first data after reconnect"],["2026-12-11T00:22:44.782000Z","recovered","first data after reconnect"],["2026-12-11 |
| E18 | run_sql（model） | `{"sql": "SELECT hour, quantileExactWeighted(0.99)(recv_ts - exch_ts) / 1000 AS p99_ms FROM (SELECT toHour(recv_ts) AS hour, recv_ts, exch_ts FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND recv_ts >= toDateTime64('2026-12-10 16:00:00', 3, 'UTC')) GROUP BY hour ORDER BY hour", "max_rows"` | tool_error | [sql_error] NUMBER_OF_ARGUMENTS_DOESNT_MATCH：Aggregate function quantileExactWeighted requires two arguments. (NUMBER_OF_ARGUMENTS_DOESNT_MATCH)) |
| E19 | run_sql（model） | `{"sql": "SELECT toHour(recv_ts) AS hour, quantile(0.99)(recv_ts - exch_ts) / 1000 AS p99_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND recv_ts >= toDateTime64('2026-12-10 16:00:00', 3, 'UTC') GROUP BY hour ORDER BY hour", "max_rows": 30}` | ok | {"columns":["hour","p99_ms"],"rows":[[0,"0.047667"],[17,"0.000415"],[18,"0.001618"],[19,"0.001323"],[20,"0.000785"],[21,"0.000576"],[22,"0.001232"],[23,"0.000987"]],"row_count":8,"truncated":false,"ma |
| E20 | run_sql（model） | `{"sql": "SELECT quantile(0.99)(recv_ts - exch_ts) / 1000 AS p99_ms FROM trades WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND recv_ts >= toDateTime64('2026-12-10 23:50:00', 3, 'UTC')", "max_rows": 5}` | ok | {"columns":["p99_ms"],"rows":[["0.027649"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":11.9} |
| E21 | run_sql（model） | `{"sql": "SELECT ts, offset_ms, rtt_ms FROM clock_offsets ORDER BY ts DESC LIMIT 10", "max_rows": 20}` | ok | {"columns":["ts","offset_ms","rtt_ms"],"rows":[["2026-12-11T00:26:51.741000Z",12.681396484375,181.117553],["2026-12-11T00:19:01.557000Z",12.755615234375,192.607061],["2026-12-11T00:10:34.313000Z",4.97 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
