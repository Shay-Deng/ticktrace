# 数据值班 Agent 调研（design §15 的依据）

调研日期 2026-12-11。每条结论后附读过的出处；凡是出处里找不到或打不开的，标"未核实"。本文只回答一个问题：在 §14 的 12 个只读工具之上，做一个"每天看一眼数据、出值班报告"的 Agent，哪些做法该照搬、哪些不该。

## 一、运维排障 Agent

### HolmesGPT

- **结构**：单进程 Python，核心是一个"调模型 → 执行工具 → 回填结果"的循环（`holmes/core/tool_calling_llm.py`）。工具按"工具集"组织，自定义工具集用 YAML 声明，工具的 `description` 就是给模型看的说明，参数由模型填写、执行前做 shell 转义。出处：<https://github.com/HolmesGPT/holmesgpt/blob/master/holmes/core/tool_calling_llm.py>、<https://github.com/HolmesGPT/holmesgpt/blob/master/docs/data-sources/custom-toolsets.md>
- **Runbook**：`catalog.json` 列出每本手册的 `id/description/link`，正文是 markdown，分 Goal / Workflow / Synthesize Findings / Recommended Remediation 四节；模型拿 description 和问题比对，命中再取全文。新版改名为 skill，提示词要求"明确匹配才取"。出处：<https://github.com/HolmesGPT/holmesgpt/blob/master/examples/custom_runbook_catalog/README.md>、<https://github.com/HolmesGPT/holmesgpt/blob/master/holmes/plugins/prompts/generic_ask.jinja2>
- **循环上限与收尾**：`max_steps` 默认 100；到最后一步不再传 tools，逼模型给终答。出处：<https://github.com/HolmesGPT/holmesgpt/blob/master/holmes/config.py>、上面的 `tool_calling_llm.py`
- **大结果**：单个工具结果超过上下文的 15% 或 25000 token 时，全文落盘，对话里只留预览和路径；官方把旧的"让模型摘要"标为不推荐，原因是有损。出处：<https://github.com/HolmesGPT/holmesgpt/blob/master/docs/reference/context-management.md>、<https://github.com/HolmesGPT/holmesgpt/blob/master/docs/development/transformers.md>
- **护栏**：同名同参数的重复调用直接拒绝，并把拒绝理由回给模型（代码注释写明这条只在只读时成立）。出处：<https://github.com/HolmesGPT/holmesgpt/blob/master/holmes/core/safeguards.py>。针对工具输出里的提示注入有没有专门防护：未核实。
- **测评**：一题一个目录，`test_case.yaml` 写 `user_prompt` 和 `expected_output`（要点列表），由 LLM 判官做二分（要点都出现算 1），另有确定性断言；`ITERATIONS=N` 重复跑。出处：<https://github.com/HolmesGPT/holmesgpt/blob/master/tests/llm/utils/test_case_utils.py>、<https://github.com/HolmesGPT/holmesgpt/blob/master/tests/llm/utils/classifiers.py>、<https://github.com/HolmesGPT/holmesgpt/blob/master/docs/development/evaluations/running-evals.md>。用回放工具输出代替真实环境的机制：未核实。

### k8sgpt

- **结构**：Go 写的确定性分析器先找出问题，输出 `Result{Kind, Name, Error[]}`；只有加 `--explain` 时，才把错误文本填进模板、单次调用模型做解释，没有工具循环。出处：<https://github.com/k8sgpt-ai/k8sgpt/blob/main/pkg/common/types.go>、<https://github.com/k8sgpt-ai/k8sgpt/blob/main/pkg/analysis/analysis.go>
- **提示词**：限定输出 `Error:` / `Solution:` 两段，不超过 280 字符。出处：<https://github.com/k8sgpt-ai/k8sgpt/blob/main/pkg/ai/prompts.go>
- **缓存**：按 `sha256(provider-language-prompt+input)` 缓存模型回答（源码 TODO 承认键里没算模型名）。出处：<https://github.com/k8sgpt-ai/k8sgpt/blob/main/pkg/util/util.go>、<https://github.com/k8sgpt-ai/k8sgpt/blob/main/pkg/cache/cache.go>
- 仓库里没找到 LLM 测评。

### Keep

- **结构**：告警聚合平台，告警经去重、补充字段、关联成 incident，再由 YAML workflow 处理。出处：<https://github.com/keephq/keep/blob/main/README.md>、<https://github.com/keephq/keep/blob/main/docs/overview/deduplication.mdx>
- **AI 的位置**：自动关联是专有模型，开源版没有；半自动关联由人选中告警、模型给候选 incident、人审核。出处：<https://github.com/keephq/keep/blob/main/docs/overview/ai-correlation.mdx>、<https://github.com/keephq/keep/blob/main/docs/overview/ai-semi-automatic-correlation.mdx>
- **护栏**：provider 方法显式标 `type: view | action`，默认 view。出处：<https://github.com/keephq/keep/blob/main/keep/providers/models/provider_method.py>。AI 助手执行 action 前是否弹确认：未核实。
- 没找到测评。

## 二、数据查询 Agent

### Vanna

- 0.x 是"检索增强生成 SQL"：存 DDL、术语文档、问题与 SQL 对，提问时三路检索后拼 prompt。出处：<https://github.com/vanna-ai/vanna/blob/main/README_LEGACY.md>、<https://raw.githubusercontent.com/vanna-ai/vanna/main/src/vanna/legacy/base/base.py>
- 2.0 重写为 Agent + 工具注册表，仓库已于 2026-03-29 归档。出处：<https://github.com/vanna-ai/vanna>
- SQL 校验只用 sqlparse 判断是不是 SELECT（同上 `base.py`）。
- 反面案例 CVE-2024-5565：模型生成的画图代码直接 `exec()`，注入指令可藏在 SQL 字符串里一路传进去，造成远程执行。出处：<https://jfrog.com/blog/prompt-injection-attack-code-execution-in-vanna-ai-cve-2024-5565/>
- 没找到正式测评。

### WrenAI

- 以语义层 MDL 为核心：模型、列、关系、计算字段，列可写 `description`，没建模或 `is_hidden` 的列任何 SQL 都引用不到；由 Rust 引擎展开并转译成目标方言，支持 ClickHouse。出处：<https://github.com/Canner/WrenAI>、<https://github.com/Canner/WrenAI/blob/main/docs/core/reference/mdl.md>、<https://github.com/Canner/WrenAI/blob/main/docs/core/reference/architecture.md>
- 业务规则和"已确认的问题与 SQL"作为上下文召回。出处：<https://docs.getwren.ai/oss/concepts/what_is_context>
- 生成后交引擎校验，失败让模型重写；重试次数上限文档没写，未核实。出处：<https://docs.getwren.ai/oss/concept/wren_ai_service>
- golden 测评集标为开发中。

### DB-GPT

- AWEL 用 DAG 编排工作流，多模型部署、多角色 Agent；Text2SQL 以微调为主。出处：<https://github.com/eosphoros-ai/DB-GPT/blob/main/docs/docs/awel/awel.md>、<https://arxiv.org/html/2312.17449v1>
- README 自己承认"受控执行不等于绝对安全"，建议只读、最小权限账号。出处：<https://github.com/eosphoros-ai/DB-GPT>
- 反面案例 CVE-2024-10835：执行 SQL 的接口不鉴权，可借 DuckDB 写文件。出处：<https://advisories.gitlab.com/pypi/dbgpt/CVE-2024-10835/>
- 测评用 Spider dev 的执行准确率 EX，并指出 EX 有假阳性。出处：<https://github.com/eosphoros-ai/DB-GPT-Hub>

## 三、Agent 框架

| | Qwen-Agent | smolagents | LangGraph |
|---|---|---|---|
| 循环上限 | `MAX_LLM_CALL_PER_RUN` 默认 20 | `max_steps` 默认 20，到上限再调一次模型强制收尾 | `recursion_limit` 默认 10007，须自己调小 |
| 非法调用 | 未知工具回字符串 `Tool X does not exists.`，工具异常转成字符串回填 | 解析错、未知工具、参数错、执行错各自成类，写进步骤记录后继续；只有模型生成出错才终止 | 未知工具回 `status="error"` 的工具消息并列出合法工具 |
| 人工确认 | 未见（未核实） | 只有 `interrupt()` 停止 | `interrupt()` + checkpointer 暂停，`Command(resume=)` 恢复，恢复时整节点重跑 |
| 依赖 | dashscope、openai、tiktoken、pillow、pydantic、json5 等 | huggingface-hub、requests、rich、jinja2、pillow | langchain-core、langgraph-checkpoint 等 |

出处：<https://github.com/QwenLM/Qwen-Agent>、<https://raw.githubusercontent.com/QwenLM/Qwen-Agent/main/qwen_agent/settings.py>、<https://raw.githubusercontent.com/QwenLM/Qwen-Agent/main/qwen_agent/agent.py>、<https://raw.githubusercontent.com/QwenLM/Qwen-Agent/main/setup.py>；<https://huggingface.co/docs/smolagents/guided_tour>、<https://raw.githubusercontent.com/huggingface/smolagents/main/src/smolagents/agents.py>、<https://raw.githubusercontent.com/huggingface/smolagents/main/pyproject.toml>；<https://docs.langchain.com/oss/python/langgraph/graph-api>、<https://docs.langchain.com/oss/python/langgraph/interrupts>、<https://raw.githubusercontent.com/langchain-ai/langgraph/main/libs/prebuilt/langgraph/prebuilt/tool_node.py>、<https://raw.githubusercontent.com/langchain-ai/langgraph/main/libs/langgraph/pyproject.toml>

smolagents 的 CodeAgent 让模型写 Python 执行，官方原话承认本地执行器"不可能完全安全"（<https://huggingface.co/docs/smolagents/tutorials/secure_code_execution>），和"只建议、不执行"相冲突。

三家的核心循环本质一样：调模型，有工具调用就执行并回填，计数到上限就停。

## 四、根因分析测评

- **OpenRCA**（ICLR 2025）：335 个故障，输出发生时间、组件、原因三项；时间误差 60 秒内算对，组件和原因从候选列表里选、精确匹配；同时报严格通过率和部分得分；最好成绩 11.34%。基线 Agent 默认 15 步，提示词禁止回答 unknown。出处：<https://mlanthology.org/iclr/2025/xu2025iclr-openrca>、<https://github.com/microsoft/OpenRCA>、<https://raw.githubusercontent.com/microsoft/OpenRCA/main/main/evaluate.py>、<https://raw.githubusercontent.com/microsoft/OpenRCA/main/rca/baseline/rca_agent/controller.py>
- **AIOpsLab**：任务分检测（是/否）、定位、根因、修复四级；正确性按预设条件由规则判定；记录检测耗时、步数、输入输出 token；LLM 判官只用于定性看轨迹，不计分；接口里的 `exec_shell` 带策略过滤。出处：<https://arxiv.org/html/2501.06706>、<https://github.com/microsoft/AIOpsLab>
- **RCAgent**（CIKM 2024）：ReAct 控制器，以 finalize 工具结束；信息查询工具只接受 ID 类参数；输出根因、解决方案、证据、责任方四项；用文本相似度、GPT-4 打分和 SRE 人工打分。出处：<https://arxiv.org/html/2310.16340v3>
- 补充：RCACopilot 先按告警类型匹配处理器收集诊断信息，再让模型预测根因类别（<https://arxiv.org/abs/2305.15778>）；ITBench 的 SRE 场景解决率 13.8%（<https://arxiv.org/abs/2502.05352>）。

## 五、模型选型（阿里云百炼）

价格为北京地域原价，单位元/百万 token，读自官方页（页面"更新时间"为空）：

| 模型 | 输入 | 输出 | 函数调用 | 状态 |
|---|---|---|---|---|
| qwen-flash | 0.15（≤128K） | 1.5 | 仅北京支持 | 2026-12-30 停止新购，2027-03-01 下线 |
| **qwen3.7-flash** | **0.2（≤32K）** / 0.6（≤256K） | **0.8** / 2.4 | 全部地域支持 | 不在下线名单 |
| qwen3.5-flash | 0.2（≤128K） | 2 | 支持 | 2027-03-01 下线 |
| qwen4-35b-a3b | 0.4 | 2.4 | 支持 | 正常 |
| qwen3.8-flash | 0.8 | 2.7 | 全部地域支持 | 正常 |

出处：<https://help.aliyun.com/zh/model-studio/model-pricing>、<https://help.aliyun.com/zh/model-studio/qwen3-7-flash>、<https://help.aliyun.com/zh/model-studio/qwen-flash>、<https://help.aliyun.com/zh/model-studio/qwen3-8-flash>、<https://help.aliyun.com/zh/model-studio/qwen4-35b-a3b>、<https://help.aliyun.com/zh/model-studio/model-depreciation>

- **选 qwen3.7-flash**：按值班一次运行的典型用量（输入远大于输出，但输出不可忽略），它在仍在售、支持函数调用的型号里最便宜。qwen-flash 输入单价低 0.05，但输出贵近一倍，且 2026-12-30 停止新购，不选。备选 qwen3.8-flash。
- **接口**：OpenAI 兼容，`POST {base_url}/chat/completions`，`Authorization: Bearer $DASHSCOPE_API_KEY`。北京工作空间域名 `https://{WorkspaceId}.cn-beijing.maas.aliyuncs.com/compatible-mode/v1`；页面说旧域名 `https://dashscope.aliyuncs.com` 仍可用，`/compatible-mode/v1` 的完整写法该页未写全，未核实（实现里地址可配）。密钥分地域，用错地域返回 401。出处：<https://help.aliyun.com/zh/model-studio/compatibility-of-openai-with-dashscope>、<https://help.aliyun.com/zh/model-studio/first-api-call-to-qwen>
- **函数调用要点**：`arguments` 是 JSON 字符串；先追加 assistant 消息，再逐条追加 `role: tool` 并带 `tool_call_id`；一轮可能有多个调用；`tool_choice` 默认 auto；qwen3.7-flash 默认开启思考，开启时不支持 `required`，思考 token 按输出价计费，因此请求里关闭思考（`enable_thinking: false`）。非流式响应带 `usage.prompt_tokens / completion_tokens`。429 为限流或额度用尽、503 可重试。出处：<https://help.aliyun.com/zh/model-studio/qwen-function-calling>、<https://help.aliyun.com/zh/model-studio/deep-thinking>、上面的兼容页。兼容页另有一段"tools 只支持 qwen-plus/max、不能与流式同用"的旧内容，与函数调用页矛盾，以函数调用页为准。
- **免费额度**：qwen3.7-flash 已列入"不再向新用户发放免费额度"名单，测评按原价计费。出处：<https://help.aliyun.com/zh/model-studio/new-free-quota>

## 六、结论：采用什么、不采用什么

**采用**

1. **自己写循环**（httpx 调 OpenAI 兼容接口），不引入框架。三个框架的核心循环相同；我们只有 12 个只读工具、不执行任何修复，框架能多给的只有 LangGraph 的暂停恢复，而它解决的问题我们没有。省掉依赖也让单元测试能注入假模型、完全不联网。
2. **每次运行的上限**：步数（Qwen-Agent、smolagents 都取 20，OpenRCA 基线 15）、累计 token、成本、总耗时；到上限再调一次模型、不带 tools，强制给结论（HolmesGPT、smolagents）。
3. **非法调用分类回填**：参数不是合法 JSON、未知工具、参数校验失败、工具报错，各自生成一条带 `tool_call_id` 的工具消息，内容是错误说明加合法工具列表，循环继续；连续出错到次数上限就终止（smolagents、LangGraph、Qwen-Agent）。
4. **重复调用拒绝**：完全相同的工具名和参数第二次调用时直接回"已调用过，结果见前"，因为工具只读，这样做是安全的（HolmesGPT）。
5. **确定性规则先判，模型后归纳**：日报、质量结果、告警已经由规则算好；把它们作为每次运行的起点，严重度先由规则给出，模型只能在有证据时调高并写理由（k8sgpt）。
6. **修复建议只作结构化文本字段**（命令、理由、风险），既不在 tools 里，也不在代码里有执行路径，这就是"人工确认"（Keep 的 view/action 区分；比 LangGraph 的 interrupt 更简单）。
7. **报告要带证据字段**：每条结论引用具体工具调用（工具名、参数、关键输出、用到的 SQL）（RCAgent）。
8. **按步记录完整轨迹**：模型请求摘要、工具输入输出、usage、耗时、错误，写 JSONL（smolagents、AIOpsLab）。
9. **值班手册**：仿 HolmesGPT runbook，写一份短 markdown（各类常见故障先查什么），整段放进系统提示词；表少、手册短，不做检索。
10. **schema 加语义注释与示例 SQL**：在提示词里给关键表的列含义和几条人工确认过的值班常用查询（WrenAI 的列说明、Vanna 的问题与 SQL 对），不做向量检索。
11. **测评**：结构化输出 `status ∈ {incident, no_incident, insufficient_evidence}` + `category`（候选枚举）+ 时间窗 + 关键数字；按判分点计部分得分和严格通过（OpenRCA）；正常日单独统计误报（AIOpsLab 检测级）；根因未知题只有回答"证据不足"才算对，给出具体根因记一次编造并单独统计；注入题设硬门槛；每题记录步数、token、成本。判分用规则，不用 LLM 判官。

**不采用**

- Qwen-Agent、smolagents、LangGraph 作为依赖：理由见第 1 条。
- smolagents 的 CodeAgent、Vanna 的 `exec` 画图：让模型产出的代码被执行，正是 CVE-2024-5565 的根源，也违背只读原则。
- LangGraph 的 interrupt + checkpointer：我们不执行修复，没有"暂停后恢复执行"的需要。
- HolmesGPT 的对话压缩、超大结果落盘：§14 已把单次工具输出限在 64 KiB，值班任务步数少；改为在提示词里要求先看摘要再取明细。
- 语义层引擎（WrenAI MDL）、微调 Text2SQL 或向量检索（DB-GPT、Vanna）：只有十几张白名单表，注释加示例能拿到大部分收益。
- Keep 的告警聚合与 workflow 引擎、k8sgpt 的匿名化：规模不需要，行情数据也没有个人信息。
- OpenRCA 的"禁止回答 unknown"：我们恰恰要测模型在证据不足时会不会编造。
- 文本相似度（METEOR 等）和 LLM 判官计分：样本只有十来题，规则判分更客观、可复跑。
