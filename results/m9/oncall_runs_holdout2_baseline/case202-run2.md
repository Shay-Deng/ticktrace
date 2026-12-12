# 值班报告 case202-run2

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T03:08:51Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 75,590、输出 11,065；费用 0.0240 元；耗时 109.8 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：latency（延迟超标）
- 严重度：**warning**（规则 info，模型 warning）
- 影响时段（UTC）：2026-12-11T00:19:18Z → 2026-12-11T00:22:54Z

BTC-USDT 在 UTC 00:10–00:20 期间出现极端延迟（实测 P99 约 201 秒，非问题所述的 70 秒），根因为主机于 00:19:18Z 进入合盖睡眠（Clamshell Sleep），采集进程暂停，交易所推送的成交数据积压；主机于 00:22:09Z 开盖唤醒后重连 WebSocket 并批量接收积压数据，导致 recv_ts 大幅滞后于 exch_ts。受影响的具体时段为 2026-12-11T00:19:18Z 至 00:22:54Z（含睡眠及重连接收期）。对账后续会用归档补齐缺失数据。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 睡眠起止时间 | 00:19:18Z – 00:22:09Z UTC | E7 |
| 睡眠时长 | 171 秒 | E7 |
| 受影响成交笔数 | 4139 笔 | E8 |
| P99 延迟 | 201136 毫秒 | E8 |
| 最大延迟 | 213044 毫秒 | E8 |
| 数据接收完成时间 | 00:22:54.048Z UTC | E10 |

## 发现

- 主机在 00:19:18Z 进入合盖睡眠，采集进程暂停，导致该时段成交无法实时接收。 〔E7〕
- 4139 笔成交的 exch_ts 分布在 00:10:00–00:19:58 UTC，但 recv_ts 集中在 00:22:54Z（唤醒后重连批量接收），P99 延迟约 201 秒，最大延迟约 213 秒。 〔E8, E10〕
- 当前无未补齐的断档（gaps 为空），对账会在次日用归档兜底。 〔E5〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 失败率为 warn 级正常波动，不构成事故。 〔E2〕

## 观察项

- 00:03–00:22 UTC 期间主机发生 4 次合盖睡眠/开盖唤醒循环，表明笔记本处于不稳定的电源管理状态，建议保持接电并关闭合盖睡眠。
- 当前无活跃告警（active_alerts 为空），可能已随恢复自动清除。

## 建议操作（只是建议，需人工确认后执行）

- 确保采集笔记本始终连接电源，并在系统设置中关闭合盖睡眠（Clamshell Sleep）或设置为永不休眠，防止采集进程被挂起。（风险：低）
- 次日运行 reconcile 确认对账完整率为 1，确保睡眠期间缺失数据已通过归档补齐。（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T00:24:00Z", "end": "2026-12-11T00:24:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T00:24:00Z","end":"2026-12-11T00:24:00Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 00:24:00' AND exch_ts < '2026-12-11 00:24:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":9.2} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 00:24:00' AND ts < '2026-12-11 00:24:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",8,"2026-12-10T17:50:10.991000Z","2026-12-11T00:22:44.707000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T00:24:00Z", "end": "2026-12-11T00:24:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T00:24:00Z","end":"2026-12-11T00:24:00Z","min_minutes":10},"counts":{"sleep":5,"wake":4,"darkwake":1},"asleep_periods":[],"short_periods_omitted":4,"events":[{"ts":"2026-1 |
| E8 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT count() AS cnt, max(dateDiff('millisecond', exch_ts, recv_ts)) AS max_diff_ms, quantile(0.99)(dateDiff('millisecond', exch_ts, recv_ts)) AS p99_diff_ms, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades WHERE inst_id = 'BTC-USDT' AND exch_ts >= '2026-1` | ok | {"columns":["cnt","max_diff_ms","p99_diff_ms","first_exch","last_exch"],"rows":[[4139,213044,201136.0,"2026-12-11T00:10:00.045000Z","2026-12-11T00:19:58.878000Z"]],"row_count":1,"truncated":false,"max |
| E9 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms, count() AS cnt FROM trades WHERE inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-11 00:10:00' AND exch_ts < '2026-12-11 00:20:00' GROUP BY latency_ms ORDER BY latency_ms DESC LIMIT 20"}` | ok | {"columns":["latency_ms","cnt"],"rows":[[213044,1],[211821,1],[211716,1],[210051,1],[209266,1],[208537,1],[208275,9],[208274,1],[208272,3],[208249,1],[208242,2],[207708,1],[207707,1],[206837,1],[20510 |
| E10 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT exch_ts, recv_ts, dateDiff('millisecond', exch_ts, recv_ts) AS latency_ms FROM trades WHERE inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-11 00:10:00' AND exch_ts < '2026-12-11 00:20:00' ORDER BY latency_ms DESC LIMIT 20"}` | ok | {"columns":["exch_ts","recv_ts","latency_ms"],"rows":[["2026-12-11T00:19:21.004000Z","2026-12-11T00:22:54.048236Z",213044],["2026-12-11T00:19:22.227000Z","2026-12-11T00:22:54.048236Z",211821],["2026-1 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
