# 值班报告 case2-run3

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-11T22:25:21Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 76,812、输出 12,010；费用 0.0250 元；耗时 99.6 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09（UTC+8，对应 UTC 2026-12-08T16:00:00Z 至 2026-12-09T16:00:00Z）全天无交易数据，对账未运行，日报缺失。主机未睡眠、采集器无事件，根因待查；需手动触发 reconcile 及后续流程补齐数据。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失天数 | 1 天 |  |
| 涉及交易对 | 2 个 | E5 |
| 对账记录 | 0 条 | E2, E12 |
| 日报 | 0 份 | E1 |

## 发现

- 交易日 2026-12-09 全天无成交数据：trades 表在 UTC 2026-12-08T16:00:00 至 2026-12-09T16:00:00 区间无任何行。 〔E5〕
- 对账记录缺失：reconcile_status 和 reconcile_daily 均无 2026-12-09 的记录，说明每日作业未对该日运行。 〔E2, E12〕
- 日报缺失：reports/daily/2026-12-09.json 不存在。 〔E1〕
- 主机未睡眠：host_power_log 在该窗口内无任何睡眠/唤醒记录。 〔E8〕
- 采集器无事件：collector_events 在该窗口内无任何 connect/disconnect/recovered 事件。 〔E7〕
- 断档记录为空：gaps 表在该窗口内无 partial/open/error 状态的断档记录。 〔E6, E11〕
- 相邻交易日 2026-12-10 数据已存在（archive 来源），说明数据采集在 2026-12-09 之后恢复。 〔E10〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 下载 OKX 官方归档并补齐 2026-12-09 的交易数据
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09` — 生成该日的 1 分钟 K 线
- `ticktrace quality run --date 2026-12-09` — 运行质量规则检查
- `ticktrace report daily --day 2026-12-09 --out-dir reports/daily` — 生成日报

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":16.3} |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-08 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":9.0} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":4.5} |
| E8 | host_power_log（rule） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | catalog（model） | `{}` | ok | {"crypto":[{"exchange":"okx","inst_id":"BTC-USDT","trades_first":"2026-12-07T16:00:00.113Z","trades_last":"2026-12-11T02:20:24.598Z","candles_first":"2026-12-07T16:00:00Z","candles_last":"2026-12-10T1 |
| E10 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-09 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",775407,"2026-12-09T16:00:00.082000Z","2026-12-10T15:59:59.249000Z"],["ETH-USDT","archive",344386,"2026-12-09 |
| E11 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows FROM gaps FINAL WHERE detected_at >= '2026-12-09 16:00:00' AND detected_at < '2026-12-10 16:00:00' GROUP BY inst_id, status, fill_method ORDER BY in` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["gaps"],"elapsed_ms":11.2} |
| E12 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT trade_date, inst_id, completeness, passed FROM reconcile_daily FINAL WHERE trade_date = '2026-12-09' ORDER BY inst_id"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["reconcile_daily"],"elapsed_ms":8.2} |
| E13 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows FROM gaps FINAL WHERE detected_at >= '2026-12-08 16:00:00' AND detected_at < '2026-12-10 16:00:00' GROUP BY inst_id, status, fill_method ORDER BY in` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["gaps"],"elapsed_ms":11.8} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
