# 值班报告 case2-run3

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-11T21:36:38Z
- 模型：qwen3.7-flash；模型调用 10 次；token 输入 131,441、输出 4,801；费用 0.0301 元；耗时 51.9 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09（UTC+8）BTC-USDT 和 ETH-USDT 两个交易对全天无成交数据。经排查，这是一次性回补导入数据时遗漏了该交易日：archive 数据覆盖了 UTC+8 的 2026-12-08 和 2026-12-10，但跳过了 2026-12-09。每日作业从上线起只处理"前一天"，不会自动补回补结束到每日作业开始之间漏掉的日期。主机未睡眠、无网络断线事件，排除其他原因。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 2026-12-09 UTC+8 |  |
| 缺失交易对 | BTC-USDT, ETH-USDT 个 |  |
| 缺失天数 | 1 天 |  |
| archive 覆盖范围 | 2026-12-07T16:00Z ~ 2026-12-10T15:59:59Z UTC |  |

## 发现

- 交易日 2026-12-09（UTC+8）在 trades 表中没有任何成交记录，BTC-USDT 和 ETH-USDT 均缺失。 〔E5, E11〕
- archive 来源的数据覆盖了 2026-12-08（BTC 799,987 笔、ETH 346,911 笔）和 2026-12-10（BTC 775,407 笔、ETH 344,386 笔），但 2026-12-09 完全缺失。 〔E14〕
- ingest_batches 在 2026-12-08T16:00 至 2026-12-10T16:00 期间无记录，说明数据是通过其他方式批量导入的。 〔E10〕
- collector_events 在 2026-12-08T16:00 至 2026-12-09T16:00 期间无任何事件，排除网络断线或连接异常。 〔E7〕
- host_power_log 显示该时段主机无睡眠/唤醒记录，排除主机睡眠导致采集进程暂停。 〔E8〕
- gaps 表中有 2 个 open 状态的断档（BTC-USDT 35,665 笔、ETH-USDT 17,975 笔），但检测时间为 2026-12-11T02:19，属于当前实时采集期间的断档，与 2026-12-09 缺失无关。 〔E16〕
- 质量规则 trades_volume_jump（warn 级）在 2026-12-10 有 319/1,119,793 失败（约 0.0285%），trades_ts_disorder（warn 级）有 1/1,119,793 失败，均为预期内的轻微提示，不构成事故。 〔E3, E17〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 下载 2026-12-09 的官方归档并补齐数据
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09` — 生成 K 线和运行质量规则
- `ticktrace report daily --day 2026-12-09 --out-dir reports/daily` — 生成日报

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":8.4} |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-08 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.7} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.2} |
| E8 | host_power_log（rule） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT trade_date, inst_id, count() AS cnt, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY trade_date, inst_id ORDER BY trade_date, inst_id"}` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier `trade_date` in scope SELECT trade_date, inst_id, count() AS cnt, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE (exch |
| E10 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT batch_id, source, target, rows, status, committed_at FROM ingest_batches WHERE committed_at >= '2026-12-08 16:00:00' AND committed_at < '2026-12-10 16:00:00' ORDER BY committed_at"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["ingest_batches"],"elapsed_ms":4.4} |
| E11 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, inst_id, count() AS cnt, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY trade_date, inst_id ORDER BY trade_date, inst_id"` | ok | {"columns":["trade_date","inst_id","cnt","first_ts","last_ts"],"rows":[["2026-12-08","BTC-USDT",799987,"2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z"],["2026-12-08","ETH-USDT",346911,"202 |
| E12 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS cnt, min(ingested_at) AS first_ingested, max(ingested_at) AS last_ingested FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-10 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt","first_ingested","last_ingested"],"rows":[["BTC-USDT","archive",1575394,"2026-12-10T17:43:01.022000Z","2026-12-11T02:19:13.462000Z"],["ETH-USDT","archive",691297," |
| E13 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() AS cnt, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch, min(ingested_at) AS first_ingested FROM trades GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt","first_exch","last_exch","first_ingested"],"rows":[["BTC-USDT","ws",114475,"2026-12-10T17:50:10.985000Z","2026-12-11T02:20:24.598000Z","2026-12-10T17:50:12.366000Z |
| E14 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT toDate(exch_ts, 'Asia/Shanghai') AS trade_date, inst_id, count() AS cnt FROM trades WHERE source = 'archive' GROUP BY trade_date, inst_id ORDER BY trade_date, inst_id"}` | ok | {"columns":["trade_date","inst_id","cnt"],"rows":[["2026-12-08","BTC-USDT",799987],["2026-12-08","ETH-USDT",346911],["2026-12-10","BTC-USDT",775407],["2026-12-10","ETH-USDT",344386]],"row_count":4,"tr |
| E15 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows FROM gaps FINAL WHERE detected_at >= '2026-12-07 16:00:00' AND detected_at < '2026-12-11 02:25:00' GROUP BY inst_id, status, fill_method ORDER BY in` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows"],"rows":[["BTC-USDT","open","",1,35665,0],["BTC-USDT","filled","rest",6,6066,6066],["ETH-USDT","open","",1,17975,0],["ET |
| E16 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, detected_at FROM gaps FINAL WHERE status = 'open' ORDER BY detected_at"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","detected_at"],"rows":[["BTC-USDT",1105246138,1105281802,"open","","2026-12-11T02:19:03.404000Z"],["ETH-USDT",905753744,905771718,"open", |
| E17 | quality_results（model） | `{"end": "2026-12-11T02:25:00Z", "max_rows": 20, "start": "2026-12-08T16:00:00Z"}` | ok | {"query":{"target":null,"rule":null,"passed":null,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":20,"failed_rows":1,"failed_rules":["trades.trades_volume_jump"],"rows":[{"sta |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
