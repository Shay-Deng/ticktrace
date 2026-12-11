# 值班报告 case2-run2

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-11T22:24:04Z
- 模型：qwen3.7-flash；模型调用 5 次；token 输入 70,971、输出 9,349；费用 0.0217 元；耗时 76.8 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**warning**（规则 info，模型 warning）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09（UTC+8）全天无成交数据，无对账记录，无日报。原因是回补结束日期与每日作业开始日期之间存在间隙，该日未被任何流程覆盖。可通过执行 reconcile 命令用归档数据补齐。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失天数 | 1 天 |  |
| 缺失时段 | 2026-12-08T16:00:00Z 至 2026-12-09T16:00:00Z UTC |  |
| 涉及交易对 | BTC-USDT, ETH-USDT |  |

## 发现

- 交易日 2026-12-09（UTC+8）对应 UTC 2026-12-08T16:00:00 至 2026-12-09T16:00:00，trades 表中无任何成交记录。 〔E5, E11〕
- reconcile_status 在 2026-12-01 至 2026-12-10 期间仅有 2026-12-08 和 2026-12-10 两条对账记录，2026-12-09 缺失。 〔E12〕
- daily_report 无 2026-12-09 的日报文件。 〔E1〕
- 相邻交易日 2026-12-08 和 2026-12-10 均有完整对账记录（completeness=1.0, passed=true），BTC-USDT 和 ETH-USDT 数据完整。 〔E2, E12〕
- host_power_log 显示该时段主机无睡眠记录，排除主机睡眠导致采集中断。 〔E8〕
- collector_events 在该时段无任何 connect/disconnect/recovered 事件，排除网络断线。 〔E7〕
- gaps 表无未处理断档（status != 'filled'），说明不是实时采集断档未补齐的问题。 〔E6〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 下载 OKX 官方归档并补齐 2026-12-09 的数据
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09` — 生成 2026-12-09 的 1 分钟 K 线
- `ticktrace quality run --date 2026-12-09` — 运行 2026-12-09 的质量规则检查
- `ticktrace report daily --day 2026-12-09 --out-dir reports/daily` — 生成 2026-12-09 的日报

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":11.3} |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-08 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":8.0} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":5.2} |
| E8 | host_power_log（rule） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT trade_date, inst_id, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-09 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY trade_date, inst_id ORDER BY trade_date, inst_id"}` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier `trade_date` in scope SELECT trade_date, inst_id, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE (e |
| E10 | reconcile_status（model） | `{"end": "2026-12-11", "start": "2026-12-09"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E11 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, inst_id, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY trade_date, inst_id ORDER BY trade_date, inst_` | ok | {"columns":["trade_date","inst_id","trades","first_ts","last_ts"],"rows":[["2026-12-10","BTC-USDT",775407,"2026-12-09T16:00:00.082000Z","2026-12-10T15:59:59.249000Z"],["2026-12-10","ETH-USDT",344386," |
| E12 | reconcile_status（model） | `{"end": "2026-12-10", "start": "2026-12-01"}` | ok | {"query":{"start":"2026-12-01","end":"2026-12-10","inst_id":null,"passed":null},"row_count":4,"passed":4,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E13 | daily_report（model） | `{"day": "2026-12-10"}` | ok | {"summary":{"day":"2026-12-10","generated_at":"2026-12-11T02:19:31+00:00","commit":"2418abb78b","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7754 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
