# 值班报告 case105-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T04:21:40Z
- 模型：qwen3.7-flash；模型调用 5 次；token 输入 63,664、输出 6,711；费用 0.0181 元；耗时 59.6 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：missing_day（某天数据整体缺失（回补或调度没覆盖到））
- 严重度：**critical**（规则 info，模型 critical）
- 影响时段（UTC）：2026-12-08T16:00:00Z → 2026-12-09T16:00:00Z

交易日 2026-12-09（UTC 2026-12-08 16:00 ~ 2026-12-09 16:00）全天交易数据缺失，trades 表无记录、candles_1m 无 K 线、reconcile_daily 无对账记录。根因为历史回补结束日期与每日作业开始日期之间存在间隙：回补导入的数据截止到 2026-12-08，而每日作业从 2026-12-10 起只处理前一天，导致 2026-12-09 未被覆盖。需手动执行 reconcile 命令补数据。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 2026-12-09 天 |  |
| 缺失笔数 | 0 笔 | E8 |
| 相邻日期 2026-12-08 笔数 | 1146898 笔 | E13 |
| 相邻日期 2026-12-10 对账完整率 | 1.0 | E1 |

## 发现

- 交易日 2026-12-09 的 trades 表无任何成交记录，candles_1m 也无任何 K 线数据。 〔E8, E9〕
- reconcile_daily 表中不存在 2026-12-09 的对账记录，说明该日从未被每日作业处理过。 〔E11〕
- 相邻交易日 2026-12-08 有 1,146,898 笔成交，2026-12-10 对账完整率为 1.0 且通过，证明数据源本身正常，仅 2026-12-09 缺失。 〔E13, E1〕
- BTC-USDT 和 ETH-USDT 在 2026-12-11T01:00~02:00 UTC 无 ws 成交，系主机于 2026-12-11T00:38:04Z 进入 Clamshell Sleep 导致采集进程暂停。 〔E4, E7〕
- BTC-USDT 有 1 个 open 状态断档（缺 35,665 编号），ETH-USDT 有 1 个 open 状态断档（缺 17,975 编号），均为实时采集中断产生，待对账兜底。 〔E5〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 失败为 warn 级提示，属预期之内的轻微异常。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-09` — 补全 2026-12-09 交易日数据：下载 OKX 官方归档并补齐成交，生成 K 线和完成对账。
- `ticktrace report daily --day 2026-12-09 --out-dir reports/daily` — 生成日报确认数据质量。

未采纳的建议：
- `ticktrace derive candles --inst BTC-USDT ETH-USDT --start 2026-12-09 && ticktrace quality run --date 2026-12-09`：含写入、删除或 shell 拼接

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
| E8 | run_sql（model） | `{"sql": "SELECT count() FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00'", "max_rows": 10}` | ok | {"columns":["count()"],"rows":[[0]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":4.7} |
| E9 | run_sql（model） | `{"sql": "SELECT exchange, inst_id, count() FROM candles_1m WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY exchange, inst_id", "max_rows": 10}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["candles_1m"],"elapsed_ms":5.2} |
| E10 | run_sql（model） | `{"sql": "SELECT batch_id, source, target, status, committed_at FROM ingest_batches ORDER BY committed_at DESC LIMIT 5", "max_rows": 10}` | ok | {"columns":["batch_id","source","target","status","committed_at"],"rows":[["fdce7b6a4cccab90","baostock","ashare_adj_factor","committed","2026-12-11T02:19:24.295000Z"],["3e386c97e0994eec","baostock"," |
| E11 | run_sql（model） | `{"sql": "SELECT trade_date, inst_id, completeness, passed FROM reconcile_daily WHERE trade_date = '2026-12-09' ORDER BY inst_id", "max_rows": 10}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["reconcile_daily"],"elapsed_ms":7.4} |
| E12 | run_sql（model） | `{"sql": "SELECT trade_date, inst_id, completeness, passed FROM reconcile_daily ORDER BY trade_date DESC LIMIT 10", "max_rows": 10}` | ok | {"columns":["trade_date","inst_id","completeness","passed"],"rows":[["2026-12-10","BTC-USDT",1.0,1],["2026-12-10","ETH-USDT",1.0,1],["2026-12-08","BTC-USDT",1.0,1],["2026-12-08","ETH-USDT",1.0,1]],"ro |
| E13 | run_sql（model） | `{"sql": "SELECT count() FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00'", "max_rows": 10}` | ok | {"columns":["count()"],"rows":[[1146898]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":13.6} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
