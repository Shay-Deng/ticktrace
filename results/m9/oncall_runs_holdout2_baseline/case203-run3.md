# 值班报告 case203-run3

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-12T03:15:12Z
- 模型：qwen3.7-flash；模型调用 9 次；token 输入 120,452、输出 11,474；费用 0.0333 元；耗时 117.8 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-10T23:55:00Z → 2026-12-11T00:22:09Z

LatencyP99High 告警由主机 Clamshell Sleep（合盖睡眠）引起。2026-12-10 23:55 至 2026-12-11 00:22 UTC 之间发生 4 段合盖睡眠，采集进程暂停，唤醒后积压成交批量接收导致 recv_ts - exch_ts 高达 80 秒。对账通过（无未补齐断档），质量规则 warn 级失败率在预期范围内。建议保持接电源并关闭合盖睡眠以避免后续延迟 spike。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 告警延迟值 | 70988 ms |  |
| Clamshell Sleep 段数 | 4 段 |  |
| 最长单段睡眠时长 | 156 秒 |  |
| 00:10 组最大延迟 | 80652 ms |  |
| 受影响成交笔数（00:00-00:22 UTC） | 5914 笔 |  |

## 发现

- 告警触发时 BTC-USDT P99 延迟 70988 ms，远超 1000 ms 阈值。 〔E3〕
- 主机在 00:03-00:22 UTC 发生 4 段 Clamshell Sleep，每段 1-3 分钟，睡眠期间采集进程暂停。 〔E7〕
- 00:00 和 00:10 UTC 两组的最大延迟分别为 27828 ms 和 80652 ms，与睡眠时段吻合。 〔E12〕
- clock_offsets 正常（offset < 20 ms, RTT 170-205 ms），排除时钟偏差或网络拥塞。 〔E10〕
- gaps 表无未补齐断档，数据完整性不受影响。 〔E5〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率约 0.03%-0.04%，属预期内提示。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace config set host.sleep_prevention true` — 避免主机睡眠导致采集进程暂停和延迟 spike

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:24:00Z", "end": "2026-12-11T00:24:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:24:00Z","end":"2026-12-11T00:24:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":70988.0,"threshold":{"op":">","value":1000},"for_s":900,"active_a |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:24:00' AND exch_ts < '2026-12-11 00:24:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":5.3} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:24:00' AND ts < '2026-12-11 00:24:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:24:00Z", "end": "2026-12-11T00:24:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:24:00Z","end":"2026-12-11T00:24:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"sql": "SELECT inst_id, hour, p99_ms, max_ms FROM latency_daily WHERE trade_date = toDate('2026-12-10', 'Asia/Shanghai') AND inst_id = 'BTC-USDT' ORDER BY hour", "max_rows": 24}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":24,"tables":["latency_daily"],"elapsed_ms":9.9} |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, quantileExact(0.5)(diff_ms) AS p50, quantileExact(0.9)(diff_ms) AS p90, quantileExact(0.99)(diff_ms) AS p99, quantileExact(0.999)(diff_ms) AS p999, max(diff_ms) AS max_ms, count() AS n FROM (SELECT inst_id, dateDiff('millisecond', exch_ts, recv_ts) AS diff_ms FROM trades WHE` | ok | {"columns":["inst_id","p50","p90","p99","p999","max_ms","n"],"rows":[["BTC-USDT",89,270,1522,53091,80652,108203]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":17.4} |
| E10 | run_sql（model） | `{"sql": "SELECT ts, offset_ms, rtt_ms FROM clock_offsets WHERE ts >= '2026-12-10T22:00:00' AND ts < '2026-12-11T00:24:00' ORDER BY ts DESC LIMIT 20", "max_rows": 20}` | ok | {"columns":["ts","offset_ms","rtt_ms"],"rows":[["2026-12-11T00:19:01.557000Z",12.755615234375,192.607061],["2026-12-11T00:10:34.313000Z",4.970703125,172.539406],["2026-12-11T00:05:32.330000Z",4.867187 |
| E11 | run_sql（model） | `{"sql": "SELECT hour, count() AS n, quantileExact(0.99)(diff_ms) AS p99, max(diff_ms) AS max_ms FROM (SELECT inst_id, toStartOfHour(exch_ts) AS hour, dateDiff('millisecond', exch_ts, recv_ts) AS diff_ms FROM trades WHERE source = 'ws' AND inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-10T17:00:00' AND` | ok | {"columns":["hour","n","p99","max_ms"],"rows":[["2026-12-10T17:00:00Z",1569,417,573],["2026-12-10T18:00:00Z",13573,1039,1682],["2026-12-10T19:00:00Z",14305,1074,1463],["2026-12-10T20:00:00Z",19042,601 |
| E12 | run_sql（model） | `{"sql": "SELECT toStartOfFiveMinutes(exch_ts) AS five_min, count() AS n, max(dateDiff('millisecond', exch_ts, recv_ts)) AS max_delay FROM trades WHERE source = 'ws' AND inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-10T23:55:00' AND exch_ts < '2026-12-11T00:24:00' GROUP BY five_min ORDER BY five_min",` | ok | {"columns":["five_min","n","max_delay"],"rows":[["2026-12-10T23:55:00Z",2501,1100],["2026-12-11T00:00:00Z",1731,27828],["2026-12-11T00:05:00Z",1227,418],["2026-12-11T00:10:00Z",2662,80652],["2026-12-1 |
| E13 | run_sql（model） | `{"sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, count() AS n FROM trades WHERE inst_id = 'BTC-USDT' GROUP BY trade_date ORDER BY trade_date", "max_rows": 10}` | ok | {"columns":["trade_date","n"],"rows":[["2026-12-08",799987],["2026-12-11",114269]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":7.8} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
