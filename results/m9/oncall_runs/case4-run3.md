# 值班报告 case4-run3

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T21:42:29Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 86,752、输出 3,222；费用 0.0199 元；耗时 39.1 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:03:01Z → 2026-12-11T00:22:09Z

ETH-USDT 采集延迟 P99 超标（告警值 1214ms，实际分钟级 P99 最高达 79s）系主机合盖睡眠导致。主机在 2026-12-11T00:03:01Z~00:03:18Z、00:11:51Z~00:13:15Z、00:15:54Z~00:18:09Z、00:19:18Z~00:22:09Z 多次进入 Clamshell Sleep，采集进程暂停，唤醒后积压成交集中到达造成延迟飙升。对账最终会用归档补齐缺失数据，但实时延迟已超标。建议保持接电源并关闭合盖睡眠。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 受影响时长 | 约 19 分钟 minutes | E7 |
| ETH-USDT P99 最高延迟 | 79099 ms | E11 |
| 主机睡眠次数 | 4 times | E7 |
| 告警触发时间 | 2026-12-11T00:10:00Z UTC | E3 |

## 发现

- ETH-USDT 延迟 P99 在 00:03-00:13 UTC 期间飙升至 27,927ms 和 79,099ms，与主机 Clamshell Sleep 时段完全吻合。 〔E7, E11〕
- BTC-USDT 在同一时段也出现高延迟（57,491ms），说明所有采集进程都因主机睡眠暂停。 〔E9〕
- clock_offsets 偏差在 ±20ms 内，RTT 约 180-200ms，排除时钟偏差因素。 〔E12〕
- collector_events 显示 23:00 UTC 后有多次 pong_timeout 断连，网络不稳定可能是主机睡眠的前兆或伴随现象。 〔E6〕
- warn 级质量规则 trades_volume_jump 和 trades_ts_disorder 失败率分别为 0.04% 和 <0.001%，属手册预期的轻微提示，不构成事故。 〔E2〕
- gaps 表无未补齐断档，对账最终会兜底。 〔E5〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），确保采集进程持续运行（风险：低，常规运维操作）
- 如必须合盖，可配置 macOS 在接电源时禁止自动睡眠：systemsetup -setcomputersleep Never（风险：低，需确认不影响其他用途）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"ETH-USDT"},"value":1214.0,"threshold":{"op":">","value":1000},"for_s":900,"active_at |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:30:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":4.1} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:30:00' AND ts < '2026-12-11 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:30:00Z", "end": "2026-12-11T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:30:00Z","end":"2026-12-11T00:30:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"sql": "SELECT inst_id, toDate(exch_ts, 'Asia/Shanghai') AS trade_date, toStartOfHour(exch_ts) AS hour, count() AS samples, quantileExact(0.99)(recv_ts - exch_ts) / 1000 AS p99_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_` | ok | {"columns":["inst_id","trade_date","hour","samples","p99_ms"],"rows":[["BTC-USDT","2026-12-11","2026-12-10T17:00:00Z",1569,"0.000417"],["BTC-USDT","2026-12-11","2026-12-10T18:00:00Z",13573,"0.001039"] |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, toDate(exch_ts, 'Asia/Shanghai') AS trade_date, toStartOfHour(exch_ts) AS hour, count() AS samples, quantileExact(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:0` | ok | {"columns":["inst_id","trade_date","hour","samples","p99_ms"],"rows":[["BTC-USDT","2026-12-11","2026-12-10T17:00:00Z",1569,417],["BTC-USDT","2026-12-11","2026-12-10T18:00:00Z",13573,1039],["BTC-USDT", |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, toStartOfMinute(exch_ts) AS minute, count() AS cnt, quantileExact(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-10 23:00:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, mi` | ok | {"columns":["inst_id","minute","cnt","p99_ms"],"rows":[["ETH-USDT","2026-12-10T23:00:00Z",3816,788],["ETH-USDT","2026-12-10T23:01:00Z",574,301],["ETH-USDT","2026-12-10T23:02:00Z",197,161],["ETH-USDT", |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, toStartOfMinute(exch_ts) AS minute, count() AS cnt, quantileExact(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_ms FROM trades WHERE source = 'ws' AND inst_id = 'ETH-USDT' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 00:30:00' GROUP BY inst_id, mi` | ok | {"columns":["inst_id","minute","cnt","p99_ms"],"rows":[["ETH-USDT","2026-12-11T00:00:00Z",230,185],["ETH-USDT","2026-12-11T00:01:00Z",50,134],["ETH-USDT","2026-12-11T00:02:00Z",57,254],["ETH-USDT","20 |
| E12 | run_sql（model） | `{"sql": "SELECT ts, offset_ms, rtt_ms FROM clock_offsets WHERE ts >= '2026-12-10 22:00:00' AND ts < '2026-12-11 00:30:00' ORDER BY ts LIMIT 20", "max_rows": 30}` | ok | {"columns":["ts","offset_ms","rtt_ms"],"rows":[["2026-12-10T22:00:02.931000Z",3.37841796875,187.660791],["2026-12-10T22:05:04.911000Z",10.423095703125,181.756663],["2026-12-10T22:10:06.993000Z",5.5493 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
