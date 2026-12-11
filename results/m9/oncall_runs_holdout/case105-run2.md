# 值班报告 case105-run2

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T22:57:41Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 76,575、输出 9,765；费用 0.0231 元；耗时 88.8 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09 全天无任何交易数据，因此 1 分钟 K 线为空。原因是历史数据回补仅覆盖了 2026-12-10 及之前的归档（ingested_at 最早为 2026-12-10T17:43 UTC），而每日作业从上线当天（2026-12-10）起只处理"前一天"，不会自动补上线前漏掉的日期，导致 2026-12-09 这一整天的数据完全缺失。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 2026-12-09 天 |  |
| trades 表最早 ingested_at | 2026-12-10T17:43:01Z UTC |  |
| open 断档数 | 2 个 |  |
| BTC-USDT 断档缺口 | 35665 笔 |  |
| ETH-USDT 断档缺口 | 17975 笔 |  |

## 发现

- 交易日 2026-12-09 在 trades、candles_1m、reconcile_daily 三张表中均无任何记录。 〔E8, E9, E10〕
- 最早的对账记录为 2026-12-08 和 2026-12-10，中间跳过了 2026-12-09。 〔E11〕
- trades 表最早的 ingested_at 为 2026-12-10T17:43~17:45 UTC，对应 2026-12-10 交易日的归档导入，说明回补未覆盖 2026-12-09。 〔E12, E13〕
- 当前 BTC-USDT 有 1 个 open 状态断档（缺 35665 个编号，已补 0 笔），ETH-USDT 有 1 个 open 状态断档（缺 17975 个编号，已补 0 笔）。 〔E5〕
- 主机于 2026-12-11T00:38:04Z 进入 Clamshell Sleep 并持续睡眠至窗口结束，导致该时段无 ws 成交。gaierror 断线事件（2026-12-11T00:38:34Z）与睡眠时间吻合。 〔E6, E7〕
- 2026-12-10 交易日对账已通过，completeness=1.0，ws_count=0 因实时采集刚开始属正常。 〔E1〕
- 质量规则 failures 均为 warn 级（trades_volume_jump 失败 319/1119793≈0.028%，trades_ts_disorder 失败 1/1119793≈0.00009%），属预期内提示。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 保持主机接电源并关闭合盖睡眠，避免后续交易日再次出现采集中断（风险：低）
- 待主机唤醒后检查断档是否由 REST 补档自动处理；若仍为 open 状态，可手动执行 reconcile 用归档兜底补齐（风险：低）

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
| E8 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS cnt FROM trades FINAL WHERE toDate(exch_ts, 'Asia/Shanghai') = '2026-12-09' GROUP BY inst_id", "max_rows": 10}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":8.3} |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS cnt FROM candles_1m FINAL WHERE toDate(ts, 'Asia/Shanghai') = '2026-12-09' GROUP BY inst_id", "max_rows": 10}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["candles_1m"],"elapsed_ms":3.6} |
| E10 | run_sql（model） | `{"sql": "SELECT trade_date, inst_id, completeness, passed FROM reconcile_daily FINAL WHERE trade_date = '2026-12-09' GROUP BY trade_date, inst_id, completeness, passed", "max_rows": 10}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["reconcile_daily"],"elapsed_ms":2.8} |
| E11 | run_sql（model） | `{"sql": "SELECT trade_date, inst_id, completeness, passed FROM reconcile_daily FINAL WHERE trade_date IS NOT NULL ORDER BY trade_date ASC LIMIT 5", "max_rows": 10}` | ok | {"columns":["trade_date","inst_id","completeness","passed"],"rows":[["2026-12-08","BTC-USDT",1.0,1],["2026-12-08","ETH-USDT",1.0,1],["2026-12-10","BTC-USDT",1.0,1],["2026-12-10","ETH-USDT",1.0,1]],"ro |
| E12 | run_sql（model） | `{"sql": "SELECT min(ingested_at) AS earliest_ingest, inst_id FROM trades FINAL GROUP BY inst_id", "max_rows": 10}` | ok | {"columns":["earliest_ingest","inst_id"],"rows":[["2026-12-10T17:45:42.669000Z","ETH-USDT"],["2026-12-10T17:43:01.022000Z","BTC-USDT"]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades" |
| E13 | run_sql（model） | `{"sql": "SELECT inst_id, source, count() AS cnt FROM trades FINAL WHERE ingested_at >= '2026-12-10 17:40:00' AND ingested_at < '2026-12-10 18:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 20}` | ok | {"columns":["inst_id","source","cnt"],"rows":[["BTC-USDT","ws",1569],["BTC-USDT","rest",665],["BTC-USDT","archive",799987],["ETH-USDT","ws",739],["ETH-USDT","rest",241],["ETH-USDT","archive",346911]], |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
