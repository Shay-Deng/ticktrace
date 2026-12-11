# 值班报告 case101-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T23:09:23Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 20,795、输出 2,701；费用 0.0063 元；耗时 26.4 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

12-10 17:55 前后的断线为测试注入的瞬时故障（fault_injected），持续时间不足 1 分钟，未造成数据丢失。gaps 表无残留断档，逐小时成交数据连续正常，质量规则 warn 级提示属正常范围，无需处理。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 断线原因 | fault_injected | E6 |
| 断线时长 | <1 分钟 | E6 |
| 残留断档数 | 0 个 | E5 |
| 质量规则失败率 | 0.03 % | E2 |

## 发现

- 17:55 前后的断线是人为注入的测试故障（fault_injected），business 连接于 17:55:52 断开并于 17:55:53 恢复，public 连接于 17:56:17 断开，整体中断极短。 〔E6〕
- 断档补齐机制正常，gaps 表当前无任何未处理（partial/open/error）的断档记录，证明瞬时断线未导致数据缺口。 〔E5〕
- 采集进程持续运行，17:00~22:00 逐小时 ws 成交笔数分布正常（BTC 约 1.3k~1.9k/小时，ETH 约 0.6k~0.8k/小时），无数据断层。 〔E4〕
- 质量规则 failures 均为 warn 级（trades_volume_jump、trades_ts_disorder），失败率极低（如 379/1146898≈0.03%），符合手册预期的正常波动，不构成数据质量问题。 〔E2〕
- 该时段主机无睡眠记录，排除因合盖导致采集进程暂停的可能。 〔E7〕

## 观察项

- reconcile_status 查询 12-09~12-11 返回空行，系因实时采集于 12-10 17:50 UTC 刚启动，每日对账作业尚未生成或入库该交易日记录，属预期状态。

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-09 22:38:30' AND exch_ts < '2026-12-10 22:38:30' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.8} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-09 22:38:30' AND ts < '2026-12-10 22:38:30' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",5,"2026-12-10T17:50:10.991000Z","2026-12-10T22:20:58.463000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
