# 值班报告 case2-run3

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-11T19:09:00Z
- 模型：qwen3.7-flash；模型调用 8 次；token 输入 96,419、输出 3,763；费用 0.0223 元；耗时 41.3 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09 (UTC+8) 完全缺失数据。trades 表中该交易日（UTC 2026-12-08T16:00Z 至 2026-12-09T16:00Z）没有任何成交记录，对账记录和日报均不存在。archive 回补数据从 2026-12-07T16:00Z 开始，但回补过程中漏掉了 2026-12-08T16:00Z ~ 2026-12-09T16:00Z 这个完整时间段。ws 实时采集从 2026-12-10T17:50Z 才开始，无法兜底。主机无睡眠记录，排除采集进程暂停原因。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 2026-12-09 UTC+8 |  |
| 缺失 UTC 窗口 | 2026-12-08T16:00:00Z 至 2026-12-09T16:00:00Z UTC |  |
| 缺失交易对 | BTC-USDT, ETH-USDT 个 |  |
| 预计缺失笔数 | 约 1,120,000+ 笔 | E9, E10 |

## 发现

- 交易日 2026-12-09 (UTC+8) 在 trades 表中没有任何成交数据 〔E5〕
- reconcile_status 没有 2026-12-09 交易日的对账记录 〔E2〕
- 没有 2026-12-09 的日报文件 〔E1〕
- archive 数据 exch_ts 范围为 2026-12-07T16:00Z 至 2026-12-10T15:59:59Z，中间跳过了 2026-12-08T16:00Z ~ 2026-12-09T16:00Z 整个时间段 〔E12〕
- ws 实时采集从 2026-12-10T17:50Z 才开始，此前无实时数据可补充 〔E11〕
- host_power_log 显示缺失时段主机无睡眠记录，排除采集进程暂停 〔E8〕
- collector_events 在缺失时段无任何事件，进一步确认采集未运行或无数据 〔E7〕
- gaps 表在缺失时段无未处理断档，说明不是断档未补齐问题，而是整段数据从未导入 〔E6〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 下载 OKX 官方归档并补齐交易日 2026-12-09 的数据
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09` — 重新生成该交易日的 1 分钟 K 线
- `ticktrace quality run --date 2026-12-09` — 运行质量规则检查补齐后的数据
- `ticktrace report daily --day 2026-12-09 --out-dir reports/daily` — 生成该交易日的日报

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":14.0} |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-08 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":4.6} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":4.2} |
| E8 | host_power_log（rule） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS trades, min(ingested_at) AS first_ingested, max(ingested_at) AS last_ingested FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","trades","first_ingested","last_ingested"],"rows":[["BTC-USDT","archive",1575394,"2026-12-10T17:43:01.022000Z","2026-12-11T02:19:13.462000Z"],["ETH-USDT","archive",69129 |
| E10 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS trades FROM trades WHERE exch_ts >= '2026-12-09 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","trades"],"rows":[["BTC-USDT","archive",775407],["ETH-USDT","archive",344386]],"row_count":2,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":28.7} |
| E11 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades WHERE source = 'ws' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","trades","first_exch","last_exch"],"rows":[["BTC-USDT","ws",114475,"2026-12-10T17:50:10.985000Z","2026-12-11T02:20:24.598000Z"],["ETH-USDT","ws",53916,"2026-12-10T17:50: |
| E12 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades WHERE source = 'archive' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","trades","first_exch","last_exch"],"rows":[["BTC-USDT","archive",1575394,"2026-12-07T16:00:00.113000Z","2026-12-10T15:59:59.249000Z"],["ETH-USDT","archive",691297,"2026- |
| E13 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT DISTINCT source FROM trades ORDER BY source"}` | ok | {"columns":["source"],"rows":[["ws"],["rest"],["archive"]],"row_count":3,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":9.2} |
| E14 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades WHERE source = 'rest' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","trades","first_exch","last_exch"],"rows":[["BTC-USDT","rest",6066,"2026-12-10T17:52:10.627000Z","2026-12-11T00:22:43.998000Z"],["ETH-USDT","rest",2776,"2026-12-10T17:52 |
| E15 | quality_results（model） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 50}` | ok | {"query":{"target":null,"rule":null,"passed":null,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":50,"failed_rows":2,"failed_rules":["trades.trades_ts_disorder","trades.trades |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
