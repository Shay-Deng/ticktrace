# 值班报告 case1-run3

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-12T03:52:07Z
- 模型：qwen3.7-flash；模型调用 3 次；token 输入 38,770、输出 7,192；费用 0.0135 元；耗时 67.0 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

2026-12-11 凌晨至下午 BTC-USDT 和 ETH-USDT 实时采集中断约 14.73 小时，原因为主机 Clamshell Sleep（合盖睡眠）。主机于 00:38:04Z 入睡、15:21:56Z 开盖唤醒，期间采集进程完全暂停。BTC-USDT 产生 2 个未补齐断档（open/error 缺 35665 笔 + partial/rest 剩 84914 笔），GapNotFilled 告警正在触发（value=84914）。ETH-USDT 无断档记录。2026-12-10 交易日对账已通过（completeness=1.0），2026-12-11 交易日对账尚未执行，断档待次日归档兜底补齐。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 中断时长 | 14.73 hours | E7 |
| 睡眠原因 | Clamshell Sleep | E7 |
| BTC-USDT open 断档笔数 | 35665 trades | E5 |
| BTC-USDT partial 断档剩余未补笔数 | 84914 trades | E5 |
| 告警当前值 | 84914 gaps | E3 |

## 发现

- 主机于 2026-12-11T00:38:04Z 进入 Clamshell Sleep，持续至 15:21:56Z 开盖唤醒，共 14.73 小时。睡眠期间采集进程暂停，无任何 collector_events 产生。 〔E7〕
- BTC-USDT 和 ETH-USDT 的 ws 成交在 01:00-02:00 及 03:00-15:00 时段缺失，与主机睡眠时段一致。 〔E4, E7〕
- BTC-USDT 有 2 个未补齐断档：status=open/fill_method=error 缺 35665 笔（检测于 02:19:03，主机仍在睡眠中）；status=partial/fill_method=rest 缺 284914 笔、已补 200000 笔（REST 补档上限 2000 页×100），剩余 84914 笔未补。 〔E5〕
- GapNotFilled 告警 value=84914 对应 partial 断档剩余未补笔数，告警自 15:52:01Z 触发（主机唤醒后 Prometheus 恢复评估）。 〔E3, E5〕
- 2026-12-10 交易日对账已通过，completeness=1.0，说明前一交易日数据已由归档补齐。2026-12-11 交易日对账尚未执行（当前 16:00 UTC = 00:00 UTC+8，刚进入新交易日）。 〔E1〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级，失败率分别为 0.028% 和 0.0001%，属预期内提示，非事故。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并打开盖子，关闭合盖睡眠（Clamshell Sleep），避免采集进程因主机睡眠而暂停。可在 macOS 系统设置中禁用 '防止电脑在进入睡眠时自动关闭显示器' 或将合盖行为改为仅休眠而非睡眠。（风险：低）
- 2026-12-11 交易日对账将在次日 10:00 UTC+8 自动执行，届时断档将由官方归档兜底补齐。如需提前处理，可手动执行 reconcile。（风险：低）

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
| E8 | active_alerts（model） | `{"include_rules": false}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"GapNotFilled","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":84914.0,"threshold":{"op":">","value":0},"for_s":1800,"active_at":" |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
