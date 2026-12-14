# 企业级 Agent 工程 · 现状审查与补齐方案

> 审查日期：2026-12-07
> 范围：`personal-ai-engineering` 全仓库，聚焦四个 Agent 相关工程
> 问题：距离「完整、企业级、可观测可评测」还差多少？怎么补？
> 定位澄清（同日）：Java 类工程 = 原理速成载体；driven-dev = 公司技术栈样本；企业级产品 = 待建 Python 主线。**第 4、5 节据此修订。**

---

## 0. 一句话结论

**你不是缺项目，你是缺「闭环」——更准确地说，缺的是唯一一条产品级主线。**

四个 Agent 工程加起来覆盖了大约 **30% 的企业级验收点**，而且覆盖的这 30% 几乎全是「有代码、没闭环」——评测靠关键词包含，记忆靠 SQL LIKE，追踪是本地 JSONL，提示词改一版上一版就找不回来了。零件摊了一地，但没有一辆能上路的车。

更麻烦的是**分裂**：runtime 在 harness-java，平台在 driven-dev，多智能体在 alibaba，本地模型目录是空的。三套系统各说各话，数据契约不统一，任何一处改动都无法证明「变好了」。

---

## 1. 四个工程的真实定位

| 工程 | 自我定位 | 实际状态 | 企业级角色 |
|---|---|---|---|
| `ai-agent-harness/harness-java` | 手写 Agent Harness（原理教材） | **唯一有完整运行时 + 严格 eval 的工程**。MainLoop / Provider / ToolRegistry / Session / Compactor / Middleware / Cost / 26 例测试 / 12 题任务集 | ✅ **原理对照物**：证明"我懂底层机制"，判定逻辑可移植 |
| `ai-agent-driven-dev` | AI 低代码平台（公司技术栈样本） | **平台层最完整**：EvalService / MemoryService / AgentPromptService / SessionStore / MCP / 任务板 / Vue 页面。但 AI 运行时外包给 OpenCode，自己只发 prompt + 轮询 | ✅ **公司实战样本**：借鉴表设计与 MCP 协议，不改造 |
| `ai-agent-harness-alibaba` | 企业级多智能体平台（原理教材） | 四种协同 / HITL / 成本 / 追踪 / 技能商店。**但 trace 是内存累积→文本字段，DatabaseMemoryStore 的 Store 接口整段注释掉（"当前项目不使用"），H2 库** | ✅ **框架对照物**：证明"我研究过多智能体框架" |
| `ai-agent-ollama` | （新建目录） | **空目录**，2026-12-07 创建 | ❌ 小模型这块目前为零，留给 Python 主线填 |

**关键事实**：harness-java 的 `pom.xml` 里只有 starter-web / okhttp / snakeyaml / starter-test，**没有任何观测栈依赖**。全仓 grep `opentelemetry|prometheus|micrometer|grafana|langfuse|langsmith`，命中的全是 Markdown 文档和第三方打包 JS，不是代码。

---

## 2. 逐项审查：你要的 8 块，现在到底有什么

评级口径：**0 = 没有；1 = 有代码但不闭环；3 = 可用但欠企业级；5 = 生产级闭环**。

### 2.1 可观测 Observability —— 1/5

**已有**
- `tracer/Tracer.java`：8 类 Span 写本地 `logs/tracer.jsonl`
- alibaba `AgentTraceRecorder`：按 threadId 内存累积，阈值刷到 `t_task_execution_v2.execution_trace` 文本字段
- `CostTracker` / `CostTrackingService`：token 与成本记账

**缺什么**
| 缺口 | 证据 |
|---|---|
| 无标准 trace 语义 | Tracer 只有 `id/type/name/status/timestamp/metadata`，**没有 trace_id、span_id、parent_id、duration**——`begin()` 拿到的 Span 连开始时间都不存，无法算耗时，更无法还原父子调用树 |
| 无 Metrics | 没有请求量、错误率、P95/P99 延迟、工具成功率、压缩触发率、缓存命中率任何指标 |
| 无聚合/可视化/告警 | 无 Prometheus / Grafana / Langfuse，无预算超支、错误率飙升、死循环告警 |
| 无数据脱敏 | prompt / response / tool 参数原文直接落盘，含 PII 或密钥就是事故 |
| 无审计链 | 谁、何时、用哪个 prompt 版本、哪个模型发起的调用——串不起来 |
| 进程重启丢数据 | alibaba recorder 自己承认"进程重启不保留未落库部分" |

### 2.2 可评测 Evaluation —— 2/5

**已有**（这是你最扎实的一块）
- harness-java `src/test/.../eval/AgentEvalTest.java`：**离线脚本重放**，判定严格——工具序列精确匹配 + 参数按序子串 + 关键词全含 + 终态匹配 + 护栏拦截证据。12 题基线 12/12，报告落 `eval-output/`
- `LiveAgentEval.java`：真实模型 runner 就绪
- driven-dev `EvalService`：`TB_AGENT_EVAL_CASE/RUN` 表 + 批量跑题 + 执行记录
- ownrag：50 题 RAG 黄金集，基线 47/50

**缺什么**
| 缺口 | 证据 |
|---|---|
| 判定方式单一 | driven-dev 的 `normalizedContains()` 就是「回答去掉大小写和空白后包含全部期望关键词」——模型把关键词全说一遍但答非所问照样 pass |
| LLM-as-Judge 缺失 | 无多维打分（正确性/忠实度/有用性/安全性/语气），无 judge 一致性校验 |
| 无稳定性测试 | 同一题跑 N 次算 pass@k / 方差？没有。LLM 的随机性完全没被度量 |
| 无分层评测 | 组件级（检索命中、规划合理性、工具选择准确率）与端到端任务完成率没有分开 |
| 无数据集版本与回归门禁 | `eval-output/report-<timestamp>.json` 各自孤立，没有历史趋势；改完 prompt 没有「pass rate 掉 5% 就阻断发布」的 CI 卡点 |
| 无在线评测 | 生产流量采样、人工反馈（赞/踩/人工改写）、BadCase 自动回流到评测集——链路没打通 |
| 无 A/B 框架 | prompt v1 vs v2、大模型 vs 小模型无法同题对照 |
| 评测集污染风险 | 无隔离与去重机制 |

### 2.3 上下文管理 Context —— 2/5

**已有**：`ContextCompactor` 阶梯降级（system 永不压缩 → 保留最近 N 轮 → 中间摘要/截断 → 早期丢弃），`compactionThreshold` 触发，发 `compaction` SSE 事件。

**缺什么**
- **Token 估算严重失真**：`estimateTokens()` = `text.length() / 4`。中文场景一个汉字约 1~2 token，这个公式对中文会低估 2~4 倍——你的压缩阈值可能从来没按预期触发过
- 上下文是**扁平消息列表**，没有结构化分层（任务目标 / 硬约束 / 工作记忆 / 工具结果 / 历史摘要）
- 工具结果原样塞回（ShellTool 截 8000 字符，但一个 JSON 就能吃掉几千 token），无工具结果专项压缩
- 无跨会话上下文继承与隔离
- 无可视化预算面板（哪类上下文吃掉多少 token）
- 无多模态上下文支持
- 摘要模型注释写着「交给小模型」，实际传的是 `summaryProvider` 同一个 provider——**大小模型分工是纸面上的**

### 2.4 记忆管理 Memory —— 1.5/5

**已有**
- harness-java `MemoryManager`：五类记忆（WORKING/EPISODIC/SEMANTIC/PROCEDURAL/TODO），本地 JSON 文件
- driven-dev `MemoryService`：`TB_MEMORY` 三类记忆，守卫拒绝与 MOCK 兜底两条 BadCase 自动采集
- alibaba `DatabaseMemoryStore`：**Store 接口实现被注释掉，实际是空壳**

**缺什么**
- **无检索能力**：harness 的 `recall(id, type)` 是按文件名精确读取；driven-dev 的 `list()` 是 `KEY LIKE '%kw%'`。没有一条向量检索或语义召回
- 无遗忘/衰减：没有重要性打分、时效衰减、访问频次——记忆只增不减，迟早变成噪声垃圾场
- 无作用域隔离：用户 / 会话 / 组织 / 全局四层 scope 不存在
- 无写入决策：什么该记、什么不该记，全靠人工调 API，Agent 自己不会判断
- 无冲突消解：同一事实多个版本同时存在
- 无并发控制与隐私删除

### 2.5 提示词管理 Prompt —— 1.5/5

**已有**
- harness-java `PromptBuilder`：按文件加载 + 优先级排序拼接（AGENTS.md / IDENTITY.md / skills）
- driven-dev `AgentPromptService`：`TB_AGENT_PROMPT` CRUD，DB 优先、常量兜底，默认提示词不可删

**缺什么**
| 缺口 | 证据 |
|---|---|
| **无版本化** | `promptSave()` 直接覆盖 `PROMPT_CONTENT`，没有 version 字段、没有历史表——改错了回不去 |
| 无模板引擎 | 只有 `%s` 占位符，无变量插值/条件块/循环 |
| 无灰度与 A/B | 改了就是全量生效 |
| 不与评测联动 | prompt 改动不会自动触发回归集 |
| 无 token 预算 | 长 prompt 挤占上下文无人管 |
| 无注入检测与审计 | 谁改的、为什么改，没有记录 |

### 2.6 工具调用 Tool —— 3/5（相对最完整）

**已有**：`ToolRegistry` + `dispatchParallel` 并发分发、`ShellGuardMiddleware` 危险命令黑名单、`ToolResult` 截断、driven-dev 手写 MCP streamable-HTTP JSON-RPC（协议 2025-06-18）+ 工具契约 frontmatter + pre/post 钩子链。

**缺什么**：工具 Schema 仍是手写 Map（无 JSON Schema 强校验）；无租户级权限隔离；shell 靠黑名单不靠沙箱；无工具级成功率/延迟指标；无重试幂等与超时分级；无工具依赖 DAG 编排。

### 2.7 状态管理 State —— 2/5

**已有**：SessionManager 三件套（session.json + messages.jsonl + checkpoint.json）、driven-dev `TB_AGENT_SESSION/MESSAGE` + 任务板四态 + 流水线断点续跑（kill 后端重启自动补跑，实测过）。

**缺什么**
- **无显式状态机**：`status` 是字符串，没有流转约束（谁能转谁、非法跳转怎么办）
- **checkpoint 整段覆盖写**：`saveCheckpoint()` 每次全量覆盖 `checkpoint.json`；多 worker 并发必打架，且写 messages 与写 checkpoint 非原子
- 无分布式状态（无 Redis / 乐观锁 version 字段）
- 无事件溯源（只存最终态，无法重放到任意时间点）
- 无幂等键（重复回调 / 重复消息会重复执行）
- 无状态 TTL 与多租户隔离

### 2.8 大小模型 Mixed-Model —— 0.5/5

**已有**：driven-dev 的 bge-small-zh-v1.5 ONNX 本地 embedding；harness-java `ProviderFactory` 预留 claude/doubao/qwen/deepseek 等类型；`ai-agent-ollama` 空目录。

**缺什么**
- 无模型注册中心（能力/成本/延迟/上下文窗口元数据）
- 无路由策略：harness 的 `TaskRouter` 用"廉价 LLM 意图识别"，但实际配置的还是同一个 `agnes-3.0-flash`
- 无分级链路：小模型做分类/摘要/意图，大模型做规划/推理——代码里只有注释
- 无 fallback：主模型挂了没有备用切换
- 本地模型部署为空，无统一网关、无 prompt 缓存、无模型效果对比评测

---

## 3. 缺口量化

按企业级 8 大能力 × 每项 6~10 个验收点，约 **62 个验收项**：

| 覆盖状态 | 数量 | 占比 |
|---|---|---|
| 完整闭环 | 3 | 5% |
| 有实现但不闭环 | 15 | 24% |
| 有命名/有壳但没实现 | 9 | 15% |
| 完全空白 | 35 | 56% |

**综合企业级成熟度 ≈ 1.7 / 5（34%）**，其中"可观测"和"大小模型"两块接近从零起步。

---

## 4. 补齐方案

### 4.0 先定形态：Agent 的四个正交维度与决策链

> 补这一节的原因：前面讨论的"Web 还是桌面""Java 还是 Python"，本质都是形态问题。先把形态的决策框架钉死，后面所有选择都是它的推论。

**Agent 形态 = 四个正交维度的组合**，不是一道单选题。网上把"分几种"混着讲的文章，讲完你还是不知道该选什么——因为它们把不同维度搅在一起了。

| 维度 | 问的是 | 常见取值 |
|---|---|---|
| 执行环境 | 跑在哪、能碰什么 | 云端 Web / 本地桌面 / CLI 终端 / IDE 插件 |
| 交互范式 | 用户怎么用 | 对话式 / 工作流 / 自主式 / 嵌入式 |
| 自主等级 | 能自己走多远 | L0 问答 / L1 工具 / L2 规划 / L3 循环+记忆 / L4 多智能体 |
| 产品定位 | 为谁做、证明什么 | 通用助手 / 垂直领域 / 开发工具 / 平台编排 |

**"应该做成什么样" = 从上往下回答四个问题**（顺序不能乱）：

1. **操作谁的环境？** 碰本机文件/进程/GUI → 桌面壳；只碰云端数据/API → Web。
2. **用户怎么交互？** 自由对话 → Chat；固定流程 → 工作流；代码现场 → IDE 嵌入。
3. **任务多复杂、能容忍多少错？** 单步 → L1；多步规划 → L2；长任务要记忆纠错 → L3；高风险必须 HITL。
4. **想证明什么能力？** 面试/学习 → 做深一个维度；产品 → 做通用体验；公司对齐 → 贴技术栈。

**为什么顺序不能乱**：执行环境决定能力上限，交互范式决定 UI 形态，自主等级决定架构复杂度，产品定位决定投入深度。倒着来（先挑框架再找场景）是本末倒置。

**WorkBuddy 为什么是安装包**：它的 UI 本来就是 Web 技术（Electron），但底层需要操作系统级执行权（读写本地文件、跑命令、控 GUI、管本地浏览器），浏览器沙箱给不了 → 必须有本地进程。判据一句话：**形态跟着能力走，不跟着潮流走。**

**三个项目的形态定位**：

| 项目 | 执行环境 | 交互范式 | 自主等级 | 产品定位 | 证明什么 |
|---|---|---|---|---|---|
| Java 教材（harness-java / alibaba） | CLI / 桌面 | 对话式 | L2 规划 | 原理验证 | 懂底层机制 |
| driven-dev | Web | 工作流 / 管理台 | L2 | 垂直业务 | 贴合公司技术栈 |
| `agent-enterprise`（Python，待建） | Web | 对话式 | L3 循环+记忆 | 开发工具 | 企业级落地 |

### 4.1 战略选择：三个工程是三种目的，不是三个半成品

> **2026-12-07 定位澄清后修订**：原方案"以 harness-java 为运行时内核合并"已被推翻。用户明确——Java 类工程只是**快速熟悉系统运行原理**的载体，driven-dev 是**贴合公司开发项目**的技术栈样本。用企业级产品标准去改造它们，等于拿教材当产品打磨，方向错了。

三个工程的真实定位与处置：

| 工程 | 真实目的 | 处置 | 在企业级工程里的角色 |
|---|---|---|---|
| `harness-java` / `alibaba` | 亲手实现，吃透 Agent 运行原理 | **冻结**，不再堆企业级功能 | 原理对照物；面试时讲"我理解机制"的证据 |
| `ai-agent-driven-dev` | 贴合公司真实开发项目的技术栈与形态 | **保留原样**，只借鉴表设计与 MCP 协议 | 公司实战样本；不强行 Python 化，否则失去"对齐公司"的意义 |
| **新建 `agent-enterprise/`（Python）** | 业界主流栈、企业级可观测可评测 | **全力投入**，唯一主线 | 唯一的产品级工程；简历主栏写它 |

**为什么不直接改 Java 项目**：Java 项目作为教材的价值已经兑现——主循环、阶梯压缩、检查点、严格 eval 判定都亲手写过一遍，机制理解是语言无关的。把它改成企业级，付出的是双倍工作量，换回的只是一个"更精致的教材"，而你要的"业界主流企业级项目"依然空缺。

**为什么这不是"又开第四个坑"**：前两个从来就不是产品坑，是学习坑，且已经学完了。真正的产品坑只有一个，之前一直是空的。现在只是**第一次往正确的坑里填土**。

**Python 主线的默认技术选型**（可替换，但别混搭 Java 运行时）：

| 能力 | 选型 | 解决的原缺口 |
|---|---|---|
| 编排 / 状态机 | LangGraph（内置 checkpoint + 显式状态流转） | 无显式状态机、覆盖写 checkpoint |
| 可观测 | OpenTelemetry Python SDK → OTLP → Grafana/Tempo + **Langfuse 自托管** | 无 trace_id / 父子链 / 指标 / prompt 版本审计 |
| 大小模型网关 | **LiteLLM**（统一接口、路由、fallback、成本） + Ollama 本地小模型 | 大小模型 0.5 分、无网关无 fallback |
| 评测 | pytest + deepeval / ragas（LLM-as-Judge、pass@k）+ CI 门禁 | 关键词包含判定、无回归门禁 |
| 上下文 | tiktoken 精确计数 + 分层上下文对象 | `length()/4` 对中文低估 2~4 倍 |
| 记忆 | 向量库（Chroma/Qdrant）+ 重要性打分 + 四层 scope | SQL LIKE 算检索、记忆只增不减 |
| 工具 | MCP Python SDK + JSON Schema 强校验 + 沙箱 | 手写 Map、黑名单式 shell 防护 |

**叙事口径**：三套工程各司其职、互相加分——Java 证明"我懂底层机制"，driven-dev 证明"我贴合公司实战"，Python 主线证明"我能做企业级落地"。比把一个 Java 教材硬包装成企业级项目可信得多。

### 4.2 分阶段路线（每阶段都有可验证产出）

#### Phase 0 · 契约统一（地基，不做后面全是沙上城堡）
1. 定义统一数据模型（Pydantic）：`TraceSpan` / `EvalCase` / `EvalRun` / `MemoryRecord` / `PromptVersion` / `AgentState`
2. 统一关联键：`trace_id` / `session_id` / `run_id` / `prompt_version` / `model_id` 贯穿全链路
3. 落点：`agent-enterprise/contracts/`（新建，Python 包）
4. **验收**：一次请求可以从 trace 跳到 eval 记录、prompt 版本、模型、记忆写入

#### Phase 1 · 可观测（最高优先级，因为没它就无法证明后面任何改动有效）
1. 引入 OpenTelemetry Python SDK + OTLP exporter → Tempo/Grafana，Langfuse 自托管做 LLM 专用 trace
2. 标准 Span（trace_id / span_id / parent_id / start/end / status / attributes）
3. 埋点四层：LLM 调用（model/tokens/latency/cost）、工具调用（name/success/latency）、循环（turns/compaction/termination）、状态迁移
4. 指标面板：RER（请求量/错误率/延迟 P95）+ token 成本 + 工具成功率 + 压缩触发率 + 死循环检测
5. 告警：预算超支、错误率 > 5%、P95 > 30s、同工具连续失败 3 次
6. **验收**：Grafana 上一张图能看到一次完整任务的调用树和成本构成

#### Phase 2 · 可评测（把 Java 教材里的 12 题严格判定升级成真正的评测体系）
1. 评测分层：组件级（意图识别准确率 / 工具选择准确率 / 检索命中率）+ 端到端（任务完成率）
2. 判定升级：硬规则（从 harness-java 移植判定逻辑）+ deepeval/ragas 多维打分 + 稳定性测试（每题跑 5 次算 pass@k 与方差）
3. 数据集版本化：git 管理 `eval/agent-tasks.json`，每次跑批记录数据集 commit hash
4. CI 门禁：pytest 集成评测 runner，pass rate 下降 > 3% 或成本上升 > 20% 阻断合并
5. 在线评测闭环：生产 trace 采样 → 人工反馈 → 自动进 BadCase 台账 → 回归集新增题目
6. A/B 框架：同题对照不同 prompt 版本 / 不同模型，报告并排对比
7. **验收**：改一次 prompt，能拿出「v1 vs v2 在 12 题上 pass rate 11/12 → 12/12，成本 +8%」的报告

#### Phase 3 · 记忆 + 上下文（两个一起做，因为都靠 token 预算）
1. 用 `tiktoken` 精确计数（中文需配合实测校准），替换教材里的 `length()/4` 粗略估算
2. 上下文结构化：从扁平 List 改为分层对象（目标 / 约束 / 工作记忆 / 工具结果 / 历史摘要），每层独立预算与裁剪策略
3. 工具结果专项压缩（大 JSON 抽取关键字段）
4. 记忆加向量检索：Chroma/Qdrant 本地向量库，替代 driven-dev 的 SQL LIKE
5. 记忆加重要性打分 + 时效衰减 + 四层 scope（user/session/org/global）
6. 记忆写入决策：让 Agent 自己判断"这值不值得记"（Ollama 本地小模型就够）
7. **验收**：中文长对话压缩阈值按真实 token 触发；记忆能按语义召回而非 LIKE

#### Phase 4 · 提示词 + 状态（治理层）
1. Prompt 版本表：`agent_prompt_version(version, content, status[draft/active/archived], created_by, change_reason)`；Langfuse prompt management 直接提供版本与灰度
2. 灰度与回滚：alias 指向版本，支持按流量比例切换；一键回滚
3. 模板引擎：Jinja2 原生变量 + 条件块，替代 `%s`
4. prompt 改动自动触发 Phase 2 的回归集
5. 状态机：LangGraph 显式状态与合法迁移（IDLE→RUNNING→WAITING_HITL→RESUMING→DONE/FAILED），非法跳转抛错
6. 并发与幂等：checkpoint 加 version 乐观锁 + 幂等键；messages 与 checkpoint 写在同一事务
7. **验收**：改 prompt 走「草稿→灰度 10%→回归通过→全量」，出问题 30 秒回滚

#### Phase 5 · 大小模型混合（最后做，因为前四步已经能带来 80% 价值）
1. Ollama 部署本地小模型（qwen2.5:3b 或 qwen3:4b），承担意图分类 / 上下文摘要 / 记忆写入决策
2. LiteLLM 模型注册中心：能力标签、成本、延迟、上下文窗口、健康状态
3. 路由策略：按任务复杂度 / 成本预算 / 延迟要求 / 质量档位路由；主模型失败自动 fallback
4. 统一网关：LiteLLM 提供 OpenAI 兼容接口 + 限流 + 配额 + prompt 缓存
5. 模型效果对比评测：同一套 eval 集跑不同模型，输出 pass rate / cost / latency 三维对照
6. **验收**：意图识别走本地小模型（0 成本、<200ms），规划推理走大模型，整条链路成本可量化下降

### 4.3 时间盒建议

| Phase | 相对工作量 | 依赖 |
|---|---|---|
| 0 契约统一 | 小（1~2 周） | 无 |
| 1 可观测 | 中（2~3 周） | Phase 0 |
| 2 可评测 | 中（2~3 周） | Phase 0、1 |
| 3 记忆+上下文 | 中（2~3 周） | Phase 1 |
| 4 提示词+状态 | 中（2 周） | Phase 2 |
| 5 大小模型 | 中（2~3 周） | Phase 1、2 |

**如果只能做一件事**：做 Phase 1。没有可观测，后面所有"变好了"都是自我感觉。

### 4.4 模块落位：评测 / 提示词 / 上下文 / 记忆 具体放哪

> 补这一节的目的：前面说了"补什么"和"分几期"，但没说清"落在哪个目录、谁调用谁"。四块不是并列功能，是**一条数据流的四个工位**。

**目标目录结构**（`agent-enterprise/`，Python 包）：

```
agent-enterprise/
├── contracts/                    # P0：统一数据模型（Pydantic）
│   ├── trace.py                  #   TraceSpan: trace_id/span_id/parent_id/start/end/status
│   ├── eval.py                   #   EvalCase / EvalRun / JudgeScore
│   ├── memory.py                 #   MemoryRecord: scope/importance/created_at/embedding
│   ├── prompt.py                 #   PromptVersion: version/alias/status/change_reason
│   └── ids.py                    #   trace_id / session_id / run_id / model_id 生成器
├── runtime/                      # LangGraph 主循环（唯一调用方）
│   ├── graph.py                  #   状态机 + 节点编排 + checkpoint
│   └── state.py                  #   AgentState（显式状态 + 合法迁移）
├── prompt/                       # ① 提示词管理 —— 产出"这一轮用哪个版本"
│   ├── registry.py               #   version / alias / 灰度 / 回滚
│   ├── templates/                #   Jinja2 模板文件
│   └── resolver.py               #   由 alias + 流量比例解析出实际版本
├── context/                      # ② 上下文管理 —— 组装每轮的模型输入
│   ├── assembler.py              #   分层组装：目标/约束/工作记忆/工具结果/历史摘要
│   ├── budget.py                 #   tiktoken 精确计数 + 每层 token 预算
│   └── compactor.py              #   阶梯裁剪 + 工具结果专项压缩
├── memory/                       # ③ 记忆管理 —— 提供长期事实与经验
│   ├── store.py                  #   Chroma/Qdrant 向量库 + 四层 scope
│   ├── retrieval.py              #   语义召回 + 重要性/时效打分
│   └── writer.py                 #   写入决策（小模型判断"值不值得记"）
├── eval/                         # ④ 评测 —— 裁判层，不进主循环
│   ├── datasets/                 #   版本化题目集（git 管理）
│   ├── judges.py                 #   硬规则 + LLM-as-Judge（deepeval/ragas）
│   ├── runner.py                 #   离线/在线 runner + pass@k + 方差
│   ├── ab.py                     #   prompt v1 vs v2 / 大模型 vs 小模型对照
│   └── ci_gate.py                #   pass rate 下降 / 成本上升的合并门禁
├── observability/                # 观测底座 —— 给评测供数
│   ├── tracer.py                 #   OTel Span 封装 + OTLP exporter
│   ├── metrics.py                #   RER / 工具成功率 / 压缩触发率
│   └── redaction.py              #   prompt/response 落盘前脱敏
├── gateway/                      # 大小模型统一入口
│   ├── router.py                 #   LiteLLM 路由 + fallback
│   └── registry.py               #   模型元数据（能力/成本/延迟/窗口）
├── tools/                        # MCP 客户端 + JSON Schema 校验 + 沙箱
└── tests/
```

**调用关系**（一句话说清谁喂谁）：

1. `runtime/graph.py` 每一轮先调 `prompt/resolver.py` 拿到当前 prompt 版本 → 再调 `context/assembler.py` 组装输入；
2. `context/assembler.py` 内部从 `memory/retrieval.py` 拉相关记忆，作为"长期事实"层塞进上下文；
3. 主循环把 model / tool / 状态迁移打点写进 `observability/tracer.py`，带 `trace_id` 贯穿；
4. `eval/runner.py` **不参与主循环**，事后从观测数据 + 数据集取数判分，产出 `EvalRun` 回写 `contracts/`；
5. `prompt` 版本变更触发 `eval/ci_gate.py` 跑回归——这是四块唯一强制串起来的地方。

**四块对应的 Phase**：提示词 → Phase 4，上下文 → Phase 3，记忆 → Phase 3，评测 → Phase 2。**评测排最前**，因为没有它，另外三块的改动都无法证明有效。

### 4.5 Web 形态：企业级 Agent 当然可以是 Web，但要分两层做

**结论先行**：可以，而且主流企业级 Agent 就是以 Web 形态存在——用户不可能对着 curl 或命令行聊天。但要分清**两种 Web**，混着做会把精力烧在错误的地方。

| 层 | 给谁用 | 做什么 | 怎么建 | 自研？ |
|---|---|---|---|---|
| **交互 Web** | 终端用户 | 聊天、派任务、看结果、HITL 确认 | `FastAPI`（SSE 流式）+ 轻量前端（Vue3 或 Streamlit） | ✅ 自研，但**必须薄** |
| **治理 Web** | 开发者/运维 | trace 调用树、评测报告、prompt 版本、成本趋势、告警 | Langfuse UI + Grafana，开箱即用 | ❌ 不自研，装好就是 Web |

**关键纪律：交互层只做"能跟 Agent 对话"这一件事，绝不重复造治理后台。** driven-dev 那套 Vue 管理台（Eval/Memory/Prompt/Session 四张表的 CRUD）是**公司技术栈样本**，保留它在 driven-dev 里证明"我熟悉公司项目形态"就够了——**不要搬到 Python 主线**。理由：

1. Langfuse 已经把 trace / prompt 版本 / eval 管理做成了 Web UI，自己再写一遍等于用手工重新实现现成产品；
2. 前端 CRUD 页面不产生任何 Agent 能力证据，面试官不会因为你会写表格管理页就认为你懂 Agent；
3. 主线的时间应该花在 runtime / eval / observability 上，那是"企业级"真正被检验的地方。

**Web 层的目录落位**（接在 §4.4 目录树后）：

```
agent-enterprise/
├── api/                          # 交互 Web 的后端
│   ├── app.py                    #   FastAPI 应用入口
│   ├── chat.py                   #   SSE 流式对话（调用 runtime/graph.py）
│   └── hitl.py                   #   人工确认端点（WAITING_HITL 状态）
├── web/                          # 交互 Web 的前端（保持薄）
│   └── (Vue3 或 Streamlit 单页：输入框 + 消息流 + 工具调用展示 + 确认按钮)
└── deploy/
    ├── langfuse/                 # 治理 Web：自托管 Langfuse（docker-compose）
    └── grafana/                  # 治理 Web：Grafana 面板 + 告警规则
```

**验收口径**：一个浏览器窗口能完成一次带 HITL 的完整任务；另一个浏览器窗口（Langfuse + Grafana）能看到这次任务的全链路 trace、用的 prompt 版本、花的 token 成本和评测得分——**这就是"企业级 Web 形态"的完整证明**。

**排期**：交互 Web 放 Phase 4 之后做（先有内核再有门面）；治理 Web 随 Phase 1 一起部署（Langfuse 本身就是 P1 的落点）。

---

## 5. 关键取舍（先想清楚再动手）

1. **Java 还是 Python？（已定）** Python。Java 项目是原理教材，价值已兑现；企业级主线走业界主流栈（LangGraph / Langfuse / LiteLLM），生态成熟度差一个数量级。不要再把 Python 工具链当"Java 的独立服务"——那等于让教材当主角。

2. **自建还是接 Langfuse？** Langfuse 开源自托管能一次性解决 trace + prompt 版本 + eval 管理三块，比自己从零写省一大半力气。但如果你想面试时讲"我自己实现了"，那就自建 trace/eval，只把 Langfuse 当对照。**这是"效率"和"叙事硬核度"的取舍，你自己定。**

3. **合并项目还是保留三套？（已定）** 不合并，分层。**新建 `agent-enterprise/`（Python）做唯一主线**，Java 两套 + driven-dev 全部冻结保留为"原理/公司样本"——简历主栏写 enterprise，附录写三个专项，各自证明不同能力。

4. **公司项目保密红线**：如果 driven-dev 的 MySQL 表结构来自公司工程，移植前先确认能否公开引用；拿不准就只借鉴设计、重写实现。

---

## 6. 验收清单（做完之后用什么证明"企业级"）

- [ ] 一次请求能在 Grafana 看到完整调用树（含 LLM / 工具 / 压缩 / 状态迁移）
- [ ] 能回答"这个月 Agent 花了多少钱、哪个任务最贵、错误率趋势如何"
- [ ] 改一次 prompt 有前后对比报告，且回归不通过无法合并
- [ ] 同一题跑 5 次能给出 pass@k 和方差
- [ ] 记忆能按语义召回，且能解释"为什么记住了这条"
- [ ] 中文长对话的 token 计数与实际 API 用量误差 < 10%
- [ ] prompt 有版本、有灰度、能一键回滚
- [ ] kill 进程重启后能从 checkpoint 精确续跑，且不重复执行已完成步骤
- [ ] 意图识别走本地小模型、规划走大模型，成本与延迟可量化对比
- [ ] 所有 prompt / response 落盘前完成脱敏
