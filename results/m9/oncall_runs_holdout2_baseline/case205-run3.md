# 值班报告 case205-run3

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T03:03:31Z
- 模型：qwen3.7-flash；模型调用 9 次；token 输入 149,592、输出 21,027；费用 0.0467 元；耗时 208.1 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**warning**（规则 warning，模型 info）

2026-12-11 16:32 UTC 至 2026-12-12 00:30 UTC 期间采集正常，BTC-USDT 和 ETH-USDT 实时（ws）成交连续无中断，仅有一次短暂断线（22:52:39Z ConnectionClosedError，约 1 秒后恢复）。当前无告警触发。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 查询窗口 | 2026-12-11T16:32:00Z ~ 2026-12-12T00:30:00Z UTC | E16 |
| 窗口内断线次数 | 1 次 | E17 |
| 断线持续时间 | 1 秒 | E17 |
| 当前告警 | 0 个 | E3 |

## 发现

- 12-11 16:32~12-12 00:30 窗口内，BTC-USDT 和 ETH-USDT 每小时均有 ws 成交，无缺失小时。 〔E16〕
- 窗口内仅 1 次短暂断线：2026-12-11T22:52:39Z ConnectionClosedError，22:52:40Z 即 recovered，影响约 1 秒。 〔E17〕
- 当前无 Prometheus 告警触发。 〔E3〕

## 观察项

- 2026-12-11 00:38:04Z~15:21:56Z 主机合盖睡眠（Clamshell Sleep）导致该时段 ws 成交中断，但该时段不在本次询问窗口内。
- BTC-USDT 有 2 个未补齐断档（open/error 缺 35,665 笔、partial/rest 缺 284,914 笔已补 200,000 笔），需等每日作业对账归档兜底（E5、E10）。
- 12-11 每日作业尚未产出日报和对账结果（E8、E13），最终完整性待确认。
- 质量规则 index.snapshot_size（error 级）失败 2/843 = 0.2372%，示例为 zz500 成分数量异常，属阈值或维护问题（E2、E15）。

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT ETH-USDT --start 2026-12-11` — 触发 12-11 交易日的对账归档补齐，确保断档由官方归档兜底恢复完整率。
- `ticktrace quality inspect --rule index.snapshot_size` — 排查 index.snapshot_size 规则中 zz500 成分数量异常的原因，确认是历史数据问题还是阈值不合理。
- 保持笔记本接电源并关闭合盖睡眠，避免后续采集再次中断。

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
| E8 | reconcile_status（model） | `{"start": "2026-12-11", "end": "2026-12-11", "max_rows": 10}` | ok | {"query":{"start":"2026-12-11","end":"2026-12-11","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, toDate(exch_ts, 'Asia/Shanghai') AS trade_date, count() AS total_trades, sumIf(1, source='ws') AS ws_trades, sumIf(1, source='rest') AS rest_trades, sumIf(1, source='archive') AS archive_trades FROM trades FINAL WHERE exch_ts >= '2026-12-10 16:00:00' AND exch_ts < '2026-12-1` | ok | {"columns":["inst_id","trade_date","total_trades","ws_trades","rest_trades","archive_trades"],"rows":[["BTC-USDT","2026-12-11",374061,167995,206066,0],["ETH-USDT","2026-12-11",242773,73433,169340,0],[ |
| E10 | run_sql（model） | `{"sql": "SELECT inst_id, from_id, to_id, status, fill_method, filled_rows, detected_at, updated_at FROM gaps FINAL WHERE status != 'filled' AND inst_id = 'BTC-USDT' ORDER BY detected_at", "max_rows": 10}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","filled_rows","detected_at","updated_at"],"rows":[["BTC-USDT",1105246138,1105281802,"open","error",0,"2026-12-11T02:19:03.404000Z","2026- |
| E11 | run_sql（model） | `{"sql": "SELECT kind, detail, ts, duration_ms FROM collector_events WHERE ts >= '2026-12-11T15:00:00' AND ts < '2026-12-12T00:30:00' ORDER BY ts LIMIT 20", "max_rows": 20}` | ok | {"columns":["kind","detail","ts","duration_ms"],"rows":[["disconnect","ConnectionClosedError","2026-12-11T15:21:59.702000Z",0.0],["disconnect","ConnectionClosedError","2026-12-11T15:21:59.966000Z",0.0 |
| E12 | run_sql（model） | `{"sql": "SELECT min(exch_ts) AS min_exch, max(exch_ts) AS max_exch, count() AS cnt FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id >= 1105246138 AND trade_id <= 1105577858", "max_rows": 5}` | ok | {"columns":["min_exch","max_exch","cnt"],"rows":[["2026-12-11T02:19:01.698000Z","2026-12-11T15:22:00.664000Z",211142]],"row_count":1,"truncated":false,"max_rows":5,"tables":["trades"],"elapsed_ms":16. |
| E13 | daily_report（model） | `{"day": "2026-12-11"}` | tool_error | [not_found] 没有 2026-12-11 的日报。已有日报（最近 10 个）：2026-12-08、2026-12-10 |
| E14 | run_sql（model） | `{"sql": "SELECT inst_id, source, count() AS cnt, min(exch_ts) AS first_exch, max(exch_ts) AS last_exch FROM trades FINAL WHERE toDate(exch_ts, 'Asia/Shanghai') = '2026-12-11' GROUP BY inst_id, source ORDER BY inst_id, source", "max_rows": 20}` | ok | {"columns":["inst_id","source","cnt","first_exch","last_exch"],"rows":[["BTC-USDT","ws",167995,"2026-12-10T17:50:10.985000Z","2026-12-11T15:59:59.149000Z"],["BTC-USDT","rest",206066,"2026-12-10T17:52: |
| E15 | run_sql（model） | `{"sql": "SELECT scope, checked_rows, failed_rows, detail FROM dq_results WHERE rule = 'index.snapshot_size' AND started_at >= '2026-12-11T00:00:00' ORDER BY started_at DESC LIMIT 5", "max_rows": 5}` | ok | {"columns":["scope","checked_rows","failed_rows","detail"],"rows":[["all",843,2,"{\"examples\":[\"zz500 2021-09-13 n=499\",\"zz500 2021-09-27 n=499\"]}"],["all",0,0,""]],"row_count":2,"truncated":fals |
| E16 | run_sql（model） | `{"sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 16:32:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour", "max_rows": 20}` | ok | {"columns":["inst_id","hour","ws_trades"],"rows":[["BTC-USDT","2026-12-11T16:00:00Z",9168],["BTC-USDT","2026-12-11T17:00:00Z",19073],["BTC-USDT","2026-12-11T18:00:00Z",10983],["BTC-USDT","2026-12-11T1 |
| E17 | run_sql（model） | `{"sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-11 16:32:00' AND ts < '2026-12-12 00:30:00' GROUP BY kind, detail ORDER BY first_ts", "max_rows": 20}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["disconnect","ConnectionClosedError",1,"2026-12-11T22:52:39.409000Z","2026-12-11T22:52:39.409000Z"],["connect","wss://ws.okx.com/ws/v5/bu |
| E18 | reconcile_status（model） | `{"start": "2026-12-11", "end": "2026-12-12", "max_rows": 10}` | ok | {"query":{"start":"2026-12-11","end":"2026-12-12","inst_id":null,"passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
