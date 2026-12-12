# 值班报告 case205-run2

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T03:01:07Z
- 模型：qwen3.7-flash；模型调用 8 次；token 输入 108,737、输出 14,126；费用 0.0330 元；耗时 143.9 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**warning**（规则 warning，模型 info）

从 2026-12-11T16:32 UTC 开始的采集至今（2026-12-12T00:30 UTC）约 8 小时，BTC-USDT 有 116,793 笔 ws 成交、ETH-USDT 有 52,901 笔 ws 成交，逐小时均有数据（E4），采集连续无中断、无丢数据。规则发现中列出的其他异常均发生在 16:32 之前或与本次采集周期无关。

## 发现

- 16:32 至 00:30 期间 BTC-USDT 和 ETH-USDT 的 ws 成交逐小时存在，采集连续 〔E4, E10, E11〕
- BTC-USDT 在 16:32~00:30 有 5 笔 rest 来源成交（补档产生），不影响 ws 采集连续性 〔E13〕
- 主机 12-11T00:38~15:21 Clamshell Sleep 导致此前采集中断，15:21 开盖后恢复，16:32 新采集周期正常 〔E7, E4〕
- BTC-USDT 有两个未完全补齐的断档（open/error 缺 35665 笔、partial/rest 缺 284914 笔已补 20 万笔），时间范围 07:07~15:22，在 16:32 之前，最终通过归档对账兜底 〔E5, E9〕
- index.snapshot_size 质量规则 error 级失败 2/843=0.2372%，涉及 zz500 成分股数量异常，与采集连续性无关 〔E2〕

## 观察项

- BTC-USDT 两个未补齐断档（E5）将在 12-11 交易日对账后用官方归档补齐，届时 completeness 应为 1.0
- index.snapshot_size error 级失败涉及 zz500 成分股数量为何为 499 而非 500，建议排查
- collector_events 中 02:19 darkwake 期间的 connect/recovered 是通知唤醒的短暂重连尝试，非真正恢复（E6）
- trades_volume_jump warn 级 319/1119793≈0.0285% 和 trades_ts_disorder warn 级 1/1119793≈0.00009% 属预期范围内

## 建议操作（只是建议，需人工确认后执行）

- 确认 12-11 交易日对账完成后 BTC-USDT 断档是否已归档补齐（风险：低）
- 排查 index.snapshot_size 质量规则 error 级失败原因，检查 zz500 成分股数量为何为 499 而非 500（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-11T00:30:00Z", "end": "2026-12-12T00:30:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-11T00:30:00Z","end":"2026-12-12T00:30:00Z"},"row_count":3,"failed_rows":3,"failed_rules":["index_members.index.snapshot_size","trade |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 00:30:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-11T00:00:00Z",3427],["BTC-USDT","2026-12-11T02:00:00Z",11142],["BTC-USDT","2026-12-11T15:00:00Z",42842],["BTC-USDT","2026-12-11T1 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","error",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-11 00:30:00' AND ts < '2026-12-12 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["disconnect","ConnectionClosedError",5,"2026-12-11T00:38:33.494000Z","2026-12-11T22:52:39.409000Z"],["disconnect","gaierror",10,"2026-12- |
| E7 | host_power_log（rule） | `{"start": "2026-12-11T00:30:00Z", "end": "2026-12-12T00:30:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-11T00:30:00Z","end":"2026-12-12T00:30:00Z","min_minutes":10},"counts":{"sleep":2381,"wake":3,"darkwake":2378},"asleep_periods":[{"start":"2026-12-11T00:38:04Z","end":"2026-1 |
| E8 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT from_id, to_id, detected_at, status, fill_method, filled_rows FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY detected_at"}` | ok | {"columns":["from_id","to_id","detected_at","status","fill_method","filled_rows"],"rows":[[1105246138,1105281802,"2026-12-11T02:19:03.404000Z","open","error",0],[1105292945,1105577858,"2026-12-11T15:2 |
| E9 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT min(exch_ts) as first_ts, max(exch_ts) as last_ts FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND (trade_id BETWEEN 1105246138 AND 1105281802 OR trade_id BETWEEN 1105292945 AND 1105577858)"}` | ok | {"columns":["first_ts","last_ts"],"rows":[["2026-12-11T07:07:26.358000Z","2026-12-11T15:22:00.664000Z"]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":26.7} |
| E10 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT count() FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND source = 'ws' AND exch_ts >= '2026-12-11 16:32:00' AND exch_ts < '2026-12-12 00:30:00'"}` | ok | {"columns":["count()"],"rows":[[116793]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":12.6} |
| E11 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT count() FROM trades FINAL WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND exch_ts >= '2026-12-11 16:32:00' AND exch_ts < '2026-12-12 00:30:00'"}` | ok | {"columns":["count()"],"rows":[[52901]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":5.0} |
| E12 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT count() FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND source = 'ws' AND exch_ts >= '2026-12-11 15:22:00' AND exch_ts < '2026-12-11 16:32:00'"}` | ok | {"columns":["count()"],"rows":[[58890]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":21.3} |
| E13 | run_sql（model） | `{"max_rows": 5, "sql": "SELECT inst_id, source, count() FROM trades FINAL WHERE exch_ts >= '2026-12-11 16:32:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","count()"],"rows":[["BTC-USDT","ws",116793],["BTC-USDT","rest",5],["ETH-USDT","ws",52901]],"row_count":3,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms": |
| E14 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, source, count() FROM trades FINAL WHERE exch_ts >= '2026-12-11 15:22:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id, source ORDER BY inst_id, source"}` | ok | {"columns":["inst_id","source","count()"],"rows":[["BTC-USDT","ws",175683],["BTC-USDT","rest",13],["ETH-USDT","ws",75422],["ETH-USDT","rest",3]],"row_count":4,"truncated":false,"max_rows":10,"tables": |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
