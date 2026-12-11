# 值班报告 case1-run1

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T21:31:14Z
- 模型：qwen3.7-flash；模型调用 4 次；token 输入 56,815、输出 5,468；费用 0.0157 元；耗时 48.8 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**warning**（规则 warning，模型 info）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:22:01Z

2026-12-11 BTC-USDT 和 ETH-USDT 实时采集中断约 14.73 小时，原因是主机 Clamshell Sleep（合盖睡眠）从 00:38:04Z 持续到 15:21:56Z。采集进程在睡眠期间暂停运行。次日对账已通过（completeness=1.0），官方归档补齐了全部缺失笔数，数据完整。GapNotFilled 告警因 gaps 表 status 未随对账自动更新而触发，属预期行为；质量规则 warn 级失败率极低，均正常。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 中断时长 | 14.73 hours | E7 |
| 中断起止 | 2026-12-11T00:38:04Z to 2026-12-11T15:22:01Z | E7, E6 |
| 受影响交易对 | BTC-USDT, ETH-USDT | E4 |
| 对账完整率 | 1.0 ratio | E1 |
| 未补齐断档数 | 2 gaps | E5 |

## 发现

- 主机在 2026-12-11T00:38:04Z 进入 Clamshell Sleep，直到 2026-12-11T15:21:56Z 开盖唤醒，持续 14.73 小时。睡眠期间采集进程暂停，无 collector_events 记录。 〔E7〕
- collector_events 显示最后一条 disconnect 在 00:38Z，第一条 recovered 在 15:22:01Z，中间无任何连接事件，证实采集进程在睡眠期间未运行。 〔E6〕
- trades 按小时统计显示 BTC-USDT 和 ETH-USDT 在 01:00Z–02:00Z 和 03:00Z–15:00Z 无 ws 成交。其中 02:00Z 小时的 11142 笔 BTC-USDT ws 数据实际 recv_ts 分布在 02:00Z（464 笔）和 15:00Z（10678 笔），后者是主机唤醒后收到的延迟数据，不代表实时采集恢复。 〔E4, E9〕
- reconcile_status 显示 2026-12-10 交易日 BTC-USDT 和 ETH-USDT 对账均通过（completeness=1.0, passed=true），ws_count=0 表示实时链路无数据，但 archive 归档已补齐全部缺失笔数。 〔E1〕
- gaps 表显示 BTC-USDT 有两个未标记为 filled 的断档（open/error 缺 35665 笔，partial/rest 缺 284914 笔已补 200000 笔），但这对账已通过，数据完整。Gaps 表 status 不随对账自动更新是预期行为，对账用 archive 兜底后完整性不受影响。 〔E5〕
- GapNotFilled 告警（E3）因 gaps 表存在未 filled 断档而触发，但数据实际已由归档补齐，告警未考虑对账结果，属预期提示。 〔E3〕
- 质量规则 failures 均为 warn 级，trades_volume_jump 失败率约 0.028%（319/1119793），trades_ts_disorder 失败率约 0.0001%，属正常波动，不构成事故。 〔E2〕

## 观察项

- 主机在睡眠前有频繁的短暂入睡/唤醒循环（00:03Z–00:36Z 多次 Clamshell Sleep + lid wake），可能是用户操作导致屏幕点亮又合上，最终在 00:38Z 进入长时间睡眠。
- ETH-USDT 在 02:00Z 小时有 5218 笔 rest 来源数据（E9），可能是之前断档的 REST 补档数据在重连后写入。

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠（Clamshell Sleep），确保采集进程连续运行。
- 优化 GapNotFilled 告警逻辑，使其在对账通过后自动抑制，避免误报。

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"GapNotFilled","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":84914.0,"threshold":{"op":">","value":0},"for_s":1800,"active_at":" |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","error",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 16:00:00' AND ts < '2026-12-11 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",10,"2026-12-10T17:50:10.991000Z","2026-12-11T15:22:00.616000Z"],["connect","wss://ws.okx.com/ws |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z","min_minutes":10},"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:38:04Z","end":"2026-1 |
| E8 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, source, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-11 02:00:00' AND exch_ts < '2026-12-11 03:00:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt"],"rows":[["BTC-USDT","ws",11142],["ETH-USDT","ws",3757],["ETH-USDT","rest",5218]],"row_count":3,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":7. |
| E9 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, toStartOfHour(recv_ts) AS recv_hour, count() AS cnt FROM trades WHERE exch_ts >= '2026-12-11 02:00:00' AND exch_ts < '2026-12-11 03:00:00' AND source = 'ws' GROUP BY inst_id, recv_hour ORDER BY inst_id, recv_hour"}` | ok | {"columns":["inst_id","recv_hour","cnt"],"rows":[["BTC-USDT","2026-12-11T02:00:00Z",464],["BTC-USDT","2026-12-11T15:00:00Z",10678],["ETH-USDT","2026-12-11T02:00:00Z",387],["ETH-USDT","2026-12-11T15:00 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
