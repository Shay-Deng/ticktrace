# 值班报告 case203-run1

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-12T02:44:23Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 31,522、输出 5,073；费用 0.0104 元；耗时 47.5 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:03:01Z → 2026-12-11T00:22:09Z（按时间线事件 S1）

LatencyP99High 告警触发（BTC-USDT，当前值 70988 ms）由主机合盖睡眠引起。主机在 2026-12-11T00:03:01Z 至 00:22:09Z 期间进入 Clamshell Sleep（4 段共 19 分钟），采集进程暂停，唤醒后积压成交集中到达导致延迟飙升（P99 最高 80210 ms）。睡眠期间的数据缺口将由次日对账用官方归档补齐。根因事件 S1 为 2026-12-11T00:03:01Z → 00:22:09Z 的主机睡眠。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 睡眠起止 | 2026-12-11T00:03:01Z → 2026-12-11T00:22:09Z UTC |  |
| 睡眠时长 | 19 分钟 |  |
| 延迟峰值 | 80210 ms |  |
| 告警当前值 | 70988 ms |  |

## 发现

- 告警 LatencyP99High 触发，BTC-USDT 当前值 70988 ms，超过阈值 1000 ms 〔E3〕
- 主机在 2026-12-11T00:03:01Z 至 00:22:09Z 发生 4 段 Clamshell Sleep，总时长约 19 分钟，入睡原因为合盖 〔E7〕
- 延迟尖峰（00:03-00:13 UTC）落在睡眠期间或唤醒后 10 分钟内，BTC-USDT P99 最高 80210 ms，ETH-USDT 最高 79099 ms 〔E9〕
- 断线 D4（00:18:34Z）和 D5（00:22:43Z）的 pong_timeout 是睡眠导致连接超时的结果，非独立网络故障 〔E8, E7〕
- gaps 表无未补齐断档（open/partial/error），对账尚未运行（实时采集刚开始） 〔E1, E5〕

## 观察项

- 非睡眠期间的延迟尖峰（L1-L7，如 18:06、18:59、19:53、22:42、23:57 UTC）持续仅 1-2 分钟，伴随成交笔数显著升高（最高为窗口中位数 23.9 倍），不构成事故
- trades_volume_jump 和 trades_ts_disorder 是 warn 级提示规则，每天有万分之几的失败是正常的
- reconcile_status 返回空是因为实时采集从 2026-12-10 17:50 UTC 才开始，每日作业处理前一天，2026-12-10 的对账要等到 2026-12-11 10:00 UTC+8 才会生成

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程被挂起导致延迟尖峰和数据采集中断（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:24:00Z", "end": "2026-12-11T00:24:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:24:00Z","end":"2026-12-11T00:24:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"LatencyP99High","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":70988.0,"threshold":{"op":">","value":1000},"for_s":900,"active_a |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:24:00' AND exch_ts < '2026-12-11 00:24:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.6} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:24:00' AND ts < '2026-12-11 00:24:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:24:00Z", "end": "2026-12-11T00:24:00Z", "min_minutes": 0, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:24:00Z","end":"2026-12-11T00:24:00Z","min_minutes":0},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[{"start":"2026-12-11T00:03:01Z","end":"2026-12-11T00 |
| E8 | run_sql（rule） | `{"sql": "SELECT toStartOfMinute(ts) AS minute, countIf(kind = 'disconnect') AS disconnects, countIf(kind = 'recovered') AS recovered, groupUniqArrayIf(detail, kind = 'disconnect') AS reasons, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:24:00' AND ts < '20` | ok | {"columns":["minute","disconnects","recovered","reasons","first_ts","last_ts"],"rows":[["2026-12-10T17:55:00Z",1,1,["fault_injected"],"2026-12-10T17:55:52.429000Z","2026-12-10T17:55:53.729000Z"],["202 |
| E9 | run_sql（rule） | `{"sql": "WITH per AS (SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n, quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99 FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:24:00' AND exch_ts < '2026-12-11 00:24:00' GROUP BY inst_id, m) SELECT p.ins` | ok | {"columns":["inst_id","minute","trades","p99_ms","trades_vs_median"],"rows":[["ETH-USDT","2026-12-10T17:50:00Z",76,1519,0.9],["BTC-USDT","2026-12-10T18:06:00Z",394,1039,1.9],["ETH-USDT","2026-12-10T18 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
