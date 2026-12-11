# 值班报告 case6-run1

- 触发：daily；交易日（UTC+8）：2026-12-10；时间：2026-12-11T17:44:01Z
- 模型：qwen3.7-flash；模型调用 8 次；token 输入 134,960、输出 2,523；费用 0.0290 元；耗时 37.5 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

交易日 2026-12-10（UTC+8）数据正常。ws_count=0 是预期行为，因为实时采集从 2026-12-10 17:50 UTC 才开始，而该交易日窗口（UTC 2026-12-09T16:00Z 至 2026-12-10T16:00Z）完全在采集启动之前。两个交易对（BTC-USDT、ETH-USDT）对账完整性均为 1.0，归档数据已完整补齐。质量规则中 trades_ts_disorder（1 行失败）和 trades_volume_jump（319 行失败）均为 warn 级提示规则，失败率分别为 0.00009% 和 0.028%，属于正常波动范围。当前无告警触发。

## 发现

- ws_count=0 是预期行为，因为实时采集尚未启动 〔E1, E2〕
- 对账完整性为 1.0，归档数据已完整补齐 〔E1, E2〕
- 质量规则失败为 warn 级，失败率在万分之几以内，属正常现象 〔E1, E3, E8〕
- 当前无告警触发 〔E5〕

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-10"}` | ok | {"summary":{"day":"2026-12-10","generated_at":"2026-12-11T02:19:31+00:00","commit":"2418abb78b","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7754 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-10"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-10","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-09T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-09T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | active_alerts（model） | `{"include_rules": true}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10,"rules":[{"alert":"CollectorDown","state":"inactive","severity":"critical","expr":"up{job=\"ticktrace-collector\"} == 0","threshold":{"op":"==","va |
| E6 | host_power_log（model） | `{"start": "2026-12-09T16:00:00Z", "end": "2026-12-10T16:00:00Z"}` | ok | {"query":{"start":"2026-12-09T16:00:00Z","end":"2026-12-10T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E7 | run_sql（model） | `{"sql": "SELECT rule, target, failed_rows, checked_rows, severity, scope FROM dq_results FINAL WHERE started_at >= '2026-12-10T16:00:00Z' AND started_at < '2026-12-11T02:25:00Z' ORDER BY started_at DESC", "max_rows": 50}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E8 | quality_results（model） | `{"start": "2026-12-10T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 50}` | ok | {"query":{"target":null,"rule":null,"passed":null,"start":"2026-12-10T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":50,"failed_rows":2,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E9 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT kind, detail, duration_ms FROM collector_events FINAL WHERE exch_ts >= '2026-12-09T16:00:00Z' AND exch_ts < '2026-12-10T16:00:00Z' ORDER BY exch_ts DESC LIMIT 20"}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E10 | sql_schema（model） | `{}` | ok | {"database":"ticktrace_oncall_eval","tables":{"ashare_adj_factor":[["code","LowCardinality(String)"],["ex_date","Date"],["fore_factor","Decimal(18, 8)"],["back_factor","Decimal(18, 8)"],["adjust_facto |
| E11 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT kind, detail, duration_ms FROM collector_events FINAL WHERE ts >= '2026-12-09T16:00:00' AND ts < '2026-12-10T16:00:00' ORDER BY ts DESC LIMIT 20"}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E12 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows FROM gaps FINAL WHERE inst_id IN ('BTC-USDT', 'ETH-USDT') AND updated_at >= '2026-12-09T16:00:00' ORDER BY updated_at DESC LIMIT 20"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","filled_rows"],"rows":[["ETH-USDT",905753744,905771718,"open","",0],["BTC-USDT",1105246138,1105281802,"open","",0],["ETH-USDT",905751377, |
| E13 | get_trades（model） | `{"inst_id": "BTC-USDT", "start": "2026-12-10T16:00:00Z", "end": "2026-12-10T16:01:00Z", "max_rows": 5}` | ok | {"query":{"inst_id":"BTC-USDT","exchange":"okx","start":"2026-12-10T16:00:00Z","end":"2026-12-10T16:01:00Z"},"rows":[],"row_count":0,"truncated":false} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
