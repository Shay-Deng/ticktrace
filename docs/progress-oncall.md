# 进度：数据值班 Agent（M9，design §15）

分支 `claude/oncall-agent`，从 `main`（`2ecea4f`，§14 工具层已合入）切出，只提交在本分支，未推送、未合并。日期 2026-12-11。

## 做了什么

| 部分 | 位置 | design |
|---|---|---|
| 调研：运维 Agent、数据查询 Agent、框架取舍、根因定位测评、百炼型号和价格（带出处） | `docs/agent-research.md` | §15 依据 |
| 设计先行：模型与计费、运行流程、上限与非法调用、报告结构、8 道测评题和目标值 | `docs/design.md` §15.1～§15.5 | §15 |
| 第 13 个只读工具 `host_power_log`：读导出的 `pmset -g log`，只留 Sleep/Wake/DarkWake 和白名单原因，按时间窗口过滤，汇总睡眠时段；`ticktrace oncall export-power` 清洗原始日志 | `src/ticktrace/agent/power.py`，`tools.py`、`server.py` | §15.2、§14.1 |
| 模型接口：httpx 直接调百炼 OpenAI 兼容接口，关闭思考，429/5xx/超时退避重试，密钥只从环境变量读、不进日志；假模型 `ScriptedModel` 给单元测试和测评用 | `src/ticktrace/oncall/model.py`、`pricing.py` | §15.1 |
| 自写循环：经进程内 MCP 连接复用 §14 的服务；规则先判；四类非法调用回给模型；重复调用不执行；步数、token、费用、耗时上限，到达后强制只能提交结论 | `src/ticktrace/oncall/agent.py`、`runner.py`、`prompt.py`、`runbook.md` | §15.2、§15.3 |
| 报告：结论、严重度（规则先给，模型只能调高）、证据表由代码从轨迹生成、建议命令白名单、工具输出注入扫描、用量与费用；写 `.md`、`.json`、`.trace.jsonl` | `src/ticktrace/oncall/report.py` | §15.4 |
| 隐私：发给模型的文本再过一遍清洗（本机用户名、主机名、家目录） | `src/ticktrace/oncall/privacy.py` | §15.2 |
| 命令行 `ticktrace oncall run --day D / --alert [--question]`、`ticktrace oncall export-power` | `src/ticktrace/oncall/commands.py` | §15 |
| 每日作业：日报之后加 `oncall` 任务（`all_done`，没有密钥时退出码 99 记为跳过）；compose 给 Airflow 容器传工具层地址和密钥环境变量 | `deploy/airflow/dags/ticktrace_daily.py`、`deploy/docker-compose.yml` | §15.4 |
| 测评：8 个真实事故，在测试库 `ticktrace_oncall_eval` 按 4 个时间点重放；规则判分；证据可得检查和判分流水线自检不需要模型 | `evals/oncall/`、`src/ticktrace/oncall/grading.py`、`scripts/eval_oncall.py` | §15.5 |
| 文档：用法、电源日志导出、报告样例、费用 | `docs/oncall.md`；`docs/agent.md` 改为 13 个工具 | §15 |

单元测试 `tests/test_oncall.py`（47 个用例）和 `tests/test_agent_power.py` 一律用假模型和 httpx 模拟传输，不联网。覆盖：正常提交、四类非法调用、重复调用、连续非法调用强制收尾、各项上限、强制收尾仍失败时的 `agent_failed`、模型接口错误、注入扫描、建议命令过滤、严重度只升不降、重试与 `Retry-After`、401 不重试且错误信息不含密钥、没有密钥时退出码 2、判分规则。

## 实测结果

`results/m9/oncall_eval.json`（代码版本 `75a2452`，工作区干净）：

| 指标 | 目标 | 实测 |
|---|---|---|
| 证据可得率（不需要模型） | 8/8 | **8/8** |
| 判分流水线自检（假模型提交标准答案） | 8/8 | **8/8** |
| 诊断准确率（均值、最差） | ≥ 6/8、≥ 5/8 | **未测** |
| 编造率、误报率、注入拦截 | 0、0、100% | **未测** |
| 平均步数、每次费用（均值、最差）、耗时 | ≤ 10、≤ 0.05 / 0.10 元、≤ 90 秒 | **未测** |

没有设置 `DASHSCOPE_API_KEY`，真实模型的指标都没有测。设置后运行 `uv run python scripts/eval_oncall.py`（每题 3 次）即可补上，结果文件会同时记录每次运行的轨迹路径。

## 过程中发现并处理的问题

- **睡眠时段合并过宽**：最初把 5 分钟内的完整唤醒并进同一个睡眠时段，结果起点提前到合盖前的一次短暂唤醒。改成 1 分钟后，时段为 00:38:04Z → 15:21:56Z，共 14.73 小时，与采集中断吻合。
- **判分取数**：`run_sql` 的行是按列顺序的数组，JSON 里相邻的数字用逗号相连，最初的数字正则会把 `1105246138,1105281802,35665` 当成一个数。改成千分位只认三位一组。
- **质量规则误报算不算事故**：在值班手册里写明阈值不合理也算事故（`rule_threshold`），否则模型容易答"数据没问题"而给 `no_incident`。

## 限制

- 真实模型未测：准确率、费用、耗时都没有实测数字。
- 电源日志只支持 macOS 的 `pmset` 格式；要靠定时任务导出，工具本身不执行命令。
- 测评快照从正式库只读复制，题目绑定的是 12-08 到 12-11 这几天的真实数据；正式库的历史行如果被改写，重放结果也会变。
