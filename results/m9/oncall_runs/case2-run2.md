# 值班报告 case2-run2

- 触发：daily；交易日（UTC+8）：2026-12-09；时间：2026-12-11T19:08:41Z
- 模型：qwen3.7-flash；模型调用 1 次；token 输入 9,908、输出 1,931；费用 0.0035 元；耗时 18.9 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：unknown（原因不明）
- 严重度：**critical**（规则 info，模型 critical）

交易日 2026-12-09（UTC+8）全天数据缺失：trades 表中无任何成交记录，对账和日报均未生成。主机未睡眠、无断线事件、无断档记录，根因不明。需人工排查采集进程日志和 OKX 侧状态。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失交易日 | 2026-12-09 UTC+8 |  |
| 缺失时长 | 24 小时 (UTC) |  |
| 缺失成交笔数 | 0 笔 |  |
| 主机睡眠次数 | 0 次 |  |
| 断线事件数 | 0 条 |  |
| 未补齐断档数 | 0 个 |  |

## 发现

- 交易日 2026-12-09 在 trades 中没有任何成交记录 〔E5〕
- reconcile_status 中没有 2026-12-09 的对账记录 〔E2〕
- reports/daily/2026-12-09.json 不存在 〔E1〕
- 主机在 2026-12-08T16:00Z 至 2026-12-09T16:00Z 期间无睡眠记录 〔E8〕
- collector_events 在该窗口内无事件 〔E7〕
- gaps 表在该窗口内无非 filled 断档 〔E6〕

## 建议操作（只是建议，需人工确认后执行）

- 手动触发对账、K线、质量规则和日报，确认归档数据是否存在并补齐
- 检查采集进程日志，确认 2026-12-08T16:00Z 至 2026-12-09T16:00Z 期间的连接状态和错误信息
- 联系 OKX 或查询其状态页，确认该时段交易对是否正常

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | daily_report（rule） | `{"day": "2026-12-09"}` | tool_error | [not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E2 | reconcile_status（rule） | `{"start": "2026-12-08", "end": "2026-12-09"}` | ok | {"query":{"start":"2026-12-08","end":"2026-12-09","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-08","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E3 | quality_results（rule） | `{"passed": false, "start": "2026-12-08T16:00:00Z", "end": "2026-12-11T02:25:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-08T16:00:00Z","end":"2026-12-11T02:25:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E4 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, source, count() AS trades, min(exch_ts) AS first_ts, max(exch_ts) AS last_ts FROM trades WHERE exch_ts >= '2026-12-08 16:00:00' AND exch_ts < '2026-12-09 16:00:00' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 50}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["trades"],"elapsed_ms":9.4} |
| E6 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' AND detected_at >= '2026-12-08 16:00:00' AND detected_` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":2.8} |
| E7 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-08 16:00:00' AND ts < '2026-12-09 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":30,"tables":["collector_events"],"elapsed_ms":2.6} |
| E8 | host_power_log（rule） | `{"start": "2026-12-08T16:00:00Z", "end": "2026-12-09T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-08T16:00:00Z","end":"2026-12-09T16:00:00Z","min_minutes":10},"counts":{"sleep":0,"wake":0,"darkwake":0},"asleep_periods":[],"short_periods_omitted":0,"events":[],"events_tru |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
