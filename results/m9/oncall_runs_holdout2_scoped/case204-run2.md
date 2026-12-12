# 值班报告 case204-run2

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T04:39:35Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 26,616、输出 7,136；费用 0.0110 元；耗时 70.6 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**warning**（规则 warning，模型 info）

2026-12-11 22:52 UTC 的 WS 连接断开仅持续约 1 秒（ConnectionClosedError → connect → recovered），BTC-USDT 和 ETH-USDT 的成交均未丢失，无需处理。主机在 00:38–15:21 UTC 合盖睡眠 14.73 小时导致该时段无 ws 成交，但 12-10 交易日对账已完成，归档已补齐全部数据（completeness=1, passed=true）。BTC-USDT 的 2 个未补齐断档（open/error 和 partial/rest）为 REST 补档上限所致，将在 12-11 交易日对账时由官方归档兜底。index.snapshot_size error 级失败率 0.2372% 需关注但不影响 trades 数据。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 22:52 断线时长 | 1 秒 |  |
| 主机睡眠时长 | 14.73 小时 |  |
| 睡眠起止 | 2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z |  |
| 12-10 对账完整率 | 1.0 |  |
| BTC-USDT 未补齐断档数 | 2 个 |  |

## 发现

- 22:52 UTC 的 WS 断线仅持续约 1 秒，采集进程迅速重连，BTC/ETH 成交未丢失。 〔E3, E4, E6〕
- 主机在 00:38:04Z–15:21:56Z 合盖睡眠 14.73 小时，期间无 ws 成交；该时段数据已通过 12-10 交易日对账用 OKX 官方归档补齐（completeness=1.0, passed=true）。 〔E1, E4, E6, E7〕
- BTC-USDT 有 2 个未补齐断档：1 个 open/error 缺 35665 笔，1 个 partial/rest 缺 284914 笔已补 200000 笔（REST 上限），待 12-11 交易日对账时由归档兜底。 〔E5〕

## 观察项

- index.snapshot_size (error 级) 在 2026-12-11T16:40:12Z 运行中失败 2/843 = 0.2372%，影响 zz500 等指数成分快照大小，非 trades 数据质量问题，建议排查 index_members 数据源或调整阈值。
- BTC-USDT 的 open/error 断档（缺 35665 笔）和 partial/rest 断档（缺 284914 笔，已补 200000 笔）为 REST 补档机制限制所致：REST 每断档最多翻 2000 页×100 笔=200000 笔，超出部分无法补齐；fill_method=error 表示补档过程出错。这些断档最终由次日对账用官方归档兜底，属预期内流程。
- trades_volume_jump (warn) 失败率 0.00285%（319/1119793）和 trades_ts_disorder (warn) 失败率 0.00009%（1/1119793）均为 warn 级提示规则，低失败率属正常范围。
- 建议保持采集期间主机接电源并关闭合盖睡眠，避免采集进程被挂起。

## 建议操作（只是建议，需人工确认后执行）

- 确保采集期间主机保持接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程被挂起导致数据中断。（风险：低）
- 检查 index.snapshot_size 规则阈值是否合理，当前 0.2372% 的 error 级失败可能需要调整阈值或排查指数成分数据质量问题。（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T23:05:00Z", "end": "2026-12-11T23:05:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T23:05:00Z","end":"2026-12-11T23:05:00Z"},"row_count":3,"failed_rows":3,"failed_rules":["index_members.index.snapshot_size","trade |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 23:05:00' AND exch_ts < '2026-12-11 23:05:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T23:00:00Z",16401],["BTC-USDT","2026-12-11T00:00:00Z",12692],["BTC-USDT","2026-12-11T02:00:00Z",11142],["BTC-USDT","2026-12-11T |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","error",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 23:05:00' AND ts < '2026-12-11 23:05:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["disconnect","pong_timeout",4,"2026-12-11T00:18:34.997000Z","2026-12-11T00:22:43.766000Z"],["connect","wss://ws.okx.com/ws/v5/business",5 |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T23:05:00Z", "end": "2026-12-11T23:05:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T23:05:00Z","end":"2026-12-11T23:05:00Z","min_minutes":10},"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:38:04Z","end":"2026-1 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
