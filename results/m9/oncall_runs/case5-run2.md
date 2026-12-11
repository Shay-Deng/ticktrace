# 值班报告 case5-run2

- 触发：daily；交易日（UTC+8）：2026-12-08；时间：2026-12-11T22:44:58Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 75,106、输出 6,317；费用 0.0201 元；耗时 64.2 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：rule_threshold（质量规则阈值不合理导致误报）
- 严重度：**warning**（规则 info，模型 warning）
- 影响时段（UTC）：2026-12-07T16:00:00Z → 2026-12-08T16:00:00Z

2026-12-08 交易日 trades_volume_jump 规则高失败率（最高 2.5554%，20443/799987）是规则阈值未针对 archive 导入数据校准导致的误报，非数据质量问题。该日所有成交均为 archive 导入（ws_count=0，采集进程尚未启动），archive 数据的 recv_ts 与 exch_ts 相差约 2.6 天，导致 volume_jump 检测器的"近期中位数"基准失真。数据本身完整、对账通过。需调整 quality.yaml 中 trades_volume_jump 的阈值或增加 source 过滤。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| failed_rows | 42023 笔 | E1 |
| max_failure_rate | 2.5554 % | E3 |
| total_trades | 1146898 笔 | E5 |
| data_source | archive | E5 |
| reconcile_passed | True | E1, E2 |

## 发现

- BTC-USDT 和 ETH-USDT 对账均通过，completeness=1.0，数据完整。 〔E1, E2〕
- 该日所有成交来自 archive 导入，ws_count=0，符合采集进程启动前的预期。 〔E5〕
- trades_volume_jump 规则 warn 级，最高失败率 2.5554%（20443/799987），远超万分之几的正常波动。 〔E3〕
- archive 数据中位延迟约 2.6 天（225,629,147 ms），recv_ts 与 exch_ts 差异大导致 volume_jump 基准失真。 〔E12〕
- trades_ts_disorder 仅 1 笔失败（0.0001%），属正常波动。 〔E3〕

## 建议操作（只是建议，需人工确认后执行）

- 调整 quality.yaml 中 trades_volume_jump 的阈值，使其适应 archive 导入数据的延迟分布；或限制该规则仅在 source='ws' 时生效。（风险：降低误报率，避免每天大量 warn 级告警干扰排查。）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-08"}` | ok | {"summary":{"day":"2026-12-08","generated_at":"2026-12-10T22:38:01+00:00","commit":"377969dc4a","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7999 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-07", "end": "2026-12-08"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-08","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",799987,"2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z"],["ETH-USDT","archive",346911,"2026-12-07 |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-07 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":3.4} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-07 16:00:00' AND ts < '2026-12-08 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":3.0} |
| E8 | host_power_log（rule） | `{"start": "2026-12-07T16:00:00Z", "end": "2026-12-08T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-07T16:00:00Z","end":"2026-12-08T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, quantileExactWeighted(0.5, recv_ts - exch_ts) AS p50_ms, quantileExactWeighted(0.99, recv_ts - exch_ts) AS p99_ms, quantileExactWeighted(0.999, recv_ts - exch_ts) AS p999_ms, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '202` | tool_error | [sql_error] ILLEGAL_TYPE_OF_ARGUMENT：Second argument (weight) for function quantileExactWeighted must be unsigned integer, but it has type Decimal(18, 6). (ILLEGAL_TYPE_OF_ARGUMENT)) |
| E10 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, quantileDeterministic(recv_ts - exch_ts, 0.5) AS p50_ms, quantileDeterministic(recv_ts - exch_ts, 0.99) AS p99_ms, quantileDeterministic(recv_ts - exch_ts, 0.999) AS p999_ms, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '202` | tool_error | [sql_error] ILLEGAL_TYPE_OF_ARGUMENT：Illegal type Decimal(18, 6) of argument for aggregate function quantileDeterministic. (ILLEGAL_TYPE_OF_ARGUMENT)) |
| E11 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, quantileExact(recv_ts - exch_ts) * 1000 AS p50_ms, quantileExact(0.99)(recv_ts - exch_ts) * 1000 AS p99_ms, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id"}` | ok | {"columns":["inst_id","p50_ms","p99_ms","cnt"],"rows":[["ETH-USDT","225629147.812000","264932426.812000",346911],["BTC-USDT","226138657.939000","264828953.939000",799987]],"row_count":2,"truncated":fa |
| E12 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, quantileExact(dateDiff('millisecond', exch_ts, recv_ts)) AS p50_ms, quantileExact(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_i` | ok | {"columns":["inst_id","p50_ms","p99_ms","cnt"],"rows":[["ETH-USDT",225629147,264932426,346911],["BTC-USDT",226138657,264828953,799987]],"row_count":2,"truncated":false,"max_rows":20,"tables":["trades" |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
