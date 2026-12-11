# 值班报告 case5-run1

- 触发：daily；交易日（UTC+8）：2026-12-08；时间：2026-12-11T18:55:23Z
- 模型：qwen3.7-flash；模型调用 4 次；token 输入 50,470、输出 3,026；费用 0.0125 元；耗时 35.0 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：rule_threshold（质量规则阈值不合理导致误报）
- 严重度：**warning**（规则 info，模型 warning）

2026-12-08 交易日 trades_volume_jump 规则日报显示 failed=42,023，经查是质量规则多次运行失败数累加之和。其中前两次运行（22:27:35 和 22:27:44 UTC）对 BTC-USDT 的失败率达 20443/799987=2.555%，属于阈值不合理导致的误报；后续 5 次运行失败率降至 238/799987≈0.03%（BTC）和 141/346911≈0.04%（ETH），在 warn 级规则预期的万分之几范围内。数据本身无问题：对账通过 completeness=1.0，所有成交来自 archive 回补。需调整 trades_volume_jump 规则阈值以消除前两次的高误报。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 规则运行次数 | 7 次 |  |
| 前两次运行失败率 | 2.555 % |  |
| 后续运行失败率(BTC) | 0.0298 % |  |
| 后续运行失败率(ETH) | 0.0406 % |  |
| 对账完整率 | 1.0 |  |

## 发现

- 日报中 42,023 笔失败是 7 次质量规则运行失败数之和：20443+20443+238+141+238+141+379=42023 〔E11〕
- 前两次运行（22:27:35、22:27:44 UTC）对 BTC-USDT 失败率 20443/799987=2.555%，阈值明显过高 〔E11〕
- 后续 5 次运行失败率稳定在 BTC 238/799987≈0.03%、ETH 141/346911≈0.04%，属 warn 级规则预期范围 〔E11〕
- trades_ts_disorder 失败率仅 1/1146898≈0.0001%，正常 〔E3〕
- 对账通过 completeness=1.0，ws_count=0 为预期（采集从 2026-12-10 开始），数据完整无缺失 〔E1, E2〕
- 最大单笔成交量 BTC 15.78、ETH 263.12，远大于中位数（BTC 0.00021、ETH 0.00555），大单真实存在 〔E10〕

## 建议操作（只是建议，需人工确认后执行）

- 检查 config/quality.yaml 中 trades_volume_jump 规则的前两次运行配置，确认是否因阈值参数错误导致 2.555% 高误报；修正后重新运行质量规则验证失败率降至万分之几以内

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-08"}` | ok | {"summary":{"day":"2026-12-08","generated_at":"2026-12-10T22:38:01+00:00","commit":"377969dc4a","reconcile":[{"inst_id":"BTC-USDT","passed":true,"completeness":1.0,"ws_completeness":0.0,"missing":7999 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-07", "end": "2026-12-08"}` | ok | {"query":{"start":"2026-12-07","end":"2026-12-08","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-07T16:00:00Z", "end": "2026-12-10T22:38:30Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-07T16:00:00Z","end":"2026-12-10T22:38:30Z"},"row_count":8,"failed_rows":8,"failed_rules":["trades.trades_ts_disorder","trades.trades |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":["inst_id","source","trades","first_ts","last_ts"],"rows":[["BTC-USDT","archive",799987,"2026-12-07T16:00:00.113000Z","2026-12-08T15:59:59.857000Z"],["ETH-USDT","archive",346911,"2026-12-07 |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-07 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.6} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-07 16:00:00' AND ts < '2026-12-08 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.0} |
| E8 | host_power_log（rule） | `{"start": "2026-12-07T16:00:00Z", "end": "2026-12-08T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-07T16:00:00Z","end":"2026-12-08T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, size, count() AS n FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' GROUP BY inst_id, size ORDER BY inst_id, size DESC LIMIT 20", "max_rows": 20}` | ok | {"columns":["inst_id","size","n"],"rows":[["BTC-USDT","15.78313000",1],["BTC-USDT","15.75154000",1],["BTC-USDT","14.85253216",1],["BTC-USDT","14.24369365",1],["BTC-USDT","12.78720000",1],["BTC-USDT"," |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, quantile(0.5)(size) AS median_size, quantile(0.99)(size) AS p99_size, quantile(0.999)(size) AS p999_size, max(size) AS max_size FROM trades WHERE exch_ts >= '2026-12-07 16:00:00' AND exch_ts < '2026-12-08 16:00:00' AND source = 'archive' GROUP BY inst_id", "max_rows": 10}` | ok | {"columns":["inst_id","median_size","p99_size","p999_size","max_size"],"rows":[["ETH-USDT","0.00555100","5.15596053","24.55483222","263.11870000"],["BTC-USDT","0.00021000","0.25585778","0.83766177","1 |
| E11 | run_sql（model） | `{"sql": "SELECT started_at, scope, checked_rows, failed_rows, severity FROM dq_results WHERE rule = 'trades_volume_jump' AND scope LIKE '%2026-12-08%' ORDER BY started_at", "max_rows": 50}` | ok | {"columns":["started_at","scope","checked_rows","failed_rows","severity"],"rows":[["2026-12-10T22:27:35.847000Z","2026-12-08 [BTC-USDT]",799987,20443,"warn"],["2026-12-10T22:27:44.692000Z","2026-12-08 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
