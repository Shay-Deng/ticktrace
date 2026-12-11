# 值班报告 case3-run3

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T21:34:33Z
- 模型：qwen3.7-flash；模型调用 2 次；token 输入 26,231、输出 2,640；费用 0.0074 元；耗时 26.1 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：rule_threshold（质量规则阈值不合理导致误报）
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

GapNotFilled 告警因规则未考虑归档兜底而持续误报。主机合盖睡眠 2026-12-11T00:38:04Z~15:21:56Z 导致采集中断，产生两个断档（共 320,579 个编号），REST 补档仅覆盖 200,000 笔。但 2026-12-10 交易日对账已通过（completeness=1.0），数据由官方归档兜底补齐。告警规则应改为：对账通过后不再将已归档补齐的断档视为未处理。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 主机睡眠时长 | 14.73 hours | E7 |
| 断档总缺失编号 | 320579 ids | E5 |
| REST 已补笔数 | 200000 rows | E5 |
| 对账完整率 | 1.0 | E1 |
| 告警当前值 | 84914.0 | E3 |

## 发现

- 主机合盖睡眠 14.73 小时导致采集中断，产生两个未完全补齐的断档 〔E5, E6, E7〕
- REST 补档受 OKX 限制，partial 断档仅补 200,000 笔（上限），open/error 断档补档过程出错 〔E5〕
- 2026-12-10 交易日对账已通过，completeness=1.0，数据由官方归档兜底补齐 〔E1〕
- GapNotFilled 告警值 84914 来自 gaps 表残留记录，但实际数据完整，属规则未考虑归档兜底的误报 〔E3, E5, E1〕

## 建议操作（只是建议，需人工确认后执行）

- 修复 GapNotFilled 告警规则：在判断断档是否未补齐时，先查 reconcile_daily 对应交易日的 completeness，若为 1.0 则不应触发告警；或在每日对账通过后自动将已归档补齐的 gaps 标记为 filled。（风险：低，仅调整告警评估逻辑）
- 保持笔记本接电源并关闭合盖睡眠，避免后续采集中断。（风险：无）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"GapNotFilled","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":84914.0,"threshold":{"op":">","value":0},"for_s":1800,"active_at":" |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T17:00:00Z",1569],["BTC-USDT","2026-12-10T18:00:00Z",13573],["BTC-USDT","2026-12-10T19:00:00Z",14305],["BTC-USDT","2026-12-10T2 |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","error",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 16:00:00' AND ts < '2026-12-11 16:00:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["connect","wss://ws.okx.com/ws/v5/public",10,"2026-12-10T17:50:10.991000Z","2026-12-11T15:22:00.616000Z"],["connect","wss://ws.okx.com/ws |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z","min_minutes":10},"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:38:04Z","end":"2026-1 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
