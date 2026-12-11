# 值班报告 case1-run1

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T17:34:12Z
- 模型：qwen3.7-flash；模型调用 16 次；token 输入 228,205、输出 5,176；费用 0.0498 元；耗时 72.6 秒；结束原因：forced:max_tokens

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T02:19:02Z

2026-12-11 UTC 凌晨 BTC-USDT 实时采集中断约 1 小时 41 分钟（00:38:04–02:19:02 UTC），原因为主机合盖睡眠（Clamshell Sleep）。睡眠期间采集进程暂停，产生一个未补齐断档（gap 1，35,665 笔，REST 补档失败，status=open）。此外，下午 15:21:59 UTC 出现短暂 ConnectionClosedError，产生第二个断档（gap 2，284,914 笔），REST 补档受上限限制只补了 200,000 笔，剩余 84,914 笔未补齐，触发 GapNotFilled 告警。ETH-USDT 在凌晨同样时段也受影响，但未产生未补齐断档。质量规则 trades_volume_jump 和 trades_ts_disorder 的 warn 级失败属于预期现象，非事故。

## 发现

- BTC-USDT 在 00:38:04–02:19:02 UTC 发生采集中断，原因是主机合盖睡眠导致采集进程暂停。证据：host_power_log 显示 00:38:04 进入 Clamshell Sleep，02:19:02 从 darkwake 唤醒；collector_events 在 00:38:50 后无事件直到 02:19:02；trades 中 ws 成交在 00:38:05 到 02:19:01 之间几乎为零。 〔E7, E8, E13, E16〕
- gap 1（from_id=1105246138, to_id=1105281802，35,665 笔）status=open，fill_method=error，REST 补档失败，需依赖次日归档对账兜底。 〔E9, E16〕
- gap 2（from_id=1105292945, to_id=1105577858，284,914 笔）status=partial，filled_rows=200,000，fill_method=rest，因 REST 补档上限 20 万笔导致未完全补齐，剩余 84,914 笔触发 GapNotFilled 告警。 〔E9, E3〕
- ETH-USDT 在凌晨同样时段也受影响（ws 成交仅 4 笔），但 gaps 表无未补齐记录，completeness 应为 1。 〔E10, E14〕
- 质量规则 trades_volume_jump 和 trades_ts_disorder 为 warn 级别，失败率极低（万分之几），属预期现象，不构成事故。 〔E2〕

## 建议操作（只是建议，需人工确认后执行）

- 保持笔记本接电源并关闭合盖睡眠，避免采集进程被挂起（风险：低）
- gap 1 和 gap 2 的未补齐部分将在次日（12-12）每日对账时由官方归档兜底补齐，无需手动干预（风险：低）
- 如需提前处理 gap 2，可执行 ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-11 下载归档补齐，但通常等每日作业即可（风险：低）

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{"start":"2026-12-10","end":"2026-12-12","inst_id":null,"passed":null},"row_count":2,"passed":2,"failed":0,"rows":[{"trade_date":"2026-12-10","exchange":"okx","inst_id":"BTC-USDT","archive_co |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T16:00:00Z", "end": "2026-12-11T16:00:00Z", "max_rows": 30}` | ok | {"query":{"target":null,"rule":null,"passed":false,"start":"2026-12-10T16:00:00Z","end":"2026-12-11T16:00:00Z"},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder","trades.trad |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"GapNotFilled","state":"firing","severity":"warning","labels":{"inst":"BTC-USDT"},"value":84914.0,"threshold":{"op":">","value":0},"for_s":1800,"active_at":" |
| E4 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT * FROM collector_events FINAL WHERE inst_id IN ('BTC-USDT', 'ETH-USDT') AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 16:00:00' ORDER BY exch_ts"}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E5 | sql_schema（model） | `{}` | ok | {"database":"ticktrace_oncall_eval","tables":{"ashare_adj_factor":[["code","LowCardinality(String)"],["ex_date","Date"],["fore_factor","Decimal(18, 8)"],["back_factor","Decimal(18, 8)"],["adjust_facto |
| E6 | run_sql（model） | `{"max_rows": 200, "sql": "SELECT * FROM collector_events FINAL WHERE ts >= '2026-12-11 00:00:00' AND ts < '2026-12-11 16:00:00' ORDER BY ts"}` | tool_error | [sql_error] 查询失败（ClickHouse 错误码 181） |
| E7 | run_sql（model） | `{"max_rows": 200, "sql": "SELECT * FROM collector_events WHERE ts >= '2026-12-11 00:00:00' AND ts < '2026-12-11 16:00:00' ORDER BY ts"}` | ok | {"columns":["ts","kind","conn_id","detail","duration_ms"],"rows":[["2026-12-11T00:18:34.997000Z","disconnect","business-20261210T175822-2","pong_timeout",0.0],["2026-12-11T00:18:36.096000Z","connect", |
| E8 | host_power_log（model） | `{"end": "2026-12-11T03:00:00Z", "start": "2026-12-11T00:00:00Z"}` | ok | {"query":{"start":"2026-12-11T00:00:00Z","end":"2026-12-11T03:00:00Z","min_minutes":10},"counts":{"sleep":129,"wake":6,"darkwake":123},"asleep_periods":[{"start":"2026-12-11T00:38:04Z","end":null,"hou |
| E9 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT * FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY detected_at"}` | ok | {"columns":["exchange","inst_id","from_id","to_id","detected_by","detected_at","status","filled_rows","fill_method","fill_seconds","updated_at"],"rows":[["okx","BTC-USDT",1105246138,1105281802,"online |
| E10 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT * FROM gaps FINAL WHERE inst_id = 'ETH-USDT' AND status != 'filled' ORDER BY detected_at"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":50,"tables":["gaps"],"elapsed_ms":3.4} |
| E11 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, source, count() as cnt FROM trades FINAL WHERE exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, source"}` | ok | {"columns":["inst_id","source","cnt"],"rows":[["ETH-USDT","ws",23507],["BTC-USDT","rest",201870],["BTC-USDT","ws",66676],["ETH-USDT","rest",167342]],"row_count":4,"truncated":false,"max_rows":50,"tabl |
| E12 | run_sql（model） | `{"max_rows": 100, "sql": "SELECT inst_id, source, min(exch_ts) as first_ts, max(exch_ts) as last_ts, count() as cnt FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND exch_ts >= '2026-12-11 00:00:00' AND exch_ts < '2026-12-11 16:00:00' GROUP BY inst_id, source"}` | ok | {"columns":["inst_id","source","first_ts","last_ts","cnt"],"rows":[["BTC-USDT","rest","2026-12-11T00:15:56.113000Z","2026-12-11T15:22:00.664000Z",201870],["BTC-USDT","ws","2026-12-11T00:00:00.081000Z" |
| E13 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT count() FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND source = 'ws' AND exch_ts >= '2026-12-11 00:38:00' AND exch_ts < '2026-12-11 02:19:00'"}` | ok | {"columns":["count()"],"rows":[[10]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":10.8} |
| E14 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT count() FROM trades FINAL WHERE inst_id = 'ETH-USDT' AND source = 'ws' AND exch_ts >= '2026-12-11 00:38:00' AND exch_ts < '2026-12-11 02:19:00'"}` | ok | {"columns":["count()"],"rows":[[4]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":22.8} |
| E15 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT trade_id, exch_ts FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id IN (1105246138, 1105281802, 1105292945, 1105577858) ORDER BY trade_id"}` | ok | {"columns":["trade_id","exch_ts"],"rows":[[1105577858,"2026-12-11T15:22:00.664000Z"]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":16.0} |
| E16 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT trade_id, exch_ts, source FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND (trade_id = 1105246137 OR trade_id = 1105281803 OR trade_id = 1105292944 OR trade_id = 1105577859) ORDER BY trade_id"}` | ok | {"columns":["trade_id","exch_ts","source"],"rows":[[1105246137,"2026-12-11T00:38:05.284000Z","ws"],[1105281803,"2026-12-11T02:19:01.698000Z","ws"],[1105292944,"2026-12-11T02:44:56.037000Z","ws"],[1105 |
| E17 | daily_report（model） | `{"day": "2026-12-11"}` | tool_error | [not_found] 没有 2026-12-11 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E18 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT trade_date, inst_id, completeness, ws_count, db_count, archive_count, missing FROM reconcile_daily WHERE trade_date = '2026-12-11' AND inst_id = 'ETH-USDT'"}` | ok | {"columns":[],"rows":[],"row_count":0,"truncated":false,"max_rows":10,"tables":["reconcile_daily"],"elapsed_ms":5.2} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
