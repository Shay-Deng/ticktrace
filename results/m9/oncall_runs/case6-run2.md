# 值班报告 case6-run2

- 触发：daily；交易日（UTC+8）：2026-12-10；时间：2026-12-11T17:44:39Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 20,654、输出 857；费用 0.0048 元；耗时 11.5 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

2026-12-10 交易日数据完整，BTC-USDT 和 ETH-USDT 对账均通过（completeness=1.0）。ws_count=0 因采集进程于 2026-12-10T17:50 UTC 才启动，当日数据全量来自归档，属预期行为。质量规则 trades_ts_disorder（1 行失败）和 trades_volume_jump（319 行失败）均为 warn 级，失败率在万分之几以内，符合手册描述的预期范围。无告警触发。

## 观察项

- trades_ts_disorder 和 trades_volume_jump 为 warn 级提示规则，每日有少量失败属正常现象，无需处理。

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-10"}` | ok | {"summary":{"day":"2026-12-10","generated_at":"2026-12-11T02:19:31+00:00","commit":"2418abb78b","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7754 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-10"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-10","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-09T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-09T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
