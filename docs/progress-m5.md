# M5 进度：实时模拟盘与回放一致性（G6）

分支 `claude/m5-paper`（从改写后的 main 切出）。合并时由主线汇总进 `docs/progress.md` 和 README 指标表。

## 做了什么

| 内容 | 位置 | design |
|---|---|---|
| 报文解析抽成 `RawDecoder`，回放的 `RawFeed` 与实时的 `LiveFeed` 共用 | `src/ticktrace/backtest/feeds.py` | §8.1、§8.7 |
| `assemble` 可传入 Feed；留档写出抽成 `write_archive` | `src/ticktrace/backtest/runner.py` | §8.6 |
| 撮合器订单簿失去同步时的可选回调（模拟盘用来重新订阅，不影响撮合） | `src/ticktrace/backtest/matcher.py` | §8.7 |
| 实时模拟盘 `PaperSession`：订阅 `books`、`trades-all`，先写本次运行自己的原始层再入队，引擎线程运行与回测同一个 `Engine`/`Matcher`/做市示例策略；`replay` 用同一份原始层离线重放 | `src/ticktrace/backtest/paper.py` | §8.7 |
| 一致性比较：成交逐笔（键：订单号、成交序号、价格、数量、原因）、整行、订单表、`result_sha256`、`events_sha256`；与采集器原始层比较 tradeId、seqId 覆盖率 | `src/ticktrace/backtest/consistency.py` | §8.7、§3 G6 |
| 命令行 `ticktrace paper run --config <yaml> --seconds N` | `src/ticktrace/backtest/cli.py`，`cli.py` 中注册一行 | §8.7 |
| 模拟盘配置（策略和撮合参数与回测示例相同） | `config/paper_okx_mm.yaml` | — |
| 可重跑的实测脚本 | `scripts/paper_consistency.py` → `results/m5/paper_consistency.json` | §3 G6、§10 |

### 测试（`tests/test_bt_paper.py`，10 个）

- 本地仿交易所（两个 websockets 服务端）把固定数据集里的真实 OKX 报文（books 1,500 条和同一时段的 trades-all）原样推给 `PaperSession`：所有报文都进了原始层，原始层校验通过，接收时间跨连接严格递增；实时与回放的成交逐笔一致，两个哈希都相同。
- 故意制造不一致：`PaperConfig(drop_every=97)` 让实时引擎每 97 条报文漏一条（原始层照写）。测试要求实时订单簿出现断档、触发重新订阅（仿交易所收到 unsubscribe），比较结果判为不一致：事件流哈希、结果哈希都不同，一致率 < 1，并给出第一处分歧的位置。
- 比较函数逐项单测：价格不同、键相同但时间不同、回放少一笔、多一笔、两边都为空；留档目录比较；采集器分段选择；行情覆盖率（去掉一半成交报文时覆盖率落在 0.3～0.7）。
- `LiveFeed` 与 `RawFeed` 用同一解码器；A 股配置不能用实时 Feed；命令行输出。

## 实测结果（2026-12-11，Apple M5 Pro，CPython 3.12.16）

`results/m5/paper_consistency.json`，git 提交 164c5a1，工作区干净。

| 项 | 数值 |
|---|---|
| 判定 | PASS |
| 实跑时长 | 3,600.4 秒（事件时间跨度 3,599.4 秒） |
| 样本量 | 原始报文 75,821 条（books 增量 35,865 条、逐笔成交 39,954 笔），引擎事件 104,042 个，订单 8,728 张，成交 5,449 笔（BOOK_CROSS 1,766、TAKER 1,646、CROSSED 1,478、QUEUE 559） |
| **回放一致率** | **100%（5,449/5,449）**，整行逐行相同 5,449 行，第一处分歧：无 |
| 订单表、`result_sha256`、`events_sha256` | 三项都相同（`result_sha256=63bac427…c071`，`events_sha256=23729fb8…5467`） |
| 实时运行状况 | 两条连接各连 1 次、未断线；订单簿 35,865 次推送全部 ok，重新订阅 0 次；接收时间调整 0 次；队列最大积压 129 行；守恒校验通过 |
| 离线回放耗时 | 10.06 秒（含写事件流） |
| 与采集器（7 天连续采集）比较 | 交易所时间窗 3,579 秒（两端各去掉 10 秒）：逐笔成交两边都是 39,492 笔，完全重合；books 增量两边都是 35,667 个 seqId，完全重合 |
| 本次原始层 | 8 个封存段，9.1 MB，清单校验通过 |

说明：这一小时内两条连接都没有断线，订单簿也没有失步，所以“断线重连、重新订阅后仍一致”只由测试覆盖，没有在实盘中遇到。

## 和设计的偏离（design §8.7 已补充）

| 偏离 | 原因 |
|---|---|
| 产物放在 `$TICKTRACE_DATA/paper/{name}-{本地时间}/{raw,live,replay}`，不是 `runs/paper-{date}/` | 原始层与两份留档放在一起，回放只需要这一个目录；同一天可以跑多次 |
| 写原始层前把 `recv_ns` 调成跨连接严格递增（必要时加 1 纳秒） | 回放按 `(recv_ns, conn, ...)` 排序；接收时间相同时按连接名排序可能与实时处理顺序不同。调整后排序键第一项唯一 |
| 引擎在单独线程里阻塞读队列，实时处理比收到报文晚一条行情 | 回测 Engine 是逐个拉取的同步循环，不改引擎就能复用；只用事件时间，不读系统时钟 |
| 不在采集器原始层上重放策略，改为比较行情覆盖率 | 采集器原始段从运行中途开始，段内没有订单簿快照；两路接收时间不同，策略的报单时刻从一开始就不同，逐笔成交比较没有意义 |
| 一致率之外还要求整行、订单表和两个哈希都相同才判 PASS | 设计的键不含时间和手续费，只比键可能漏掉这类差异 |
| 不建 ClickHouse 表 | 一致性比较只需要留档文件，没有新增迁移 |

## 自定的待决定项

- 1 小时是本次选定的实跑时长；更长时间的运行（含断线重连）可以用同一脚本加大 `--seconds` 重跑。
- 示例策略的收益（期末净值 100,698.97，手续费 210.77）只说明撮合在跑，不是研究结论，不写进简历。
- 未新增第三方依赖（WebSocket 用已有的 websockets，复用 `sources/okx/ws.py` 的 `WsSession`）。
- 没有改 README、`docs/progress.md`、`src/ticktrace/ashare/`、已有迁移文件；`.gitignore` 增加一行 `/data-*/`，用于忽略模拟盘数据目录 `data-m5/`。

## 验收命令

```bash
make check
```
实测：ruff、ruff format、mypy strict 通过；`261 passed`，总覆盖率 91.83%。

```bash
TICKTRACE_DATA=data-m5 uv run python scripts/paper_consistency.py --seconds 3600 --collector-raw <采集器原始层根目录>
```
实测输出：
```
PASS 回放一致率 1.000000（5449/5449）
实跑 3600.357 秒，报文 75821 条，事件 104042 个
result_sha256 一致: True，events_sha256 一致: True
与采集器比较：成交 {'paper': 39492, 'collector': 39492, 'both': 39492, 'only_paper': 0, 'only_collector': 0, ...}，订单簿增量 {'paper': 35667, 'collector': 35667, 'both': 35667, ...}
结果: results/m5/paper_consistency.json
```

```bash
TICKTRACE_DATA=data-m5 uv run ticktrace paper run --config config/paper_okx_mm.yaml --seconds 60
```
命令行版本：只做模拟盘、回放和逐笔比较，不写结果文件、不比较采集器。实测输出：
```
wall_seconds: 60.425  raw_lines: 759
live fills: 82 {'BOOK_CROSS': 41, 'CROSSED': 21, 'QUEUE': 2, 'TAKER': 18}  events: 1219
replay fills: 82  matched: 82  rate: 1.0
result_sha256_equal: True  events_sha256_equal: True
PASS
```

```bash
uv run pytest tests/test_bt_paper.py -q
```
实测：`10 passed`（含故意漏送报文时被检出的测试）。
