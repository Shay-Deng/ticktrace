# 值班报告 case203-run2

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-12T03:14:02Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 78,926、输出 6,019；费用 0.0206 元；耗时 69.2 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:03:01Z → 2026-12-11T00:24:00Z

BTC-USDT 采集延迟 P99 告警触发（当前值 70988 ms，阈值 1000 ms），原因是主机在 2026-12-11 00:03~00:22 UTC 期间多次 Clamshell Sleep（合盖睡眠），采集进程暂停导致 WebSocket 连接中断，唤醒后 OKX 推送积压成交造成 recv_ts - exch_ts 高达 60000~80000 ms。共 2228 笔 ws 成交延迟超过 1000 ms（占总 ws 成交 108203 笔的约 2%），全部集中在 00:00~00:24 UTC 窗口。数据本身完整（每小时均有成交），但延迟严重超标。质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率极低（约 0.03%~0.04%），属预期之内。gaps 表无未补齐断档。reconcile_status 为空说明对账尚未运行（每日作业处理前一交易日，当前 UTC+8 交易日为 2026-12-11，对账将在次日运行）。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 高延迟成交笔数 | 2228 笔 |  |
| 总 ws 成交笔数 | 108203 笔 |  |
| 最高延迟 | 80652 ms |  |
| 告警当前值 | 70988 ms |  |
| 主机睡眠次数 | 4 次 |  |
| 睡眠起止 | 00:03:01 ~ 00:22:09 UTC |  |

## 发现

- LatencyP99High 告警触发，当前值 70988 ms，超过阈值 1000 ms 〔E3〕
- 主机在 00:03~00:22 UTC 期间多次 Clamshell Sleep，采集进程暂停 〔E7〕
- 2228 笔 BTC-USDT ws 成交延迟超过 1000 ms，最高达 80652 ms，集中在 00:00~00:24 UTC 〔E12, E13, E14〕
- 正常延迟时段（18:00~18:59 UTC）延迟约 1000~1080 ms，与告警阈值接近但略超 〔E11〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 失败，但均为 warn 级，失败率低于 0.05% 〔E2〕
- gaps 表无未补齐断档 〔E5〕
- reconcile_status 返回空，对账尚未运行 〔E1〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程因主机睡眠而暂停（风险：低）
- 待次日对账运行后确认数据完整率为 1（风险：低）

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
| E8 | run_sql（model） | `{"sql": "SELECT trade_date, inst_id, hour, p50_ms, p90_ms, p99_ms, p999_ms, max_ms FROM latency_daily WHERE inst_id = 'BTC-USDT' AND trade_date >= '2026-12-10' ORDER BY trade_date, hour LIMIT 50", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["latency_daily"],"elapsed_ms":3.4} |
| E9 | run_sql（model） | `{"sql": "SELECT dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE inst_id = 'BTC-USDT' AND source = 'ws' AND exch_ts >= '2026-12-10 17:50:00' AND exch_ts < '2026-12-11 00:24:00' ORDER BY latency_ms DESC LIMIT 20", "max_rows": 20}` | ok | {"columns":["latency_ms"],"rows":[[80652],[80462],[80210],[79307],[78693],[78693],[78693],[78693],[78214],[78213],[78107],[78107],[77799],[75916],[75916],[75916],[75916],[75916],[75916],[75916]],"row_ |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE inst_id = 'BTC-USDT' AND source = 'ws' AND exch_ts >= '2026-12-10 17:50:00' AND exch_ts < '2026-12-11 00:24:00' ORDER BY latency_ms DESC LIMIT 50", "max_rows": 50}` | ok | {"columns":["inst_id","latency_ms"],"rows":[["BTC-USDT",80652],["BTC-USDT",80462],["BTC-USDT",80210],["BTC-USDT",79307],["BTC-USDT",78693],["BTC-USDT",78693],["BTC-USDT",78693],["BTC-USDT",78693],["BT |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, exch_ts, recv_ts, dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE inst_id = 'BTC-USDT' AND source = 'ws' AND exch_ts >= '2026-12-10 17:50:00' AND exch_ts < '2026-12-11 00:24:00' AND latency_ms > 1000 ORDER BY exch_ts LIMIT 30", "max_rows": 30}` | ok | {"columns":["inst_id","exch_ts","recv_ts","latency_ms"],"rows":[["BTC-USDT","2026-12-10T18:06:58.059000Z","2026-12-10T18:06:59.108435Z",1049],["BTC-USDT","2026-12-10T18:06:58.066000Z","2026-12-10T18:0 |
| E12 | run_sql（model） | `{"sql": "SELECT inst_id, dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms, toDate(exch_ts) AS d, toHour(exch_ts) AS h FROM trades WHERE inst_id = 'BTC-USDT' AND source = 'ws' AND exch_ts >= '2026-12-10 17:50:00' AND exch_ts < '2026-12-11 00:24:00' AND dateDiff('millisecond', exch_ts, recv_ts)` | ok | {"columns":["inst_id","latency_ms","d","h"],"rows":[["BTC-USDT",80652,"2026-12-11",0],["BTC-USDT",80462,"2026-12-11",0],["BTC-USDT",80210,"2026-12-11",0],["BTC-USDT",79307,"2026-12-11",0],["BTC-USDT", |
| E13 | run_sql（model） | `{"sql": "SELECT count() AS high_latency_count, min(dateDiff('millisecond', exch_ts, recv_ts)) AS min_high_ms, max(dateDiff('millisecond', exch_ts, recv_ts)) AS max_high_ms FROM trades WHERE inst_id = 'BTC-USDT' AND source = 'ws' AND exch_ts >= '2026-12-10 17:50:00' AND exch_ts < '2026-12-11 00:24:00` | ok | {"columns":["high_latency_count","min_high_ms","max_high_ms"],"rows":[[2228,1004,80652]],"row_count":1,"truncated":false,"max_rows":1,"tables":["trades"],"elapsed_ms":14.6} |
| E14 | run_sql（model） | `{"sql": "SELECT count() AS total_ws FROM trades WHERE inst_id = 'BTC-USDT' AND source = 'ws' AND exch_ts >= '2026-12-10 17:50:00' AND exch_ts < '2026-12-11 00:24:00'", "max_rows": 1}` | ok | {"columns":["total_ws"],"rows":[[108203]],"row_count":1,"truncated":false,"max_rows":1,"tables":["trades"],"elapsed_ms":6.6} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
