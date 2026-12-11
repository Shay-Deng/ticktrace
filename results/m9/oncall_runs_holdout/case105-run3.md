# 值班报告 case105-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-11T22:59:10Z
- 模型：qwen3.7-flash；模型调用 4 次；token 输入 50,339、输出 7,703；费用 0.0162 元；耗时 78.1 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09（UTC+8）全天无任何成交数据，导致 1 分钟 K 线为空。该日处于历史回补结束与每日作业开始之间的空白期，未被任何方式覆盖。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 2026-12-09 UTC+8 自然日 |  |
| 缺失笔数 | 0 笔 | E8 |
| K 线根数 | 0 根 | E9 |
| archive 最早导入时间 | 2026-12-10T17:43:01Z UTC | E10 |

## 发现

- 交易日 2026-12-09（UTC 2026-12-08 16:00 ~ 2026-12-09 16:00）的 trades 表查询结果为空，无任何成交记录。 〔E8〕
- 同一时段的 candles_1m 表查询结果也为空，确认 1 分钟 K 线一根都没有。 〔E9〕
- reconcile_status 仅返回 2026-12-10 的对账记录，无 2026-12-09 的记录，说明该日既无实时采集也无归档补齐。 〔E1〕
- ingest_batches 中 archive 来源的最早 committed_at 为 2026-12-10T17:43:01Z，每日作业从 2026-12-10 才开始处理数据，2026-12-09 处于回补结束与每日作业开始之间的空白期。 〔E10〕

## 观察项

- 质量规则 trades_volume_jump 和 trades_ts_disorder 在 2026-12-10 运行时各有少量失败（319/1119793 ≈ 0.028% 和 1/1119793 ≈ 0.00009%），均为 warn 级提示规则，属于预期之内的轻微失败，不构成事故 [E2]。
- 当前 BTC-USDT 和 ETH-USDT 各有一个 status=open 的未补齐断档（分别缺 35665 和 17975 个编号，已补 0 笔），需等次日对账用归档兜底 [E5]。
- 主机于 2026-12-11T00:38:04Z 进入 Clamshell Sleep，截至窗口结束仍在睡眠，期间采集进程暂停 [E7]。
- BTC-USDT 和 ETH-USDT 在 2026-12-11T01:00:00Z ~ 02:00:00Z 无实时成交，与主机睡眠时段吻合 [E4]。
- 当前 Prometheus 无活跃告警 [E3]。

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 下载 OKX 官方归档并补齐 2026-12-09 交易日数据
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09` — 生成该日 1 分钟 K 线

未采纳的建议：
- `ticktrace quality run --date 2026-12-09 && ticktrace report daily --day 2026-12-09 --out-dir reports/daily`：含写入、删除或 shell 拼接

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
| E8 | run_sql（model） | `{"sql": "SELECT inst_id, count() FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id ORDER BY inst_id", "max_rows": 10}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":8.5} |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, count() FROM candles_1m WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY inst_id ORDER BY inst_id", "max_rows": 10}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["candles_1m"],"elapsed_ms":14.4} |
| E10 | run_sql（model） | `{"sql": "SELECT source, min(committed_at) AS earliest, max(committed_at) AS latest, count() AS batches FROM ingest_batches GROUP BY source ORDER BY source", "max_rows": 20}` | ok | {"columns":["source","earliest","latest","batches"],"rows":[["archive","2026-12-10T17:43:01.146000Z","2026-12-11T02:19:17.740000Z",163],["baostock","2026-12-10T22:37:53.088000Z","2026-12-11T02:19:24.2 |
| E11 | run_sql（model） | `{"sql": "SELECT source, count() AS cnt FROM ingest_batches GROUP BY source ORDER BY cnt DESC", "max_rows": 20}` | ok | {"columns":["source","cnt"],"rows":[["archive",163],["baostock",30]],"row_count":2,"truncated":false,"max_rows":20,"tables":["ingest_batches"],"elapsed_ms":8.8} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
