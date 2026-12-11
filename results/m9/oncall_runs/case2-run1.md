# 值班报告 case2-run1

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-11T19:07:53Z
- 模型：qwen3.7-flash；模型调用 5 次；token 输入 61,280、输出 5,122；费用 0.0164 元；耗时 48.7 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09（UTC+8）整日缺失成交数据。历史归档回补（source=archive）虽覆盖 2026-12-07T16:00Z ~ 2026-12-10T15:59:59Z 的时间范围，但实际 trades 表中 2026-12-08T16:00Z ~ 2026-12-09T16:00Z 区间无任何记录；实时采集（ws/rest）从 2026-12-10T17:50Z 才开始，也未覆盖该日。对账、日报均缺失。主机未睡眠，无断线事件。属于回补遗漏导致的 missing_day 事故。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 2026-12-09 UTC+8 |  |
| 缺失 UTC 区间 | 2026-12-08T16:00:00Z ~ 2026-12-09T16:00:00Z |  |
| BTC-USDT 缺失笔数 | 0 笔 |  |
| ETH-USDT 缺失笔数 | 0 笔 |  |

## 发现

- trades 表在 2026-12-08T16:00Z ~ 2026-12-09T16:00Z 区间返回 0 行，两个交易对均无成交数据。 〔E5〕
- reconcile_status 在 2026-12-08 ~ 2026-12-09 只返回 2026-12-08 的对账记录，没有 2026-12-09 的记录。 〔E2〕
- daily_report 查询 2026-12-09 返回 not_found，已有日报最近为 2026-12-08 和 2026-12-10。 〔E1〕
- archive 来源的 first_ts 为 2026-12-07T16:00:00Z（交易日 2026-12-08 开始），last_ts 为 2026-12-10T15:59:59Z（交易日 2026-12-10 结束），但中间 2026-12-08T16:00Z ~ 2026-12-09T16:00Z 区间实际无数据，说明回补时跳过了这一天。 〔E11〕
- host_power_log 显示 2026-12-08T16:00Z ~ 2026-12-09T16:00Z 窗口内没有任何睡眠或唤醒记录，排除主机睡眠原因。 〔E8〕
- collector_events 在同一时间区间返回 0 行，无断线事件被记录。 〔E7〕
- trades_volume_jump 和 trades_ts_disorder 为 warn 级规则，失败率约万分之几，属预期内的轻微提示，不构成事故。 〔E3〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 下载 OKX 官方归档并补齐 2026-12-09 交易日的缺失数据
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09` — 生成 2026-12-09 的 1 分钟 K 线
- `ticktrace quality run --date 2026-12-09` — 运行质量规则检查 2026-12-09 的数据质量
- `ticktrace report daily --day 2026-12-09 --out-dir reports/daily` — 生成 2026-12-09 的日报

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":6.7} |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-08 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.1} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.1} |
| E8 | host_power_log（rule） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT source, min(committed_at) AS first_ingested, max(committed_at) AS last_ingested, count() AS batches FROM ingest_batches GROUP BY source ORDER BY source"}` | ok | {"columns":["source","first_ingested","last_ingested","batches"],"rows":[["archive","2026-12-10T17:43:01.146000Z","2026-12-11T02:19:17.740000Z",163],["baostock","2026-12-10T22:37:53.088000Z","2026-12- |
| E10 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT trade_date, inst_id, completeness, passed, checked_at FROM reconcile_daily FINAL WHERE trade_date >= '2026-12-01' AND trade_date <= '2026-12-11' ORDER BY trade_date, inst_id"}` | ok | {"columns":["trade_date","inst_id","completeness","passed","checked_at"],"rows":[["2026-12-08","BTC-USDT",1.0,1,"2026-12-10T22:34:02.877000Z"],["2026-12-08","ETH-USDT",1.0,1,"2026-12-10T22:34:04.87800 |
| E11 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","ws",114475,"2026-12-10T17:50:10.985000Z","2026-12-11T02:20:24.598000Z"],["BTC-USDT","rest",6066,"2026-12-10T17:52:10. |
| E12 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, source, count() AS cnt, min(exch_ts) AS first, max(exch_ts) AS last FROM trades WHERE source = 'archive' AND exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, source ORDER BY inst_id"}` | ok | {"columns":["inst_id","source","cnt","first","last"],"rows":[["BTC-USDT","archive",1575394,"2026-12-07T16:00:00.113000Z","2026-12-10T15:59:59.249000Z"],["ETH-USDT","archive",691297,"2026-12-07T16:00:0 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
