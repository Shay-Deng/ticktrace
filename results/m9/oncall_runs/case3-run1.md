# 值班报告 case3-run1

- 触发：alert；交易日（UTC+8）：—；时间：2026-12-11T21:16:11Z
- 模型：qwen3.7-flash；模型调用 11 次；token 输入 185,568、输出 9,818；费用 0.0450 元；耗时 106.1 秒；结束原因：submitted

## 结论

- 状态：**incident**；类别：gap_fill_incomplete（断档补齐不完整（REST 补档上限、窗口或报错））
- 严重度：**warning**（规则 warning，模型 warning）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

BTC-USDT 在 2026-12-11 (UTC+8) 交易日存在 120,579 笔成交缺失，原因是主机睡眠（Clamshell Sleep）导致实时采集中断 14.73 小时，唤醒后 REST 补档受限（仅补齐 200,000 笔中的 200,000 笔，另一断档补档出错），且每日作业尚未处理该交易日，归档兜底未完成。告警 GapNotFilled 触发是因为 gaps 表中有未 filled 的记录，但根本原因是主机睡眠导致的采集中断和 REST 补档上限限制。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 缺失笔数 | 120579 笔 | E12 |
| 主机睡眠时长 | 14.73 小时 | E7 |
| REST 补档笔数 | 200000 笔 | E5 |
| ws 采集笔数（断档间 gap） | 11142 笔 | E11 |

## 发现

- 主机在 2026-12-11T00:38:04Z 入睡，直到 2026-12-11T15:21:56Z 才唤醒，睡眠时长 14.73 小时，导致实时采集中断。 〔E7〕
- BTC-USDT 有两个未补齐的断档：一个 status=open, fill_method=error（缺 35,665 笔），一个 status=partial, fill_method=rest（缺 284,914 笔，已补 200,000 笔）。 〔E5〕
- 断档区间（trade_id 1105246138 到 1105577858）内共有 331,721 个编号，trades 表中仅存在 211,142 笔（11,142 ws + 200,000 rest），缺失 120,579 笔。 〔E9, E11, E12, E14〕
- 2026-12-11 交易日的对账尚未运行（reconcile_status 返回空），归档兜底未完成。 〔E10〕
- 告警 GapNotFilled 正在触发，当前值 84,914.0（可能是 partial 断档剩余未补笔数 84,914）。 〔E3〕

## 建议操作（只是建议，需人工确认后执行）

- `ticktrace reconcile --inst BTC-USDT --start 2026-12-11` — 运行每日作业对账，用 OKX 官方归档补齐缺失的 120,579 笔成交。
- 为避免未来类似事件，保持主机接电源并关闭合盖睡眠。（风险：低）

未采纳的建议：
- `ticktrace derive candles --inst BTC-USDT --start 2026-12-11 && ticktrace quality run --date 2026-12-11`：含写入、删除或 shell 拼接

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
| E8 | run_sql（model） | `{"sql": "SELECT from_id, to_id, status, fill_method, detected_at, updated_at FROM gaps FINAL WHERE inst_id = 'BTC-USDT' AND status != 'filled' ORDER BY detected_at", "max_rows": 10}` | ok | {"columns":["from_id","to_id","status","fill_method","detected_at","updated_at"],"rows":[[1105246138,1105281802,"open","error","2026-12-11T02:19:03.404000Z","2026-12-11T15:21:57.670000Z"],[1105292945, |
| E9 | run_sql（model） | `{"sql": "SELECT inst_id, min(exch_ts) as min_exch, max(exch_ts) as max_exch, count() as cnt FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id BETWEEN 1105246138 AND 1105577858 GROUP BY inst_id", "max_rows": 10}` | ok | {"columns":["inst_id","min_exch","max_exch","cnt"],"rows":[["BTC-USDT","2026-12-11T02:19:01.698000Z","2026-12-11T15:22:00.664000Z",211142]],"row_count":1,"truncated":false,"max_rows":10,"tables":["tra |
| E10 | reconcile_status（model） | `{"start": "2026-12-11", "end": "2026-12-11", "inst_id": "BTC-USDT"}` | ok | {"query":{"start":"2026-12-11","end":"2026-12-11","inst_id":"BTC-USDT","passed":null},"row_count":0,"passed":0,"failed":0,"rows":[],"truncated":false} |
| E11 | run_sql（model） | `{"sql": "SELECT source, count() as cnt FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id BETWEEN 1105246138 AND 1105577858 GROUP BY source", "max_rows": 10}` | ok | {"columns":["source","cnt"],"rows":[["ws",11142],["rest",200000]],"row_count":2,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":22.4} |
| E12 | run_sql（model） | `{"sql": "SELECT count() FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id BETWEEN 1105246138 AND 1105577858", "max_rows": 10}` | ok | {"columns":["count()"],"rows":[[211142]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":22.2} |
| E13 | run_sql（model） | `{"sql": "SELECT count() FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND trade_id BETWEEN 1105246138 AND 1105281802", "max_rows": 10}` | ok | {"columns":["count()"],"rows":[[0]],"row_count":1,"truncated":false,"max_rows":10,"tables":["trades"],"elapsed_ms":14.1} |
| E14 | run_sql（model） | `{"sql": "SELECT 1105577858 - 1105246138 + 1 as total_ids, 1105281802 - 1105246138 + 1 as open_ids, 1105577858 - 1105292945 + 1 as partial_ids, (1105577858 - 1105246138 + 1) - (1105281802 - 1105246138 + 1) - (1105577858 - 1105292945 + 1) as gap_between", "max_rows": 10}` | ok | {"columns":["total_ids","open_ids","partial_ids","gap_between"],"rows":[[331721,35665,284914,11142]],"row_count":1,"truncated":false,"max_rows":10,"tables":[],"elapsed_ms":7.5} |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
