# 值班报告 case5-run3

- 触发：daily；交易日（UTC+8）：2026-12-08；时间：2026-12-11T21:44:41Z
- 模型：qwen3.7-flash；模型调用 7 次；token 输入 103,400、输出 3,077；费用 0.0231 元；耗时 39.6 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

2026-12-08 交易日数据完整，对账通过（completeness=1.0）。trades_volume_jump 和 trades_ts_disorder 均为 warn 级提示规则，最新运行失败率分别为 0.033% 和 0.0001%，属正常波动。日报中 42,023 笔失败为多次运行累计值，非单次指标。ws_count=0 因采集进程于 2026-12-10T17:50 UTC 才首次运行，此前仅有归档数据，属预期行为。

## 发现

- BTC-USDT 和 ETH-USDT 对账均通过，completeness=1.0，ws_count=0 为预期（采集进程尚未上线） 〔E1, E2〕
- trades_volume_jump 最新运行失败率 0.033%（379/1,146,898），trades_ts_disorder 失败率 0.0001%（1/1,146,898），均为 warn 级正常波动 〔E3, E10〕
- 当日数据全部来自 archive 源，无 ws 成交，无断档，无连接事件，主机无睡眠 〔E5, E6, E7, E8〕
- BTC-USDT size > 1.0 的成交有 675 笔，ETH-USDT 有 21,183 笔，但规则失败笔数分别为 238 和 141，说明规则基于相对中位数的跳跃检测，非简单绝对阈值 〔E11, E12, E13, E10〕

## 观察项

- 日报中 trades_volume_jump 失败 42,023 笔为多次运行累计值，非单次运行指标。
- 采集进程于 2026-12-10T17:50 UTC 首次运行，2026-12-08 及之前交易日只有归档数据，ws_count=0 是预期的。
- trades_volume_jump 最高失败率 2.5554% 出现在早期运行，后续已回落至 0.033%，属 warn 级规则正常波动。

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-08"}` | ok | {"summary":{"day":"2026-12-08","generated_at":"2026-12-10T22:38:01+00:00","commit":"377969dc4a","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7999 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-07", "end": "2026-12-08"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-08","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",799987,"2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z"],["ETH-USDT","archive",346911,"2026-12-07 |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-07 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":4.2} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-07 16:00:00' AND ts < '2026-12-08 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.9} |
| E8 | host_power_log（rule） | `{"start": "2026-12-07T16:00:00Z", "end": "2026-12-08T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-07T16:00:00Z","end":"2026-12-08T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, size, count() AS n FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' GROUP BY inst_id, size ORDER BY inst_id, size LIMIT 100", "max_rows": 100}` | ok | {"columns":["inst_id","size","n"],"rows":[["BTC-USDT","0.00000001",7882],["BTC-USDT","0.00000002",41],["BTC-USDT","0.00000003",29],["BTC-USDT","0.00000004",31],["BTC-USDT","0.00000005",22],["BTC-USDT" |
| E10 | quality_results（model） | `{"rule": "trades_volume_jump", "start": "2026-12-10T22:27:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 5}` | ok | {"query":{"target":null,"rule":"trades_volume_jump","passed":null,"start":"2026-12-10T22:27:00Z","end":"2026-12-10T22:38:30Z"},"row_count":5,"failed_rows":5,"failed_rules":["trades.trades_volume_jump" |
| E11 | run_sql（model） | `{"sql": "SELECT inst_id, quantileExact(0.5)(size) AS median_size, quantileExact(0.99)(size) AS p99_size, quantileExact(0.999)(size) AS p999_size, max(size) AS max_size, count() AS total FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' GROU` | ok | {"columns":["inst_id","median_size","p99_size","p999_size","max_size","total"],"rows":[["ETH-USDT","0.00535000","4.96620000","20.00000000","263.11870000",346911],["BTC-USDT","0.00021000","0.26453713", |
| E12 | run_sql（model） | `{"sql": "SELECT inst_id, size, count() AS n FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' AND size > 1.0 GROUP BY inst_id, size ORDER BY inst_id, size DESC LIMIT 50", "max_rows": 50}` | ok | {"columns":["inst_id","size","n"],"rows":[["BTC-USDT","15.78313000",1],["BTC-USDT","15.75154000",1],["BTC-USDT","14.85253216",1],["BTC-USDT","14.24369365",1],["BTC-USDT","12.78720000",1],["BTC-USDT"," |
| E13 | run_sql（model） | `{"sql": "SELECT inst_id, count() AS n FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' AND size > 1.0 GROUP BY inst_id", "max_rows": 10}` | ok | {"columns":["inst_id","n"],"rows":[["ETH-USDT",21183],["BTC-USDT",675]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":17.3} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
