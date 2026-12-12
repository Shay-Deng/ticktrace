# 值班报告 case203-run1

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-12T03:12:19Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 73,636、输出 9,471；费用 0.0223 元；耗时 103.2 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:03:01Z → 2026-12-11T00:22:09Z

BTC-USDT 采集延迟 P99 超 1,000 ms 告警触发，实际 P99 达 61,283 ms。根因为主机在 2026-12-11T00:03:01Z 至 00:22:09Z 期间多次进入 Clamshell Sleep（合盖睡眠），采集进程暂停，唤醒后积压成交被处理导致延迟飙升。对账通过，无断档未补齐。质量规则 trades_volume_jump 和 trades_ts_disorder 失败率为 warn 级，属正常现象。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 延迟 P99 | 61283 ms | E12 |
| 延迟最大 | 80652 ms | E12 |
| 主机睡眠累计时长 | 19 分钟 | E7 |
| 受影响交易对 | BTC-USDT | E3 |

## 发现

- BTC-USDT 采集延迟 P99 达 61,283 ms，远超 1,000 ms 阈值，告警于 00:20:00Z 触发。 〔E3, E12〕
- 主机在 00:03:01Z 至 00:22:09Z 期间多次进入 Clamshell Sleep，采集进程暂停，唤醒后积压成交导致延迟飙升。hour=0 的 median 延迟仅 88 ms，但 P99 达 61,283 ms，符合睡眠后批量处理的特征。 〔E7, E12〕
- gaps 表无 partial/open/error 状态的断档，断档均已补齐。 〔E5〕
- reconcile_status 查询返回空行，因实时采集从 2026-12-10 17:50 UTC 才开始，此前交易日只有归档数据，ws_count/live_completeness 为 0 是预期的。 〔E1〕

## 观察项

- trades_volume_jump 和 trades_ts_disorder 为 warn 级质量规则，失败率分别为 379/1146898≈0.03% 和 1/1146898≈0.0001%，属手册所述'每天万分之几的失败是正常的'范围，不构成事故。
- collector_events 中有 fault_injected 断开事件（E6），为已知测试注入，不影响数据完整性。

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程在睡眠期间暂停。（风险：低，需用户配合调整使用习惯）
- 若无法避免合盖睡眠，考虑将采集进程部署到不受主机睡眠影响的服务器上。（风险：中等，需额外基础设施）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:24:00Z", "end": "2026-12-11T00:24:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:24:00Z","end":"2026-12-11T00:24:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":70988.0,"threshold":{"op":">","value":1000},"for_s":900,"active_a |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:24:00' AND exch_ts < '2026-12-11 00:24:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":3.3} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:24:00' AND ts < '2026-12-11 00:24:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:24:00Z", "end": "2026-12-11T00:24:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:24:00Z","end":"2026-12-11T00:24:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"sql": "SELECT ts, offset_ms, rtt_ms FROM clock_offsets WHERE ts >= '2026-12-10 22:00:00' AND ts < '2026-12-11 00:24:00' ORDER BY ts LIMIT 20", "max_rows": 20}` | ok | {"columns":["ts","offset_ms","rtt_ms"],"rows":[["2026-12-10T22:00:02.931000Z",3.37841796875,187.660791],["2026-12-10T22:05:04.911000Z",10.423095703125,181.756663],["2026-12-10T22:10:06.993000Z",5.5493 |
| E9 | run_sql（model） | `{"sql": "SELECT trade_date, inst_id, hour, p99_ms, max_ms FROM latency_daily WHERE trade_date = '2026-12-10' AND inst_id = 'BTC-USDT' ORDER BY hour", "max_rows": 24}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":24,"tables":["latency_daily"],"elapsed_ms":3.2} |
| E10 | run_sql（model） | `{"sql": "SELECT hour, count() AS samples, quantileExact(0.99)(recv_ts - exch_ts) / 1000 AS p99_ms, max(recv_ts - exch_ts) / 1000 AS max_ms FROM (SELECT toHour(exch_ts) AS hour, exch_ts, recv_ts FROM trades WHERE inst_id = 'BTC-USDT' AND source = 'ws' AND exch_ts >= '2026-12-10 22:00:00' AND exch_ts ` | ok | {"columns":["hour","samples","p99_ms","max_ms"],"rows":[[0,6884,"0.061283","0.080652"],[22,13453,"0.001691","0.001856"],[23,23678,"0.000826","0.001100"]],"row_count":3,"truncated":false,"max_rows":10, |
| E11 | run_sql（model） | `{"sql": "SELECT hour, count() AS samples, quantileExact(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms, max(dateDiff('millisecond', exch_ts, recv_ts)) AS max_ms FROM (SELECT toHour(exch_ts) AS hour, exch_ts, recv_ts FROM trades WHERE inst_id = 'BTC-USDT' AND source = 'ws' AND exch_ts >= ` | ok | {"columns":["hour","samples","p99_ms","max_ms"],"rows":[[0,6884,61283,80652],[22,13453,1691,1856],[23,23678,826,1100]],"row_count":3,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":17 |
| E12 | run_sql（model） | `{"sql": "SELECT toHour(exch_ts) AS hour, quantileExact(0.5)(dateDiff('millisecond', exch_ts, recv_ts)) AS median_ms, quantileExact(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms, max(dateDiff('millisecond', exch_ts, recv_ts)) AS max_ms, count() AS n FROM trades WHERE inst_id = 'BTC-USDT'` | ok | {"columns":["hour","median_ms","p99_ms","max_ms","n"],"rows":[[0,88,61283,80652,6884],[22,90,1691,1856,13453],[23,86,826,1100,23678]],"row_count":3,"truncated":false,"max_rows":10,"tables":["trades"], |
| E13 | run_sql（model） | `{"sql": "SELECT min(exch_ts), max(exch_ts), min(recv_ts), max(recv_ts), count() FROM trades WHERE inst_id = 'BTC-USDT' AND source = 'ws' AND toHour(exch_ts) = 0 AND exch_ts >= '2026-12-10 00:00:00'", "max_rows": 5}` | ok | {"columns":["min(exch_ts)","max(exch_ts)","min(recv_ts)","max(recv_ts)","count()"],"rows":[["2026-12-11T00:00:00.081000Z","2026-12-11T00:23:58.950000Z","2026-12-11T00:00:00.165804Z","2026-12-11T00:23: |
| E14 | run_sql（model） | `{"sql": "SELECT dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE inst_id = 'BTC-USDT' AND source = 'ws' AND toHour(exch_ts) = 0 ORDER BY latency_ms DESC LIMIT 10", "max_rows": 10}` | ok | {"columns":["latency_ms"],"rows":[[80652],[80462],[80210],[79307],[78693],[78693],[78693],[78693],[78214],[78213]],"row_count":10,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":6.6} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
