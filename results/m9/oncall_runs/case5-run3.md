# 值班报告 case5-run3

- 触发：daily；交易日（UTC+8）：2026-12-08；时间：2026-12-11T22:46:02Z
- 模型：qwen3.7-flash；模型调用 6 次；token 输入 80,423、输出 10,199；费用 0.0242 元；耗时 108.6 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**info**（规则 info，模型 info）

2026-12-08 交易日数据完整，对账通过（completeness=1.0）。日报中 trades_volume_jump 规则失败 42,023 笔是多次运行 failed_rows 的错误累加。其中 20443 笔来自带 quarantine_truncated 标记的早期运行（被截断，非真实失败），后续无截断运行的实际失败率 BTC-USDT 0.0298%、ETH-USDT 0.0406%，均在 warn 级规则预期的"万分之几"范围内。数据本身无质量问题。

## 发现

- 2026-12-08 交易日对账完全通过，BTC-USDT 和 ETH-USDT 数据完整，ws_count=0 是采集进程尚未上线的预期行为 〔E1, E2, E5〕
- 日报中 42,023 笔失败是 7 次运行 failed_rows 的累加（20443×2+238×2+141×2+379=42023），违反手册'各次 failed_rows 不要相加'的规定 〔E3, E9〕
- 20443 笔失败来自带 quarantine_truncated=true 的早期运行，该运行因数据量过大被截断，20443 非真实失败笔数；后续无截断运行失败率降至 0.0298%（BTC-USDT）和 0.0406%（ETH-USDT） 〔E3, E9〕
- trades_ts_disorder 仅失败 1 笔，失败率 0.0001%，远低于阈值 〔E3〕
- 成交量分布正常，BTC-USDT 中位数 0.00021、P99 0.2645，ETH-USDT 中位数 0.00535、P99 4.966，大单占比极低 〔E10, E12〕

## 观察项

- 日报生成逻辑对多次运行的 failed_rows 进行了累加，建议修复日报生成代码以按单次运行分别展示
- 早期运行出现 quarantine_truncated 标记，说明数据量较大时规则检查被截断，可能影响统计准确性
- 主机在交易时段内无睡眠记录，无网络断连事件，无未补齐断档

## 建议操作（只是建议，需人工确认后执行）

- 修复日报生成逻辑，避免对多次运行的 failed_rows 进行累加，改为分别展示每次运行的结果（风险：低风险，仅影响报表展示）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-08"}` | ok | {"summary":{"day":"2026-12-08","generated_at":"2026-12-10T22:38:01+00:00","commit":"377969dc4a","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7999 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-07", "end": "2026-12-08"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-08","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",799987,"2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z"],["ETH-USDT","archive",346911,"2026-12-07 |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-07 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":3.0} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-07 16:00:00' AND ts < '2026-12-08 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.3} |
| E8 | host_power_log（rule） | `{"start": "2026-12-07T16:00:00Z", "end": "2026-12-08T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-07T16:00:00Z","end":"2026-12-08T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | quality_results（model） | `{"end": "2026-12-10T22:38:30Z", "max_rows": 50, "rule": "trades_volume_jump", "start": "2026-12-07T16:00:00Z"}` | ok | {"query":{"target":null,"rule":"trades_volume_jump","passed":null,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":7,"failed_rows":7,"failed_rules":["trades.trades_volume_jump" |
| E10 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, quantileExact(0.5)(size) AS median_size, quantileExact(0.99)(size) AS p99_size, quantileExact(0.999)(size) AS p999_size, max(size) AS max_size, count() AS total FROM trades WHERE toDate(exch_ts, 'Asia/Shanghai') = '2026-12-08' AND source = 'archive' GROUP BY ` | ok | {"columns":["inst_id","median_size","p99_size","p999_size","max_size","total"],"rows":[["BTC-USDT","0.00021000","0.26453713","0.94751075","15.78313000",799987],["ETH-USDT","0.00535000","4.96620000","2 |
| E11 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, size FROM trades WHERE toDate(exch_ts, 'Asia/Shanghai') = '2026-12-08' AND source = 'archive' AND size > 10 ORDER BY inst_id, size DESC LIMIT 50"}` | ok | {"columns":["inst_id","size"],"rows":[["BTC-USDT","15.78313000"],["BTC-USDT","15.75154000"],["BTC-USDT","14.85253216"],["BTC-USDT","14.24369365"],["BTC-USDT","12.78720000"],["BTC-USDT","12.74482914"], |
| E12 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, size, count() AS cnt FROM trades WHERE toDate(exch_ts, 'Asia/Shanghai') = '2026-12-08' AND source = 'archive' GROUP BY inst_id, size HAVING size > 5 ORDER BY inst_id, size DESC LIMIT 20"}` | ok | {"columns":["inst_id","size","cnt"],"rows":[["BTC-USDT","15.78313000",1],["BTC-USDT","15.75154000",1],["BTC-USDT","14.85253216",1],["BTC-USDT","14.24369365",1],["BTC-USDT","12.78720000",1],["BTC-USDT" |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
