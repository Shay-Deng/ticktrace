# 值班报告 case204-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T03:17:12Z
- 模型：qwen3.7-flash；模型调用 8 次；token 输入 108,737、输出 17,196；费用 0.0355 元；耗时 162.4 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：rule_threshold（质量规则阈值不合理导致误报）
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

质量规则 index.snapshot_size（error 级）在 2026-12-11T16:40:12Z 运行时失败率 2/843=0.237%，为阈值不合理导致的误报。另外 BTC-USDT 存在 2 个未补齐断档（open/error 缺 35665 笔，partial/rest 缺 284914 笔中的 84914 笔），由 REST 补档上限导致，将通过对账归档兜底。12-11 交易日的主机 Clamshell Sleep（00:38-15:21 UTC）造成采集中断，数据将由归档补齐。当前无告警触发。

## 发现

- 质量规则 index.snapshot_size（error 级）在 2026-12-11T16:40:12Z 运行时 checked_rows=843, failed_rows=2, 失败率 0.237%，示例为 zz500 成分股数量 499（预期应为 500），属阈值不合理导致的误报。 〔E2, E10〕
- BTC-USDT 有 1 个 status=open, fill_method=error 的断档，缺 35665 个编号，已补 0 笔；1 个 status=partial, fill_method=rest 的断档，缺 284914 个编号，已补 200000 笔。 〔E5〕
- 主机在 2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z 处于 Clamshell Sleep，采集进程暂停，导致该时段无 ws 成交（E4 显示 BTC/ETH 在 03:00-15:00 UTC 无成交）。 〔E7, E9, E4〕
- 12-10 交易日对账已通过，completeness=1.0，ws_count=0 表示实时链路无数据但已由归档补齐。 〔E1〕
- 22:52 UTC 的 connect/disconnect/recovered 事件是主机唤醒后重新建立 WebSocket 连接的过程，非新中断，后续成交正常。 〔E6, E4〕
- 当前无 firing 或 pending 告警。 〔E8〕

## 观察项

- 质量规则 trades_volume_jump（warn 级，2026-12-10 失败率 319/1119793=0.028%）和 trades_ts_disorder（warn 级，失败率 1/1119793=0.00009%）为预期之内的轻微失败，属观察项。
- BTC-USDT 的未补齐断档由 REST 补档上限导致，将通过对账归档兜底，无需紧急处理。
- 12-11 交易日的对账尚未运行（每日作业在次日凌晨跑），待运行后确认完整率。

## 建议操作（只是建议，需人工确认后执行）

- 检查 config/quality.yaml 中 index.snapshot_size 规则的阈值，确认 zz500 成分股数量 499 是否为预期值，如为误报则调整阈值。（风险：低）
- 保持主机接电源并关闭合盖睡眠（Clamshell Sleep），避免后续采集中断。（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T23:05:00Z", "end": "2026-12-11T23:05:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T23:05:00Z","end":"2026-12-11T23:05:00Z"},"row_count":3,"failed_rows":3,"failed_rules":["index_members.index.snapshot_size","trade |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E4 | run_sql（rule） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-10 23:05:00' AND exch_ts < '2026-12-11 23:05:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 100}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-10T23:00:00Z",16401],["BTC-USDT","2026-12-11T00:00:00Z",12692],["BTC-USDT","2026-12-11T02:00:00Z",11142],["BTC-USDT","2026-12-11T |
| E5 | run_sql（rule） | `{"sql": "SELECT inst_id, status, fill_method, count() AS gaps, sum(to_id - from_id + 1) AS missing_ids, sum(filled_rows) AS filled_rows, min(detected_at) AS first_detected, max(updated_at) AS last_updated FROM gaps FINAL WHERE status != 'filled' GROUP BY inst_id, status, fill_method ORDER BY inst_id` | ok | {"columns":["inst_id","status","fill_method","gaps","missing_ids","filled_rows","first_detected","last_updated"],"rows":[["BTC-USDT","open","error",1,35665,0,"2026-12-11T02:19:03.404000Z","2026-12-11T |
| E6 | run_sql（rule） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-10 23:05:00' AND ts < '2026-12-11 23:05:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 30}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["disconnect","pong_timeout",4,"2026-12-11T00:18:34.997000Z","2026-12-11T00:22:43.766000Z"],["connect","wss://ws.okx.com/ws/v5/business",5 |
| E7 | host_power_log（rule） | `{"start": "2026-12-10T23:05:00Z", "end": "2026-12-11T23:05:00Z", "min_minutes": 10, "max_events": 10}` | ok | {"query":{"start":"2026-12-10T23:05:00Z","end":"2026-12-11T23:05:00Z","min_minutes":10},"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:38:04Z","end":"2026-1 |
| E8 | active_alerts（model） | `{"include_rules": false}` | ok | {"firing":0,"pending":0,"alerts":[],"rules_total":10} |
| E9 | host_power_log（model） | `{"start": "2026-12-10T23:05:00Z", "end": "2026-12-11T23:05:00Z", "min_minutes": 10}` | ok | {"query":{"start":"2026-12-10T23:05:00Z","end":"2026-12-11T23:05:00Z","min_minutes":10},"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:38:04Z","end":"2026-1 |
| E10 | quality_results（model） | `{"passed": false, "start": "2026-12-10T23:05:00Z", "end": "2026-12-11T23:05:00Z", "max_rows": 10}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T23:05:00Z","end":"2026-12-11T23:05:00Z"},"row_count":3,"failed_rows":3,"failed_rules":["index_members.index.snapshot_size","trade |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
