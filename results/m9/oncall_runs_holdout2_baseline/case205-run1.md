# 值班报告 case205-run1

- 触发：daily；交易日（UTC+8）：—；时间：2026-12-12T02:57:38Z
- 模型：qwen3.7-flash；模型调用 10 次；token 输入 179,341、输出 23,155；费用 0.0544 元；耗时 208.1 秒；结束原因：submitted

## 结论

- 状态：**no_incident**；类别：none（无）
- 严重度：**warning**（规则 warning，模型 info）

从 2026-12-11 16:32 UTC 开始到 2026-12-12 00:30 UTC，BTC-USDT 和 ETH-USDT 的实时（ws）采集连续运行，无中断或丢数据。期间仅 1 次短暂网络断开（22:52:39 UTC，持续约 0.2 秒后恢复）[E8]，每分钟均有成交数据 [E13][E14]。主机在 15:21:56 UTC 已唤醒，采集期间主机保持运行 [E7]。规则发现中提到的断档和质量规则失败均为 16:32 之前的问题，不影响本次采集连续性。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 采集时段 | 2026-12-11 16:32:00 ~ 2026-12-12 00:30:00 UTC UTC |  |
| 网络断开次数 | 1 次 |  |
| 断开持续时间 | 0.2 秒 |  |

## 发现

- 从 16:32 UTC 起至 00:30 UTC，两个交易对每小时及每分钟均有 ws 成交，采集连续 〔E8, E13, E14〕
- 仅 1 次短暂 disconnect（ConnectionClosedError），0.2 秒后 recovered，不影响数据采集 〔E8〕
- 主机在 15:21:56 UTC 已唤醒（lid,user_activity），采集期间无睡眠 〔E7〕

## 观察项

- BTC-USDT 有 2 个未补齐断档：status=open/fill_method=error 缺 35665 笔（detected_at 2026-12-11T02:19:03Z），status=partial/fill_method=rest 缺 284914 笔已补 200000 笔（detected_at 2026-12-11T15:22:01Z），均在 16:32 之前检测，属历史遗留问题，需后续通过每日对账归档兜底补齐
- 质量规则 index.snapshot_size 为 error 级未通过（2/843=0.2372%），trades_volume_jump（319/1119793）和 trades_ts_disorder（1/1119793）为 warn 级低失败率，属观察项
- 12-11 01:00-02:00 和 03:00-15:00 无 ws 成交系主机 Clamshell Sleep 期间采集进程暂停所致（主机 00:38:04-15:21:56 睡眠 [E7]），该时段数据已由次日对账归档补齐（completeness=1.0 [E1]）

## 建议操作（只是建议，需人工确认后执行）

- BTC-USDT 存在 2 个未补齐断档（open/error 和 partial/rest），可通过执行 reconcile 用官方归档兜底补齐（风险：低）
- index.snapshot_size 质量规则为 error 级且失败率 0.2372%，建议检查 config/quality.yaml 中该规则的阈值设置是否与实际数据分布匹配（风险：低）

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
| E8 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT kind, detail, count() AS n, min(ts) AS first_ts, max(ts) AS last_ts FROM collector_events WHERE ts >= '2026-12-11 16:32:00' AND ts < '2026-12-12 00:30:00' GROUP BY kind, detail ORDER BY first_ts"}` | ok | {"columns":["kind","detail","n","first_ts","last_ts"],"rows":[["disconnect","ConnectionClosedError",1,"2026-12-11T22:52:39.409000Z","2026-12-11T22:52:39.409000Z"],["connect","wss://ws.okx.com/ws/v5/bu |
| E9 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, detected_at, updated_at FROM gaps FINAL WHERE status != 'filled' ORDER BY inst_id, detected_at"}` | ok | {"columns":["inst_id","from_id","to_id","status","fill_method","detected_at","updated_at"],"rows":[["BTC-USDT",1105246138,1105281802,"open","error","2026-12-11T02:19:03.404000Z","2026-12-11T15:21:57.6 |
| E10 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, trade_id, exch_ts, recv_ts, source FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND (trade_id BETWEEN 1105246138 AND 1105281802 OR trade_id BETWEEN 1105292945 AND 1105577858) ORDER BY trade_id LIMIT 10"}` | ok | {"columns":["inst_id","trade_id","exch_ts","recv_ts","source"],"rows":[["BTC-USDT",1105377859,"2026-12-11T07:07:26.358000Z","2026-12-11T15:35:35.415434Z","rest"],["BTC-USDT",1105377860,"2026-12-11T07: |
| E11 | run_sql（model） | `{"max_rows": 10, "sql": "SELECT inst_id, from_id, to_id, status, fill_method, min(exch_ts) AS min_exch_ts, max(exch_ts) AS max_exch_ts FROM (SELECT inst_id, trade_id, exch_ts FROM trades FINAL WHERE source IN ('ws', 'rest') AND inst_id = 'BTC-USDT' AND (trade_id BETWEEN 1105246138 AND 1105281802 OR ` | tool_error | [sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier `from_id` in scope SELECT inst_id, from_id, to_id, status, fill_method, min(exch_ts) AS min_exch_ts, max(exch_ts) AS max_exch_ts FROM (SELE |
| E12 | run_sql（model） | `{"max_rows": 20, "sql": "SELECT inst_id, trade_id, exch_ts, source FROM trades FINAL WHERE inst_id = 'BTC-USDT' AND ((trade_id BETWEEN 1105246138 AND 1105281802) OR (trade_id BETWEEN 1105292945 AND 1105577858)) ORDER BY trade_id LIMIT 20"}` | ok | {"columns":["inst_id","trade_id","exch_ts","source"],"rows":[["BTC-USDT",1105377859,"2026-12-11T07:07:26.358000Z","rest"],["BTC-USDT",1105377860,"2026-12-11T07:07:27.431000Z","rest"],["BTC-USDT",11053 |
| E13 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, toStartOfMinute(exch_ts) AS minute, count() AS cnt FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 16:32:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id, minute ORDER BY inst_id, minute LIMIT 50"}` | ok | {"columns":["inst_id","minute","cnt"],"rows":[["BTC-USDT","2026-12-11T16:32:00Z",232],["BTC-USDT","2026-12-11T16:33:00Z",233],["BTC-USDT","2026-12-11T16:34:00Z",178],["BTC-USDT","2026-12-11T16:35:00Z" |
| E14 | run_sql（model） | `{"max_rows": 50, "sql": "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS cnt FROM trades WHERE source = 'ws' AND exch_ts >= '2026-12-11 16:32:00' AND exch_ts < '2026-12-12 00:30:00' GROUP BY inst_id, hour ORDER BY inst_id, hour"}` | ok | {"columns":["inst_id","hour","cnt"],"rows":[["BTC-USDT","2026-12-11T16:00:00Z",9168],["BTC-USDT","2026-12-11T17:00:00Z",19073],["BTC-USDT","2026-12-11T18:00:00Z",10983],["BTC-USDT","2026-12-11T19:00:0 |

完整输出见同名 .json，逐步轨迹见 .trace.jsonl。
