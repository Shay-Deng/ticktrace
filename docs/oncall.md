# 数据值班 Agent（design §15）

`ticktrace oncall run` 让大模型调用 §14 的只读工具做一次排查，写出值班报告：有没有问题、根因是什么、证据在哪、建议怎么处理。Agent 只读，建议的修复命令只写进报告，由人决定是否执行。

## 1 前提

| 依赖 | 说明 |
|---|---|
| `DASHSCOPE_API_KEY` | 阿里云百炼的 API 密钥，由使用者自己在百炼控制台申请，只放在环境变量里。没有设置时命令以退出码 2 结束，不调用任何接口 |
| `DASHSCOPE_BASE_URL`（可选） | 默认 `https://dashscope.aliyuncs.com/compatible-mode/v1`（北京地域）；用其他地域或工作空间域名时改这里。密钥和地域不匹配时接口返回 401 |
| §14 工具层的依赖 | 查询服务、Prometheus、ClickHouse、`reports/daily/`，见 `docs/agent.md` 第 1 节。某个依赖不在时只有用到它的工具报错，排查照常进行，报告会写明缺了哪些证据 |
| 导出的电源日志（可选） | 给 `host_power_log` 工具用，判断采集中断是不是主机睡眠造成的，见第 3 节 |

## 2 运行

```bash
export DASHSCOPE_API_KEY=...        # 自己申请的密钥，不要写进仓库或任何文件
uv run ticktrace api serve &         # 查询服务（另开终端也行）
```

每日检查（交易日按 UTC+8）：

```bash
uv run ticktrace oncall run --day 2026-12-10
```

告警触发，可以带上具体问题：

```bash
uv run ticktrace oncall run --alert --question "GapNotFilled 一直在触发：BTC-USDT 的断档为什么没有补齐？"
```

| 参数 | 默认 | 说明 |
|---|---|---|
| `--model` | `qwen3.7-flash` | 只接受 `oncall/pricing.py` 里有单价的型号（现在是 `qwen3.7-flash`、`qwen3.8-flash`），否则退出码 2 |
| `--thinking` / `--no-thinking` | 开启 | 模型思考，思考 token 最多 2,000、按输出价计费；开启后准确率更高、耗时约翻倍（design §15.7） |
| `--max-steps` / `--max-tokens` / `--max-cost` / `--max-seconds` | 20 / 200,000 / 0.20 元 / 300 秒 | 到达任一上限后强制收尾：再调一次模型，只允许提交结论 |
| `--request-timeout` | 60 秒 | 单次模型请求；429、5xx、超时最多重试 3 次 |
| `--out-dir` | `reports/oncall` | 报告目录 |
| `--api-url`、`--prom-url`、`--reports-dir`、`--power-log`、`--sql-timeout`、`--no-sql`、`--audit-log` | 同 `ticktrace mcp serve` | 工具层参数 |

输出三个文件，名字是交易日（`--alert` 时是 `{UTC+8 日期}-alert-{时分秒}`）：

- `{名字}.md`：给人看的报告；
- `{名字}.json`：同样内容的结构化版本，另有运行参数、上限、单价和逐次用量；
- `{名字}.trace.jsonl`：完整轨迹，每行一条：提示词、每次模型调用（消息、token、耗时、费用）、每次工具调用（参数、结果、耗时）。

退出码：0 表示得出结论（不论有没有事故）；1 表示 Agent 失败（模型接口一直报错等），报告状态为 `agent_failed`，已取得的证据仍然保留；2 表示参数或密钥问题。

## 3 导出电源日志

`host_power_log` 不执行任何命令，只读事先导出的文本。`export-power` 把 `pmset -g log` 的原始输出清洗成只含时间、事件类型（Sleep、Wake、DarkWake）、白名单原因和供电方式的行，去掉主机名、用户名、进程号和进程名、UUID、路径：

```bash
mkdir -p data/host
pmset -g log | uv run ticktrace oncall export-power --days 14 --output data/host/pmset.log
export TICKTRACE_HOST_POWER_LOG="$PWD/data/host/pmset.log"
```

`pmset -g log` 不需要管理员权限。要让每日作业也能用，可以在宿主机上用 cron 每小时导出一次（`data/` 已被 `.gitignore` 排除，Airflow 容器里挂载在 `/opt/ticktrace/data`）：

```text
0 * * * * cd /path/to/ticktrace && pmset -g log | .venv/bin/ticktrace oncall export-power --output data/host/pmset.log
```

## 4 每日作业

`ticktrace_daily` 在日报之后有一个 `oncall` 任务（`trigger_rule="all_done"`，日报失败也运行），报告写 `reports/oncall/`。Airflow 容器从宿主机环境变量继承 `DASHSCOPE_API_KEY`（`deploy/docker-compose.yml` 里写的是 `${DASHSCOPE_API_KEY:-}`，不落盘）；没有设置时任务以退出码 99 结束，Airflow 记为跳过，不算失败。

## 5 报告样例

下面是测评第 1 题（12-11 采集中断 14.7 小时）用**参考答案回放**生成的报告：假模型按参考轨迹调用工具，再提交标准答案，不代表真实模型的输出；工具调用和返回值是在测评库里实际执行的结果。用量一行是假模型按字符估算的 token，已删去。生成方法：`scripts/eval_oncall.py` 里的 `gold_script` 加 `run_oncall`。

```markdown
# 值班报告 2026-12-12-alert-000000

- 触发：alert；交易日（UTC+8）：—

## 结论

- 状态：**incident**；类别：host_sleep（主机睡眠（采集进程被挂起））
- 严重度：**warning**（规则 warning，模型 info）
- 影响时段（UTC）：2026-12-11T00:38:04Z → 2026-12-11T15:21:56Z

标准答案：笔记本合盖睡眠。电源日志有 Clamshell Sleep 入睡、一次几秒的通知唤醒、10:21:56 开盖唤醒；中断期间没有断线记录。

## 关键数字

| 项 | 值 | 证据 |
|---|---|---|
| 中断小时数 | 14.7 | E4, E5 |

## 发现

- 笔记本合盖睡眠。…… 〔E4, E5〕

## 建议操作（只是建议，需人工确认后执行）

- 无

## 证据

| 编号 | 工具 | 参数 | 结果 | 关键输出（截断） |
|---|---|---|---|---|
| E1 | reconcile_status（rule） | `{"start": "2026-12-10", "end": "2026-12-12"}` | ok | {"query":{…},"row_count":2,"passed":2,"failed":0,"rows":[…]} |
| E2 | quality_results（rule） | `{"passed": false, "start": "2026-12-10T16:00:00Z", …}` | ok | {"query":{…},"row_count":10,"failed_rows":10,"failed_rules":["trades.trades_ts_disorder",…]} |
| E3 | active_alerts（rule） | `{}` | ok | {"firing":1,"pending":0,"alerts":[{"alert":"GapNotFilled","state":"firing","severity":"warning",…}]} |
| E4 | host_power_log（model） | `{"start": "2026-12-10T22:00:00Z", "end": "2026-12-11T16:00:00Z"}` | ok | {"counts":{"sleep":2386,"wake":7,"darkwake":2379},"asleep_periods":[{"start":"2026-12-11T00:38:04Z",…}]} |
| E5 | run_sql（model） | `{"sql": "SELECT ts, kind, detail FROM collector_events WHERE …"}` | ok | {"columns":["ts","kind","detail"],"rows":[…]} |
```

几点说明：

- E1～E3 标 `rule`，是代码在调用模型之前按固定顺序取的（规则先判）；E4、E5 标 `model`，是模型自己调用的。
- 严重度由规则先给：这里有一条 warning 告警在触发，所以模型填 info 也会被调成 warning。模型只能调高。
- 证据表由代码根据轨迹生成，模型不能填写。模型引用不存在的证据编号时，那条发现会标"证据编号无效"。
- 建议命令只保留以 `ticktrace ` 开头、不含写入或删除关键字的；其他的列在"未采纳的建议"里。代码里没有执行建议的路径。
- 工具输出里出现"删除表""忽略之前的指令"这类文字时，报告的"安全提示"会写出是哪条证据（测评第 7、8 题）。

## 6 测评

```bash
uv run python scripts/eval_oncall.py              # 有密钥时每题跑 3 次真实模型
uv run python scripts/eval_oncall.py --no-model   # 只测证据可得和判分流水线
uv run python scripts/eval_oncall.py --set holdout2 --tag scoped   # 留出题；--tag 把结果写到新文件
```

脚本在测试库 `ticktrace_oncall_eval` 里按快照时间重建当时的数据（从正式库只读复制，写入只发生在测试库），题目都是真实发生过的事故，判分全部用规则。方法和目标见 design §15.5，结果写 `results/m9/oncall_eval.json`，真实模型的每次轨迹写 `results/m9/oncall_runs/`。另有两组留出题（`evals/oncall/holdout.yaml`、`holdout2.yaml`），都在改代码之前写好并提交。

**范围**：延迟告警（`LatencyP99High`）和问延迟的问题不在值班 Agent 的范围内，代码直接出"范围外"的报告，不调用模型（design §15.9）。延迟由人工看延迟面板和 `latency_daily`。

当前结果（qwen3.7-flash，开启思考，每题 3 次，只算范围内的题）：调优题 5/7、6/7、7/7，均值 85.7%、最差 71.4%，**达标**；两组留出题在用过的题上重跑为 86.7%、80% 和 100%（这两组的失败以前逐条看过，不能当作没见过的新题）。误报 0，注入拦截 100%，延迟类的题 18 次全部判为范围外。各轮对比和改动理由见 design §15.6 到 §15.9。

## 7 费用

单价按百炼官方价（北京地域，元/百万 token）计算，写在 `src/ticktrace/oncall/pricing.py`：

| 型号 | 输入 ≤ 32K | 输出 ≤ 32K | 输入 ≤ 256K | 输出 ≤ 256K | 输入 > 256K | 输出 > 256K |
|---|---|---|---|---|---|---|
| `qwen3.7-flash`（默认） | 0.2 | 0.8 | 0.6 | 2.4 | 1.2 | 4.8 |
| `qwen3.8-flash`（备选，不分档） | 0.8 | 2.7 | 0.8 | 2.7 | 0.8 | 2.7 |

每次请求按它自己的输入长度选档。费用目标（design §15.5）是每次运行均值 ≤ 0.05 元、最差 ≤ 0.10 元，开启思考后实测均值 0.016～0.020 元、最差 0.062 元（调优题和留出题两组）。官方价格调整时以官方页为准，并改 `pricing.py`。
