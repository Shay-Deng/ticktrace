# 值班报告 case202-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T03:07:01Z
- 模型：qwen3.7-flash；模型调用 8 次；token 输入 111,094、输出 10,244；费用 0.0304 元；耗时 110.1 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

BTC-USDT 在 12-11 00:10-00:20 UTC 期间的延迟升高是由主机 Clamshell Sleep（合盖睡眠）导致的。主机于 00:15:54Z 入睡、00:18:09Z 唤醒，睡眠期间采集进程暂停，唤醒后延迟短暂升高。数据完整，无断档未补齐，告警已恢复，不构成事故。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 受影响时长 | 135 seconds | E7 |
| 入睡时间 | 2026-12-11T00:15:54Z | E7 |
| 唤醒时间 | 2026-12-11T00:18:09Z | E7 |
| 未补齐断档数 | 0 gaps | E5 |

## 发现

- 主机在 2026-12-11 00:15:54Z 至 00:18:09Z 期间处于 Clamshell Sleep 状态，采集进程暂停运行 〔E7〕
- gaps 表为空，无未补齐的断档，数据完整性正常 〔E5〕
- 当前无 firing 或 pending 告警，问题已恢复 〔E3〕
- collector_events 显示正常的 connect/recovered 循环，无异常断开 〔E6〕
- 质量规则失败均为 warn 级，失败率极低，属正常提示 〔E2〕

## 观察项

- 质量规则 trades_volume_jump 和 trades_ts_disorder 每天有万分之几的失败，属 warn 级正常提示，非事故
- reconcile_status 返回空结果是因为实时采集从 2026-12-10 17:50 UTC 才开始，每日作业尚未处理 12-11 交易日

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程因主机睡眠而暂停（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:24:00Z", "end": "2026-12-11T00:24:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:24:00Z","end":"2026-12-11T00:24:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:24:00' AND exch_ts < '2026-12-11 00:24:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.9} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:24:00' AND ts < '2026-12-11 00:24:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:24:00Z", "end": "2026-12-11T00:24:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:24:00Z","end":"2026-12-11T00:24:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"sql": "SELECT inst_id, toDate(exch_ts, 'Asia/Shanghai') AS trade_date, toStartOfHour(exch_ts) AS hour, count() AS samples, quantile(0.99)(recv_ts - exch_ts) / 1000 AS p99_sec FROM trades WHERE source = 'ws' AND inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:` | ok | {"columns":["inst_id","trade_date","hour","samples","p99_sec"],"rows":[["BTC-USDT","2026-12-11","2026-12-10T17:00:00Z",1569,"0.000417"],["BTC-USDT","2026-12-11","2026-12-10T18:00:00Z",13573,"0.001039" |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, exch_ts, recv_ts, dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE source = 'ws' AND inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-10 00:10:00' AND exch_ts < '2026-12-10 00:20:00' ORDER BY exch_ts LIMIT 50", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":6.5} |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, exch_ts, recv_ts, dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE source = 'ws' AND inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-11 00:10:00' AND exch_ts < '2026-12-11 00:20:00' ORDER BY exch_ts LIMIT 50", "max_rows": 50}` | ok | {"columns":["inst_id","exch_ts","recv_ts","latency_ms"],"rows":[["BTC-USDT","2026-12-11T00:10:00.045000Z","2026-12-11T00:10:00.122768Z",77],["BTC-USDT","2026-12-11T00:10:00.045000Z","2026-12-11T00:10: |
| E11 | run_sql（model） | `{"sql": "SELECT trade_date, inst_id, hour, p99_ms FROM latency_daily WHERE trade_date = '2026-12-11' AND inst_id = 'BTC-USDT' ORDER BY hour", "max_rows": 24}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":24,"tables":["latency_daily"],"elapsed_ms":5.2} |
| E12 | run_sql（model） | `{"sql": "SELECT count() FROM trades WHERE source = 'ws' AND inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-11 00:15:00' AND exch_ts < '2026-12-11 00:20:00'", "max_rows": 10}` | ok | {"columns":["count()"],"rows":[[611]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":12.0} |
| E13 | run_sql（model） | `{"sql": "SELECT count() FROM trades WHERE source = 'ws' AND inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-11 00:15:00' AND exch_ts < '2026-12-11 00:18:00'", "max_rows": 10}` | ok | {"columns":["count()"],"rows":[[424]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":9.1} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
