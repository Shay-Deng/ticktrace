# 值班报告 case105-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T22:56:12Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 78,402、输出 9,150；费用 0.0230 元；耗时 88.8 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**warning**（规则 info，模型 warning）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09（UTC 2026-12-08 16:00 ~ 2026-12-09 16:00）BTC-USDT 和 ETH-USDT 两交易对的逐笔成交和 1 分钟 K 线全部缺失。reconcile_daily 中该交易日无任何记录，说明每日作业从未处理过这一天。原因是历史回补结束日期与每日作业开始日期之间存在 gap：实时采集从 2026-12-10 17:50 UTC 才开始，而每日作业首次运行时（约 2026-12-10 02:00 UTC）该交易日尚无数据可处理，后续每日作业只处理"前一天"，不会自动补上线前漏掉的日期。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 2026-12-09 天 |  |
| 缺失成交笔数 | 0 笔 | E8 |
| 缺失 K 线根数 | 0 根 | E9 |
| reconcile_daily 记录 | 0 条 | E10 |

## 发现

- 交易日 2026-12-09 的 trades 表成交笔数为 0，candles_1m 表 K 线根数也为 0。 〔E8, E9〕
- reconcile_daily 中 trade_date='2026-12-09' 无任何记录，说明每日作业未处理该日。相邻的 2026-12-08 和 2026-12-10 交易日均有完整对账记录（completeness=1, passed=true）。 〔E10, E11, E12〕
- ingest_batches 最早的 archive 批次 committed_at 为 2026-12-10T17:43:01Z，对应 2026-12-10 交易日的归档导入；2026-12-09 交易日从未被归档覆盖。 〔E14〕
- 主机于 2026-12-11T00:38:04Z 进入 Clamshell Sleep 至今仍在睡眠，导致最近一小时（2026-12-11T01:00~02:00 UTC）无 ws 成交（E4），并产生两个 open 状态断档（E5）。 〔E4, E5, E7〕
- 质量规则 failures 均为 warn 级（trades_volume_jump、trades_ts_disorder），失败率极低（万分之几），属正常提示，非事故。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 保持主机接电源并关闭合盖睡眠（Clamshell Sleep），避免采集进程暂停。

未采纳的建议：
- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09 && ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09 && ticktrace quality run --date 2026-12-09 && ticktrace report daily --day 2026-12-09 --out-dir reports/daily`：含写入、删除或 shell 拼接

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-09", "end": "2026-12-11"}` | ok | {"query":{"start":"2026-12-09","end":"2026-12-11","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T02:25:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T02:25:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 02:25:00' AND exch_ts < '2026-12-11 02:25:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T02:19 |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 02:25:00' AND ts < '2026-12-11 02:25:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",9,"2026-12-10T17:50:10.991000Z","2026-12-11T02:19:41.531000Z"],["connect","wss://ws.okx.com/ws/ |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T02:25:00Z", "end": "2026-12-11T02:25:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T02:25:00Z","end":"2026-12-11T02:25:00Z","min_minutes":10},"counts":{"sleep":37,"wake":6,"darkwake":31},"asleep_periods":[{"start":"2026-12-11T00:38:04Z","end":null,"hours |
| E8 | run_sql（model） | `{"sql": "SELECT count() AS trade_cnt FROM trades FINAL WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00'", "max_rows": 1}` | ok | {"columns":["trade_cnt"],"rows":[[0]],"row_count":1,"truncated":false,"max_rows":1,"tables":["trades"],"elapsed_ms":4.8} |
| E9 | run_sql（model） | `{"sql": "SELECT count() AS candle_cnt FROM candles_1m FINAL WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00'", "max_rows": 1}` | ok | {"columns":["candle_cnt"],"rows":[[0]],"row_count":1,"truncated":false,"max_rows":1,"tables":["candles_1m"],"elapsed_ms":6.0} |
| E10 | run_sql（model） | `{"sql": "SELECT trade_date, inst_id, db_count, completeness, passed FROM reconcile_daily FINAL WHERE trade_date = '2026-12-09' ORDER BY inst_id", "max_rows": 10}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["reconcile_daily"],"elapsed_ms":2.3} |
| E11 | run_sql（model） | `{"sql": "SELECT trade_date, inst_id, db_count, completeness, passed FROM reconcile_daily FINAL WHERE trade_date = '2026-12-10' ORDER BY inst_id", "max_rows": 10}` | ok | {"columns":["trade_date","inst_id","db_count","completeness","passed"],"rows":[["2026-12-10","BTC-USDT",775407,1.0,1],["2026-12-10","ETH-USDT",344386,1.0,1]],"row_count":2,"truncated":false,"max_rows" |
| E12 | run_sql（model） | `{"sql": "SELECT trade_date, inst_id, db_count, completeness, passed FROM reconcile_daily FINAL WHERE trade_date = '2026-12-08' ORDER BY inst_id", "max_rows": 10}` | ok | {"columns":["trade_date","inst_id","db_count","completeness","passed"],"rows":[["2026-12-08","BTC-USDT",799987,1.0,1],["2026-12-08","ETH-USDT",346911,1.0,1]],"row_count":2,"truncated":false,"max_rows" |
| E13 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, committed_at FROM ingest_batches FINAL WHERE target = 'trades' ORDER BY committed_at LIMIT 20", "max_rows": 20}` | tool_error | [sql_error] ILLEGAL_FINAL：Storage MergeTree doesn't support FINAL. (ILLEGAL_FINAL))。改法：只有 sql_schema 里 final 为 true 的表（ReplacingMergeTree）能加 FINAL，这张表去掉 FINAL。 |
| E14 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, committed_at FROM ingest_batches WHERE target = 'trades' ORDER BY committed_at LIMIT 20", "max_rows": 20}` | ok | {"columns":["batch_id","source","target","status","committed_at"],"rows":[["a675f4a88528648a","archive","trades","committed","2026-12-10T17:43:01.146000Z"],["1098ed9cbf36f414","archive","trades","comm |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
