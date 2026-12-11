# 值班报告 case2-run2

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-11T21:20:22Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 97,513、输出 4,917；费用 0.0234 元；耗时 55.4 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09（UTC+8）整日缺失数据。历史回补只覆盖到 2026-12-08（UTC+8），实时采集从 2026-12-11（UTC+8）才开始，每日作业在 2026-12-10 首次运行且只处理前一天（2026-12-08），导致 2026-12-09 既无实时成交也无归档补齐，对账记录和质量规则均未运行。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 2026-12-09 UTC+8 |  |
| 缺失时段 | 2026-12-08T16:00:00Z 至 2026-12-09T16:00:00Z UTC |  |
| BTC-USDT 缺失笔数 | 0 笔（预期约 80 万+） |  |
| ETH-USDT 缺失笔数 | 0 笔（预期约 35 万+） |  |
| 对账记录 | 0 条（应有 2 条） |  |
| 日报 | 0 份（应有 1 份） |  |

## 发现

- 交易日 2026-12-09（UTC+8）在 trades 表中没有任何成交记录 〔E5〕
- reconcile_daily 中无 2026-12-09 的对账记录，仅有 2026-12-08 和 2026-12-10 〔E2, E14〕
- 无 2026-12-09 的日报 〔E1〕
- collector_events 在该时段无任何事件，主机未睡眠 〔E7, E8〕
- 历史回补只到 2026-12-07T16:00:00Z（UTC+8 2026-12-08），实时采集从 2026-12-10T17:50 UTC（UTC+8 2026-12-11）开始，中间存在空窗期 〔E9, E13〕
- 每日作业在 2026-12-10 首次运行，处理的是 2026-12-08；2026-12-11 运行时处理的是 2026-12-10，2026-12-09 始终未被处理 〔E2, E11, E14〕

## 观察项

- 质量规则 trades_ts_disorder 和 trades_volume_jump 为 warn 级，2026-12-08 失败率约 0.033%（379/1146898）、2026-12-10 约 0.028%（319/1119793），属正常范围，非事故。
- 当前无 Prometheus 告警触发 [E4]。
- gaps 表在该时段无未处理断档 [E6]。

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 对交易日 2026-12-09 执行 reconcile 下载 OKX 官方归档并补齐数据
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
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":11.1} |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-08 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":3.9} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":3.4} |
| E8 | host_power_log（rule） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | catalog（model） | `{}` | ok | {"crypto":[{"exchange":"okx","inst_id":"BTC-USDT","trades_first":"2026-12-07T16:00:00.113Z","trades_last":"2026-12-11T02:20:24.598Z","candles_first":"2026-12-07T16:00:00Z","candles_last":"2026-12-10T1 |
| E10 | daily_report（model） | `{"day": "2026-12-10"}` | ok | {"summary":{"day":"2026-12-10","generated_at":"2026-12-11T02:19:31+00:00","commit":"2418abb78b","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7754 |
| E11 | reconcile_status（model） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E12 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, rows, committed_at FROM ingest_batches WHERE target = 'trades' AND committed_at >= '2026-12-08 16:00:00' AND committed_at < '2026-12-11 02:30:00' ORDER BY committed_at", "max_rows": 50}` | ok | {"columns":["batch_id","source","target","status","rows","committed_at"],"rows":[["a675f4a88528648a","archive","trades","committed",100000,"2026-12-10T17:43:01.146000Z"],["1098ed9cbf36f414","archive", |
| E13 | run_sql（model） | `{"sql": "SELECT source, count() AS cnt, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades WHERE ingested_at >= '2026-12-10 17:40:00' AND ingested_at < '2026-12-10 18:00:00' GROUP BY source", "max_rows": 10}` | ok | {"columns":["source","cnt","first_exch","last_exch"],"rows":[["ws",2308,"2026-12-10T17:50:09.689000Z","2026-12-10T17:59:57.931000Z"],["rest",906,"2026-12-10T17:52:10.332000Z","2026-12-10T17:58:22.5100 |
| E14 | run_sql（model） | `{"sql": "SELECT trade_date, inst_id, completeness, passed FROM reconcile_daily FINAL WHERE trade_date >= '2026-12-07' AND trade_date <= '2026-12-11' ORDER BY trade_date, inst_id", "max_rows": 20}` | ok | {"columns":["trade_date","inst_id","completeness","passed"],"rows":[["2026-12-08","BTC-USDT",1.0,1],["2026-12-08","ETH-USDT",1.0,1],["2026-12-10","BTC-USDT",1.0,1],["2026-12-10","ETH-USDT",1.0,1]],"ro |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
