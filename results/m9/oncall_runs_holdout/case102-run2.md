# 值班报告 case102-run2

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T23:10:37Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 23,445、输出 5,107；费用 0.0088 元；耗时 51.3 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

2026-12-10T22:20:57Z 发生一次 ConnectionClosedError 导致的短暂断线（约 1.7 秒），22:20:58.9Z 自动恢复。无断档残留（gaps 表无未 filled 记录），主机未睡眠，无告警触发。对账尚未运行（预期在 2026-12-11 02:00 UTC 运行），但现有证据无数据丢失迹象。

## 发现

- 22:20:57Z 发生 ConnectionClosedError 断线，持续约 1.7 秒后恢复 〔E6〕
- 无未补齐的断档（gaps 表为空） 〔E5〕
- 主机在窗口内无睡眠记录，进程持续运行 〔E7〕
- 无 Prometheus 告警触发 〔E3〕
- 对账尚未运行属预期行为（每日作业在 UTC+8 10:00 处理前一日） 〔E1〕

## 观察项

- trades_volume_jump 和 trades_ts_disorder 为 warn 级规则，失败属正常提示，与本次断线无关
- 对账完成后如 completeness=1 则最终确认数据完整

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-09 22:38:30' AND exch_ts < '2026-12-10 22:38:30' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":4.9} |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-09 22:38:30' AND ts < '2026-12-10 22:38:30' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",5,"2026-12-10T17:50:10.991000Z","2026-12-10T22:20:58.463000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-09T22:38:30Z", "end": "2026-12-10T22:38:30Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-09T22:38:30Z","end":"2026-12-10T22:38:30Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E8 | get_trades（model） | `{"inst_id": "BTC-USDT", "start": "2026-12-10T22:20:00Z", "end": "2026-12-10T22:30:00Z", "max_rows": 20}` | ok | {"query":{"inst_id":"BTC-USDT","exchange":"okx","start":"2026-12-10T22:20:00Z","end":"2026-12-10T22:30:00Z"},"rows":[{"trade_id":1105193392,"exch_ts":"2026-12-10T22:20:00.562Z","price":"47397.70000000 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
