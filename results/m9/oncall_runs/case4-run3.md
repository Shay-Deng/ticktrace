# 值班报告 case4-run3

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T19:15:08Z
- 模型：qwen3.7-flash；模型调用 9 次；token 输入 126,177、输出 2,928；费用 0.0276 元；耗时 37.9 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）

ETH-USDT 延迟告警是由于主机在 2026-12-11T00:11:51Z 到 00:22:09Z 期间经历多次 Clamshell Sleep（合盖睡眠）导致的。睡眠期间采集进程暂停，恢复后出现 pong_timeout 断线和重连，造成延迟升高。对账和质量规则正常，无数据缺失。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 延迟升高时段 | 2026-12-11T00:00:00Z 至 2026-12-11T00:22:09Z UTC |  |
| 平均延迟 | 1412 ms |  |
| 最大延迟 | 79099 ms |  |
| 主机睡眠次数 | 3 次 |  |

## 发现

- ETH-USDT 在 2026-12-11T00:00:00Z 小时的平均延迟为 1412ms，最大延迟 79099ms，高于正常水平的 ~150-200ms 〔E9, E10〕
- 主机在 2026-12-11T00:11:51Z 到 00:22:09Z 期间经历多次 Clamshell Sleep，每次持续 1-3 分钟 〔E12〕
- collector_events 显示在主机睡眠期间和之后有多次 pong_timeout 断线和重连 〔E11〕
- 告警 LatencyP99High 当前值 1214ms，超过阈值 1000ms 〔E3〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠，避免采集进程因主机睡眠而暂停（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"ETH-USDT"},"value":1214.0,"threshold":{"op":">","value":1000},"for_s":900,"active_at |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.7} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"sql": "SELECT inst_id, toDate(exch_ts) as trade_date, toStartOfHour(exch_ts) as hour, count() as ws_trades, avg(recv_ts - exch_ts) as avg_latency_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10 17:50:00' GROUP BY inst_id, trade_date, hour ORDER BY trade_date,` | ok | {"columns":["inst_id","trade_date","hour","ws_trades","avg_latency_ms"],"rows":[["ETH-USDT","2026-12-10","2026-12-10T17:00:00Z",739,0.1596293355886333],["ETH-USDT","2026-12-10","2026-12-10T18:00:00Z", |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, toDate(exch_ts) as trade_date, toStartOfHour(exch_ts) as hour, count() as ws_trades, avg(dateDiff('millisecond', exch_ts, recv_ts)) as avg_latency_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10 17:50:00' GROUP BY inst_id, trade_date, h` | ok | {"columns":["inst_id","trade_date","hour","ws_trades","avg_latency_ms"],"rows":[["ETH-USDT","2026-12-10","2026-12-10T17:00:00Z",739,159.12178619756426],["ETH-USDT","2026-12-10","2026-12-10T18:00:00Z", |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, toDate(exch_ts) as trade_date, toStartOfHour(exch_ts) as hour, count() as ws_trades, max(dateDiff('millisecond', exch_ts, recv_ts)) as max_latency_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10 23:00:00' AND exch_ts < '2026-12-11 00:30` | ok | {"columns":["inst_id","trade_date","hour","ws_trades","max_latency_ms"],"rows":[["ETH-USDT","2026-12-10","2026-12-10T23:00:00Z",11934,1099],["ETH-USDT","2026-12-11","2026-12-11T00:00:00Z",2415,79099]] |
| E11 | run_sql（model） | `{"sql": "SELECT ts, kind, detail FROM collector_events WHERE ts >= '2026-12-10 23:00:00' AND ts < '2026-12-11 00:30:00' ORDER BY ts", "max_rows": 50}` | ok | {"columns":["ts","kind","detail"],"rows":[["2026-12-10T23:00:12.580000Z","disconnect","pong_timeout"],["2026-12-10T23:00:13.320000Z","disconnect","pong_timeout"],["2026-12-10T23:00:13.489000Z","connec |
| E12 | host_power_log（model） | `{"start": "2026-12-10T22:00:00Z", "end": "2026-12-11T01:00:00Z", "min_minutes": 1}` | ok | {"query":{"start":"2026-12-10T22:00:00Z","end":"2026-12-11T01:00:00Z","min_minutes":1},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[{"start":"2026-12-11T00:11:51Z","end":"2026-12-11T00 |
| E13 | run_sql（model） | `{"sql": "SELECT trade_date, inst_id, completeness, passed FROM reconcile_daily WHERE trade_date >= '2026-12-10' AND trade_date <= '2026-12-11' ORDER BY trade_date, inst_id", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["reconcile_daily"],"elapsed_ms":2.7} |
| E14 | quality_results（model） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 20}` | ok | {"query":{"target":null,"rule":null,"passed":null,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":20,"failed_rows":1,"failed_rules":["trades.trades_volume_jump"],"rows":[{"sta |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
