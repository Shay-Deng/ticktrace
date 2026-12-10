# M4 进度：事件驱动回测引擎与模拟撮合（G5）

分支 `claude/m4-backtest-a92088`。合并时由主线汇总进 `docs/progress.md`。

## 做了什么

| 内容 | 位置 | design |
|---|---|---|
| 事件类型与优先级、最小堆事件循环（时间只来自事件，订单延迟可配） | `src/ticktrace/backtest/events.py`、`engine.py` | §8.1 |
| `RawFeed`（原始层 `.jsonl.gz`，按 `(recv_ns, conn, 文件序号, 偏移)` 排序）、`DailyBarFeed`（CSV/JSONL）、`ClickHouseFeed` 接口 | `feeds.py` | §8.1 |
| 加密货币撮合 `Matcher`：TAKER / QUEUE / CROSSED / BOOK_CROSS，排队截断，滑点，费率，冻结与拒绝原因码 | `matcher.py` | §8.2 |
| A 股日线撮合 `DailyMatcher`：开盘/收盘撮合、涨跌停、停牌、成交量占比、T+1、佣金与印花税、滑点 | `daily.py` | §8.3 |
| 账户（现金 1e-16、持仓 1e-8，整数精确）、手续费只向上取整一次 | `account.py`、`units.py` | §8.4、§8.5 |
| 留档 `runs/{run_id}/`：manifest、events.jsonl.gz、fills.csv、orders.csv、equity.csv，`result_sha256` | `archive.py`、`runner.py` | §8.6 |
| 示例策略：加密货币买一/卖一做市（库存上限 + IOC 对冲）、A 股双均线 | `strategies/` | — |
| 命令行 `ticktrace backtest run --config <yaml>` | `backtest/cli.py`，`cli.py` 中注册一行 | — |
| 固定数据集与录制脚本 | `tests/fixtures/`、`scripts/record_okx_sample.py`、`scripts/record_ashare_sample.py` | §8.1 |
| 确定性检查、回放基准 | `scripts/bt_determinism.py`、`scripts/bench_replay.py`、`results/m4/` | §3 G5、§10 |
| CI：check job 增加 `bt_determinism.py` | `.github/workflows/ci.yml` | §3 G5 |

### 固定数据集

- `tests/fixtures/okx_btcusdt_sample.jsonl.gz`（1,444,300 字节）：2026-12-10 录制的 BTC-USDT 600 秒，原始层行格式。14,140 行：`books` 快照 1 条、增量 5,978 条，`books5` 5,373 条，`trades-all` 2,785 条，订阅确认 3 条。gzip 头 mtime 为 0。
- `tests/fixtures/ashare_daily_sample.csv`（200,371 字节）：baostock 匿名登录拉取的不复权日线，2023-01-01 至 2024-12-31，sh.600000（主板）、sz.300750（创业板）、sh.688981（科创板）、sh.600220、sh.600239（两只都有 ST 状态变化和停牌日；sh.600220 在区间内退市，只有 367 行），共 2,303 行。
- 回测配置：`tests/fixtures/bt_okx_mm.yaml`、`tests/fixtures/bt_ashare_ma.yaml`。

### 测试

- 撮合规则逐条单测：`tests/test_bt_matcher.py`（31 个）、`tests/test_bt_daily.py`（36 个）。
- 事件循环：`tests/test_bt_engine.py`。同一时刻的处理顺序、订单延迟、结束条件、净值采样，以及“运行期间不读系统时钟”：把 `time.time/time_ns/monotonic/perf_counter` 和 `datetime.now` 换成会报错的函数，完整回放固定数据集。
- Feed：`tests/test_bt_feeds.py`（排序、血缘偏移、频道和标的过滤、CSV/JSONL）。
- hypothesis 性质测试 `tests/test_bt_properties.py`：加密货币 300 个样例、A 股 200 个样例。每一步检查成交量 ≤ 委托量；买入成交价 ≤ 限价、卖出成交价 ≥ 限价；现金和持仓整数精确守恒，并与逐笔重算一致；手续费等于精确值向上取整；价格优先；时间优先；单笔逐笔成交产生的 QUEUE 成交总量 ≤ 该笔成交量；全部撤单后冻结释放；A 股另查现金非负、T+1、成交量上限、价格在整分。用 `pytest --hypothesis-show-statistics` 确认样例确实覆盖到：加密货币 TAKER 79%、CROSSED 65%、QUEUE 28%、BOOK_CROSS 12% 的样例；A 股 46% 的样例有成交，NO_VOLUME、LIMIT_UP、LIMIT_DOWN、VOLUME_LIMIT、LIMIT_NOT_REACHED、T1_LOCKED、INSUFFICIENT_POSITION、INSUFFICIENT_CASH 八种撤单原因都被触发（LOT_SIZE 等下单校验在单测中覆盖）。
- 回归哈希 `tests/test_bt_regression.py`：两个示例策略的 `result_sha256`、`events_sha256`、事件数、成交数与 `tests/fixtures/regression_hashes.json` 一致；`result_sha256` 可由留档文件独立重算；做市示例四种成交原因都出现。

## 和设计的偏离及原因（design §8 已同步修订）

| 偏离 | 原因 |
|---|---|
| 新增成交原因 `BOOK_CROSS`：订单簿推送后对手方最优价触及或穿过我方挂单价，剩余全部以限价成交 | 对手方挂单能停在我方价格上，说明我方一侧该价位的排队已被吃光或撤光，我方订单不可能还挂着；只靠逐笔成交判断会漏掉这种情况 |
| QUEUE 只看对手方主动的逐笔成交；CROSSED 不论方向 | 与 hftbacktest 一致：同价位排队只会被对手方主动成交消耗；而成交价已穿过我方价格时，无论谁主动，我方挂单都应已成交 |
| `queue_ahead` 额外加上同价位我方更早挂单的剩余量；截断时同样加上 | 我方订单不在行情订单簿里，不加的话后挂的我方订单可能排到先挂的前面，违反时间优先 |
| 主动成交吃掉的量记在 `taken` 里，直到该价位有新推送 | 我方订单不改变行情订单簿，不记录的话同一份流动性会被重复吃 |
| 新增 `OrderUpdateEvent` 和回报优先级（订单到达之后、定时器之前） | 撤单、拒绝也需要按事件通知策略并写进事件流 |
| 下单时冻结资金或持仓，不足即拒绝；A 股在撮合时检查资金，不足时减少到买得起的整手数 | 设计未规定资金检查，没有检查时账户可能透支 |
| 涨跌停比例补充 301、689 开头为 20%，创业板、科创板的 ST 仍为 20% | 设计只写了 300、688；按交易所现行规则补全 |
| 不另设 `ParquetFeed`/`JsonlFeed` 行情格式，固定数据集直接用原始层格式和 baostock 字段 CSV | 回放路径与生产的原始层完全一样，少一种格式就少一处不一致 |
| manifest 增加 `events_sha256`，留档增加 `orders.csv` | 事件流和每张订单的原因码也要能复现和审计 |
| `ClickHouseFeed` 只有接口 | 按任务约定，合并后由主线接 |

## 自定的待决定项

- 示例参数（做市：每单 0.001 BTC、库存目标 0.02 BTC、偏离上限 0.005、对冲阈值 0.003、每 500ms 重报价、订单延迟 10ms、maker 8bp、taker 10bp、滑点 1bp；均线：5/20 日、每次 15 万元、滑点 5bp）只是为了演示撮合规则，不代表任何研究结论，示例的收益数字不应写进简历。
- 写事件流让完整回放从约 3.7 万事件/秒降到约 0.9 万事件/秒（见下方基准），主要开销是把订单簿增量逐档序列化成 JSON。需要高速回放时可以用 `--no-events`；是否要优化事件流格式留待决定。
- A 股不模拟过户费、科创板 200 股起买、新股上市初期无涨跌停、退市整理期等规则。
- `bt_determinism.py` 每次运行都会重写 `results/m4/determinism.json`（含生成时间），CI 中会产生未提交的改动，不影响检查结果。

## 验收命令与实测输出（2026-12-10，Apple M5 Pro，CPython 3.12.16）

```bash
make check
```
实测：ruff、ruff format、mypy strict 全部通过；`148 passed, 1 deselected`，总覆盖率 97.34%。

```bash
uv run python scripts/bt_determinism.py
```
实测（结果文件 `results/m4/determinism.json`，git 提交 80b57e7，工作区干净）：
```
PASS okx_mm: result_sha256=df98be56db97562e34c6257660dfb5aac37fd0e2a9f63c1cfb39aa72798c591f events=12883 fills=722
PASS ashare_ma: result_sha256=122eebccc98fcfe8a14229037e8d0bdc0e4462507de26def7cf6e1f59fe4d5c4 events=2547 fills=120
PASS
```
两次运行分别在独立子进程中执行，`PYTHONHASHSEED` 分别为 1 和 2；比较 `result_sha256`、`events_sha256`、fills/equity/orders/events 四个文件的字节，并与回归基线比对，全部一致。

```bash
uv run ticktrace backtest run --config tests/fixtures/bt_okx_mm.yaml
```
实测：事件 12,883 个（book 5,979、trade 2,785、order 1,689、timer 1,199、fill 722、update 509）；成交 722 笔：BOOK_CROSS 353、CROSSED 196、TAKER 101、QUEUE 72；订单 1,191 张：成交 681、撤单 497（USER_CANCEL）、IOC 剩余撤单 12、未终结 1；守恒校验 `conserved: True`。

```bash
uv run ticktrace backtest run --config tests/fixtures/bt_ashare_ma.yaml
```
实测：事件 2,547 个（bar 2,303、order 122、fill 120、update 2）；成交 120 笔，全部 BAR_OPEN；2 张订单因涨停撤单（LIMIT_UP，均为 ST 股 sh.600239）；`conserved: True`。

```bash
uv run python scripts/bench_replay.py --repeat 5
```
实测（结果文件 `results/m4/bench_replay.json`，git 提交 8d9836e，工作区干净；预热 1 次后重复 5 次）：

| 口径 | 事件数 | 中位数（事件/秒） | 最小 | 最大 |
|---|---:|---:|---:|---:|
| `feed_only`：只读取解析原始层（事件数为行情事件数） | 8,764 | 33,520 | 32,828 | 34,308 |
| `engine`：完整回放（解析 + 订单簿 + 撮合 + 做市策略），不写事件流 | 12,883 | 37,375 | 36,370 | 38,126 |
| `engine_with_events`：同上并写 events.jsonl.gz | 12,883 | 8,760 | 8,516 | 8,894 |
| `ashare_engine`：A 股双均线完整回放 | 2,547 | 158,192 | 134,595 | 160,234 |

说明：`engine` 的事件数包含订单、回报、定时器等内部事件，所以按事件数计的速度高于 `feed_only`；两者都受 `parse.py` 中 `Decimal` 解析的限制（性能剖析中解析约占完整回放耗时的一半）。
