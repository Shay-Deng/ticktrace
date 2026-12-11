# 值班报告 case2-run3

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-11T18:46:25Z
- 模型：qwen3.7-flash；模型调用 7 次；token 输入 97,413、输出 3,593；费用 0.0224 元；耗时 42.6 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09（UTC+8，对应 UTC 2026-12-08T16:00 至 2026-12-09T16:00）整天的 BTC-USDT 和 ETH-USDT 成交数据完全缺失。trades 表无记录，reconcile_daily 无对账记录，日报也未生成。采集端无断线事件（collector_events 为空），主机无睡眠（host_power_log 无记录），表明这不是采集中断或主机睡眠导致的，而是该交易日数据未被任何方式（ws/archive/rest）导入。推测为回补结束与每日作业开始之间的空窗期漏掉了该日，需手动执行 reconcile 命令补齐。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 2026-12-09 UTC+8 |  |
| 缺失 UTC 时段 | 2026-12-08T16:00:00Z 至 2026-12-09T16:00:00Z UTC |  |
| 缺失交易对 | BTC-USDT, ETH-USDT |  |
| trades 笔数 | 0 笔 |  |
| reconcile_daily 记录 | 0 条 |  |
| collector_events 事件 | 0 个 |  |
| 主机睡眠 | 0 段 |  |

## 发现

- 交易日 2026-12-09（UTC+8）在 trades 表中没有任何成交记录 〔E5〕
- reconcile_daily 中没有 2026-12-09 交易日的对账记录 〔E2, E11〕
- daily_report 未找到 2026-12-09 的日报文件 〔E1〕
- collector_events 在该时段无任何连接事件，排除网络断线 〔E7〕
- host_power_log 显示主机在该时段无睡眠记录，排除主机睡眠 〔E8〕
- ingest_batches 中所有批次均为 archive 来源，最早 committed_at 为 2026-12-10T17:43:01Z，晚于缺失时段的结束时间 2026-12-09T16:00:00Z 〔E14〕
- 相邻交易日 2026-12-08 和 2026-12-10 对账均通过（completeness=1.0, passed=true） 〔E10, E15〕

## 观察项

- 质量规则 trades_volume_jump 和 trades_ts_disorder 有少量 warn 级失败（E3），失败率分别为 0.028% 和 0.0001%，属于预期之内的提示，非事故。
- ws_count 在所有交易日均为 0，live_completeness 也为 0，符合实时采集从 2026-12-10 17:50 UTC 开始的预期。
- 当前告警列表为空（E4），无正在触发的告警。

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 手动执行 reconcile 下载 2026-12-09 交易日的 OKX 官方归档并补齐数据
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09` — 补齐后运行 K 线衍生和质量规则
- `ticktrace report daily --day 2026-12-09 --out-dir reports/daily` — 生成日报以完成对账闭环

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":14.8} |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-08 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":6.4} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":6.3} |
| E8 | host_power_log（rule） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts, min(ingested_at) AS first_ingested, max(ingested_at) AS last_ingested FROM trades WHERE exch_ts >= '2026-12-09 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY inst_id, source` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts","first_ingested","last_ingested"],"rows":[["BTC-USDT","archive",775407,"2026-12-09T16:00:00.082000Z","2026-12-10T15:59:59.249000Z","2026-12 |
| E10 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT trade_date, inst_id, db_count, ws_count, completeness, passed FROM reconcile_daily FINAL WHERE trade_date IN ('2026-12-07', '2026-12-08', '2026-12-09', '2026-12-10') ORDER BY trade_date, inst_id"}` | ok | {"columns":["trade_date","inst_id","db_count","ws_count","completeness","passed"],"rows":[["2026-12-08","BTC-USDT",799987,0,1.0,1],["2026-12-08","ETH-USDT",346911,0,1.0,1],["2026-12-10","BTC-USDT",775 |
| E11 | reconcile_status（model） | `{"end": "2026-12-11", "max_rows": 20, "start": "2026-12-07"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-11","inst_id":null,"passed":null},"row_count":4,"passed":4,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E12 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches FINAL WHERE target = 'trades' AND committed_at >= '2026-12-08 16:00:00' AND committed_at < '2026-12-11 02:30:00' ORDER BY committed_at"}` | tool_error | [sql_error] ILLEGAL_FINAL：Storage MergeTree doesn't support FINAL. (ILLEGAL_FINAL))。改法：只有 sql_schema 里 final 为 true 的表（ReplacingMergeTree）能加 FINAL，这张表去掉 FINAL。 |
| E13 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT batch_id, source, target, status, committed_at, rows FROM ingest_batches WHERE target = 'trades' AND committed_at >= '2026-12-08 16:00:00' AND committed_at < '2026-12-11 02:30:00' ORDER BY committed_at"}` | ok | {"columns":["batch_id","source","target","status","committed_at","rows"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z",100000],["1098ed9cbf36f414","archive", |
| E14 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT source, count() AS batches, sum(rows) AS total_rows, min(committed_at) AS first, max(committed_at) AS last FROM ingest_batches WHERE target = 'trades' AND committed_at >= '2026-12-08 16:00:00' AND committed_at < '2026-12-11 02:30:00' GROUP BY source ORDER BY first"}` | ok | {"columns":["source","batches","total_rows","first","last"],"rows":[["archive",163,15588986,"2026-12-10T17:43:01.146000Z","2026-12-11T02:19:17.740000Z"]],"row_count":1,"truncated":false,"max_rows":5," |
| E15 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT trade_date, inst_id, db_count, ws_count, completeness, passed FROM reconcile_daily FINAL WHERE trade_date >= '2026-12-01' ORDER BY trade_date, inst_id"}` | ok | {"columns":["trade_date","inst_id","db_count","ws_count","completeness","passed"],"rows":[["2026-12-08","BTC-USDT",799987,0,1.0,1],["2026-12-08","ETH-USDT",346911,0,1.0,1],["2026-12-10","BTC-USDT",775 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
