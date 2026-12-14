# Agent Harness 三框架选型对比：OpenCode / pi / DeepSeek Harness

> **性质**：技术选型方案（含决策结论）。
> **建档日期**：2026-12-10
> **对标对象**：`./AgentHarness-实现梳理.md`（WorkBuddy / CodeBuddy 的 Harness 实现梳理）。本件是**横向选型**，那件是**单点拆解**，口径互补。
> **采集口径**：2026-12-10 公开资料 + 官方文档站 + 社区源码研读笔记。**三个项目迭代都极快**，下文所有版本号 / Star 数 / 包数量均带采集时间，落地前请以官方仓库当前状态复核。
> **口径纪律**：厂商自测数据一律标注"厂商口径"；社区转述数字标注"转述口径"；本人未实测的一律标 **C（概念认知）**。

---

## 0. 结论先行（赶时间只看这段）

### 0.1 一句话定位

| 框架 | 一句话定位 | 扩展哲学 |
|---|---|---|
| **OpenCode** | HTTP-first 的多前端编码 Agent，**能力内置齐全、开箱即用** | 事件钩子 + npm 插件，**在既有骨架上挂** |
| **pi** | 极简可编程 Agent，**内核只留 4 个工具，其余全靠你写** | Extension API 全量开放，**把内核当乐高拆** |
| **DeepSeek Harness (dsh)** | Cordis 微内核 + 一切皆插件，**连模型/会话/沙箱/UI 都是可替换插件** | 能力缝（seam）+ 组合树，**换实现不改源码** |

### 0.2 选型结论（按场景）

| 你的处境 | 选 | 为什么 |
|---|---|---|
| **要一个能直接用的编码 Agent**，团队多人上手，不想自己搭 | ✅ **OpenCode** | 权限/子 Agent/快照回滚/MCP/LSP/Skills 全内置；232k star 的生态与文档成熟度 |
| **要做自己的 Agent 产品**，要把 Agent 嵌进自己的工具链 / 要深度改写行为 | ✅ **pi** | 内核最小（4 工具、prompt < 1000 token）、Extension API 覆盖面最广、SDK/RPC 齐全；代码结构是三个里最好读的 |
| **要做"可配置替换一切"的平台**，要 OS 级沙箱、要事件溯源可回放、要多形态交付（Web/Headless/SDK/ACP） | ✅ **DeepSeek Harness** | 唯一自带跨平台 OS 沙箱；append-only 事件日志支持 resume/fork/replay；seam 机制让"换模型适配器/换沙箱后端/换存储"都是配置而非改码 |
| **要跑不可信仓库 / 高敏感环境** | ✅ **dsh**（唯一有真沙箱） | OpenCode 与 pi **都明确没有 OS 级沙箱**，只有应用层权限规则 |
| **要极限压成本**（长任务、token 敏感） | ✅ **pi** | 厂商口径：系统提示词 + 工具定义合计 < 1000 token；SWE81 单次成本在参测 harness 里最低（$6.47，Pydantic 公告口径） |
| **要中文生态 + 插件市场 + 远程渠道接入（QQ/微信/飞书）** | ✅ **dsh** | 中文文档、700+ `dsh-plugin` 仓库（2026-08 口径）、已有 qqbot / dsh-weixin-bot 类插件 |

### 0.3 三条"别选它"的硬话

- **别选 pi**，如果你要开箱即用。**它刻意不做**权限弹窗、Plan 模式、子 Agent、内置 Todo（早期连 MCP 都没有）——不是做不了，是让你自己写扩展。团队没有写 TypeScript 扩展的意愿，pi 就是个裸机。
- **别选 OpenCode**，如果你要 OS 级隔离。它的权限是**应用层软隔离**（`findLast` 规则匹配），插件跑在高权限信任边界内。官方文档自己写了：这不是不可绕过的进程隔离。
- **别选 dsh**，如果你不能接受 API 不稳定。**0.1 开发者预览**，插件 API 与宿主版本强相关，升级后要重新核对兼容性；组合树多层 patch 按 id 覆盖，实际生效配置得靠 `--dump-config` 才看得清。

---

## 1. 三方速查表

| 维度 | OpenCode | pi | DeepSeek Harness |
|---|---|---|---|
| **仓库** | `anomalyco/opencode` | `earendil-works/pi`（原 `badlogic/pi-mono`） | `deepseek-ai/deepseek-harness` |
| **协议** | MIT | MIT | MIT |
| **技术栈** | TypeScript + Bun + **Effect**；TUI 用 SolidJS + OpenTUI；另有 Rust native CLI/TUI 在推进 | TypeScript（4 包 monorepo）；TUI 自研差分渲染 | TypeScript strict + ESM only；Node `^22.19 \|\| >=24`；pnpm workspaces（官方口径 50+ 包） |
| **交付形态** | TUI / Desktop(Electron) / Web / IDE 扩展 / SDK / GitHub Action | TUI / print / JSON / RPC / SDK（VS Code 扩展走 `--mode rpc`） | Web / Headless / SDK(JSON-RPC) / Python SDK / ACP / Desktop(Electron) |
| **内核架构** | **HTTP-first 客户端/服务端分离**：内核是 Effect server，TUI 只是客户端 | **单体内核 + 扩展注入**：AgentSession 与模式无关，扩展在进程内挂事件 | **Cordis 微内核**：插件树 + 服务容器（ctx）+ 依赖注入 |
| **内置工具** | 20+（read/glob/grep/edit/write/apply_patch/shell/task/webfetch/websearch/todo/skill/question/lsp…） | **4 个**（read / bash / edit / write）；grep/find/ls 存在但默认不装 | 标准模式全量；极简模式仅 shell + 文件编辑 |
| **权限模型** | per-tool `allow/ask/deny` + 通配符，`findLast` 匹配；doom loop 防护 | **不内置**，靠 `tool_call` 事件自建 | 带把关的执行流水线（`tools/pre-execute` 可拦截）+ fail-closed |
| **OS 沙箱** | ❌ 无 | ❌ 无（明确推荐系统级隔离） | ✅ **跨平台**：Linux bwrap/Landlock、macOS Seatbelt、Windows ACL + CPU/内存限制 |
| **会话持久化** | SQLite（Drizzle）+ 服务端常驻 | **JSONL 会话树**（`id`/`parentId` 链，支持原地分支） | **append-only `SessionEvent` 日志**（内存 + jsonl/sqlite），唯一事实来源 |
| **上下文治理** | 两级：工具输出裁剪（Prune）+ head 摘要/tail 保留（Compaction） | 自动摘要，策略可由扩展完全自定义 | `compaction/*` 包 + context 注入源分层 |
| **回滚** | 独立 git-dir 快照（不依赖用户仓库 Git），`/undo` | `/tree` `/fork` `/clone`（会话级分支） | resume / fork / search / replay **共享同一事件流** |
| **可观测** | 事件流投影到 UI；插件可介入 | 底层 `agentLoop()` 提供低级事件流 | **Trajectory 视图**：按来源查看系统提示词/CoT/工具调用/子 Agent 调度 |
| **扩展机制** | Plugin（Hooks）+ MCP + LSP + Skills + 自定义 Agent/命令 + codemode | **Extensions(TS) + Skills + Prompt Templates + Themes + Pi Packages** | **seam 插件 + bundle/profile/patch 三层叠加** |
| **模型接入** | Vercel AI SDK + 实验性 native runtime；models.dev 目录，75+ provider | pi-ai 统一抽象，20–30+ provider；`models.json` / `registerProvider()` | `ctx.llm` 适配器 seam（llm-deepseek / llm-pi-ai 等），模型无关 |
| **Star 量级** | 232k（2026-12-10，GitHub 页面） | 6.5 万–9.3 万（多口径不一） | 多口径不一（"半小时破万""8/27 超 20 万"均为转述口径） |

> ⚠️ **Star 数只在"生态成熟度"这一项有意义，别当技术指标用。** 三个数字采集时间与来源口径都不同，不具可比性。

---

## 2. 产品形态：三者到底在卖什么

### 2.1 OpenCode —— "把内核做成 Server，前端随便换"

最有信息量的一条设计：**TUI 只是它的一个 HTTP 客户端**。跑 `opencode` 时，TUI 在主线程，服务端整体跑在 Bun Worker 里，`fetch` 被桥接成进程内直调（所以默认不占端口）；显式 `--port` 或 `opencode serve` 才真正起监听。

这条设计同时买来五件事：

1. **会话在服务端活着** —— 关终端、断 SSH、重连，会话还在、上下文没丢、后台活还在跑。长任务刚需。
2. **多前端同源** —— Desktop / Web / IDE 扩展 / SDK 连同一个 server 看同一份会话。
3. **可无头部署** —— `opencode serve` 跑在没有显示器的机器上。
4. **远程挂载** —— 从任何设备挂到那个内核。
5. **CI 可驱动** —— SDK 驱动同一个内核做自动化。

规范里甚至把边界写死：`specs/tui-package.md` 规定 TUI **不得依赖** `packages/opencode`，只能通过 SDK/协议通信；`client` 是按 OpenAPI 生成的代码，改协议后必须 `bun run generate` 重生成，不许手改。

> **选型含义**：如果你的场景是"**一个内核、多种前端**"（终端 + IDE + CI + 远程），OpenCode 是三个里唯一原生就这么设计的。pi 的 RPC 模式能勉强做到，但要自己接；dsh 的 profile 机制也能，但走的是另一套抽象。

### 2.2 pi —— "我讨厌每一个 Coding Agent，所以我自己写了一个"

作者 Mario Zechner（badlogic，libGDX 作者）的立场很直白：**大多数 Agent 恨不得把所有功能塞进去，但你用的可能不到三分之一**。pi 反着来。

- 内置工具只有 **read / bash / edit / write** 四个原子工具。
- 系统提示词 + 工具定义合计 **不到 1000 token**（官方口径）。
- **刻意不做**：MCP（较新版本已有支持，但非早期内核设计）、子 Agent、权限弹窗、Plan 模式、内置 Todo、后台 Bash。
- 官方主页的原话定位是"**minimal agent harness**"：让工具适应你的工作流，而不是让你适应工具。

四包分层（每层都能脱离上层单测）：

```
packages/coding-agent   CLI / TUI / 会话 / 内置工具 / 扩展系统 / SDK·RPC
packages/agent          Agent Loop / 消息状态 / 工具执行 / steering·follow-up 队列 / 压缩
packages/ai             统一多厂商 LLM API / 流式 / 成本统计 / TypeBox 工具定义
packages/tui            终端 UI 组件库（差分渲染）
```

依赖方向：`pi-ai` 作为独立 Provider 抽象被 `agent` 与 `coding-agent` 共同引用。**两个关键边界**：① LLM 边界——统一消息进、统一事件出；② 副作用边界——模型只能**提议**工具调用，实际执行在本地且可被拦截。

> **选型含义**：pi 卖的不是"好用"，是"**可被你重写**"。如果你的团队要拿 Agent 当底座做产品、要把自己的业务逻辑写进运行时，pi 的扩展面是最宽的、心智负担是最低的。**但如果你只是想要个工具，它比 Claude Code / Codex 麻烦得多。**

### 2.3 DeepSeek Harness —— "Agent = Model + Harness，而 Harness 的一切都是插件"

官方公式：**Agent = Model + Harness**。模型决定能力上限，Harness 决定模型如何被调度、如何落地。

它的"一切皆插件"不是营销话，是有结构支撑的（见 §3.3 seam 机制）：**连 agent loop 本身都是插件**，不存在需要打补丁的特权内核。

四种运行模式（默认插件集不同，不是简单开关）：

| 模式 | 内容 | 用途 |
|---|---|---|
| **标准** | 全量工具（文件编辑、shell、文件与网页搜索、skills、planning、goals、subagents、workflows） | 通用开发任务 |
| **PTC**（Programmatic Tool Calling） | 工具通过 Code Mode SDK 暴露，模型用**一段 TypeScript 程序**编排多轮工具调用 | 批量自动化、结构化工作流 |
| **极简** | 只留 shell + 文件编辑两个工具 | **给模型跑最小环境基准测试** |
| **创造** | 运行时自省、内存里试验 Cordis 插件、组装成新模式 | 对话式造插件/预设 |

交付 profile 模板：`web`、`headless`、`sdk`、`sdk-minimal`、`acp`、`desktop`（Electron，默认端口 19387）。其中 `dsh-sdk-minimal` 是**刻意不套 `dsh-base` 的独立显式配置树**——存在的意义之一就是跑最小环境基线。

> **选型含义**：dsh 卖的是"**平台**"。如果你要交付的是一个可被他人配置/替换/审计的 Agent 运行时（而不是一个终端工具），它的抽象层次是对的。代价是 bundle/profile/patch/seam 这套心智模型要重新学，且与 LangChain 生态不通用。

---

## 3. 技术架构：三张图 + 关键机制

### 3.1 OpenCode：双层循环 + 统一事件流

```
TUI / Desktop / Web / IDE 扩展 / 自定义客户端
              │  HTTP / OpenAPI / SSE 事件通道
              ▼
       OpenCode Server（会话 API、权限请求、状态事件、多客户端协调）
              ▼
   Session / Agent Runtime
   Prompt Loop → Context Builder → LLM → Stream Processor
        │                              │
        ▼                              ▼
  Model Provider Layer            Tool Runtime
  AI SDK / Native Runtime         FS / Shell / Git / LSP / MCP / Plugin / Skill / Sub-agent
```

**外层 Agent Loop**（`session/prompt.ts::runLoop()`）每一轮：加载有效会话历史 → 判断是否已正常完成且无 pending tool call（是则退出）→ 解析模型与 Agent → 有子任务则执行 → 接近上限则触发 compaction → 按 Agent/模型/权限解析可见工具 → 并行构造 system context/环境/项目指令/MCP 指令/Skills/历史 → 发起流式请求 → `processor.ts` 消费事件落库 → 有 tool call 则先权限判断再执行 → 循环。

停止条件含一个细节值得记：**兼容服务商把 finish reason 错标成 `stop` 但消息里仍有 tool call 的情况**——此时循环继续。这类"防服务商不守规矩"的兼容代码，是只有真跑过多家模型才写得出来的。

**内层 Processor** 是消费统一 `LLMEvent` 流的状态机：工具状态 `pending → running → completed/error`；所有流式 Part 持续写 Session，所以 UI 能实时显示文本/推理/工具输入输出，不用等整轮完成。中断靠 `AbortController` + Effect interruption/finalizer + Deferred，取消时中断模型请求、短暂等待工具结束、未完成工具标 aborted、补齐文本结束时间——**避免会话永久卡在 running**。

**上下文分层拼装**（每轮）：
```
模型专用基础 Prompt（按模型 ID 选 GPT/Codex/Claude/Gemini/Kimi/… 家族）
+ 环境信息（provider/model ID、cwd、workspace、Git 状态、OS、日期）
+ AGENTS.md / CLAUDE.md / opencode.json instructions（全局 + 项目 + 就近局部）
+ 可用 MCP Server 说明 + 可用 Skills 索引
+ 历史消息与工具结果 + 当前用户消息 + 工具 JSON Schema
```

> **一个容易被忽略的成本**：**工具也是上下文**。模型必须看到工具名、描述、JSON Schema；工具越多，prompt 越长、误选概率越高。所以 OpenCode 会按模型、Agent、权限过滤工具集（例如部分 GPT 模型优先暴露 `apply_patch` 而隐藏 `edit/write`）。**这条对 pi 的"4 工具极简"路线是直接的理论支撑。**

**两级上下文治理**：
- **Prune**：保护最近两轮、保留最近约 40K token 的工具结果；更早输出累计超 20K 后标记已压缩；skill 等特定工具额外保护。工具调用结构与对话保留，只削减历史大输出。
- **Compaction**：接近上限时建 synthetic compaction 消息，切 head/tail；head 交模型生成结构化交接摘要，tail（默认最近 2 turn，预算 clamp 到 2K–8K token）逐字保留。
- ⚠️ **有损**：可能丢精确错误文本、未验证假设、用户细粒度约束、行级细节。**长任务要把稳定事实外部化到计划/Todo/项目文档/代码里，不能只靠会话记忆。**（这条对三个框架都成立）

**模型适配双引擎**：默认走 Vercel AI SDK（`streamText()` → ProviderTransform → 插件 Hook → `fullStream` 适配为统一 `LLMEvent`）；实验路径是 Native LLM Runtime，不支持时自动回退。**这是典型 Adapter Seam——上层 Processor 不关心底层是谁。** 另有 **Tool Call 修复**：工具名大小写写错先尝试小写匹配；仍不匹配则转交 `invalid` 工具，把结构化错误返回模型让它自我纠正，**而不是让会话崩掉**。

**快照与撤销**：不依赖用户仓库 Git，而是建独立 git-dir（git-dir 指向全局数据目录下的 snapshot，work-tree 指向当前项目）。每步 `step-start` 记录修改前树状态 → 执行 → `step-finish` 记录并 `patch(beforeHash)` 生成变化列表与 Diff。尊重 `.gitignore`，用 Semaphore 串行化同仓库操作避免索引竞争。这是 `/undo` 与逐步变化展示的基础。

### 3.2 pi：AgentSession 外壳 + 极小内核 + 事件全开放

```
packages/coding-agent/src/cli.ts
  → main.ts（parseArgs / 模式分发 / settings / resource 加载）
    → createAgentSession（core/sdk.ts）
         AuthStorage + ModelRegistry + SettingsManager
         + SessionManager + DefaultResourceLoader + Agent + AgentSession + 注册工具
      → InteractiveMode / runPrintMode / runRpcMode
```

**`AgentSession` 是模式无关的会话核心**，interactive / print / json / rpc 四模式共用。它协调 `prompt()`、`steer()`/`followUp()` 消息队列、模型与 thinking level 切换、手动/自动 compaction、bash 用户命令、工具注册、扩展事件派发、`/tree` `/fork` `/clone`。

**Agent 内核**（`packages/agent/src/agent.ts` + `agent-loop.ts`）维护 system prompt、当前模型、thinking level、工具列表、消息历史、streaming message、pending tool calls 与两类消息队列。工具默认可并行，也可设 sequential；底层 `agentLoop()` 提供可观测的低级事件流。

**会话即 JSONL 会话树**：每行一个 entry，除 header 外通过 `id`/`parentId` 组成树。entry 类型涵盖 message、model_change、thinking_level_change、compaction、branch_summary、custom（扩展状态，**不进 LLM 上下文**）、custom_message（扩展注入消息，**进上下文**）、label。上下文不是一条直线，而是可回溯分支的树。`/fork` `/clone` 在 header 写 `parentSession`（指向父会话 jsonl 的绝对路径）。

> **注意一个细节**：`custom` 与 `custom_message` 的区别是"进不进上下文"——扩展想持久化状态但不想污染模型上下文，用前者；想注入一条消息给模型看，用后者。**这个区分在做企业级扩展时非常关键。**

**写文件防并行覆盖**：`file-mutation-queue`；大输出走 `truncateHead`/`truncateTail` 并提示完整输出位置。

**上下文文件分层**：`~/.pi/agent/AGENTS.md` 全局总加载；从 cwd 向上父目录到当前目录的 `AGENTS.md`（或 `CLAUDE.md`）都加载；`AGENTS.override.md` 按目录覆盖（v0.84.0 新增）。`.pi/SYSTEM.md` 或 `~/.pi/agent/SYSTEM.md` **整体替换**系统提示词，`APPEND_SYSTEM.md` 追加。**原生读 `CLAUDE.md` 是它的迁移友好点。**

### 3.3 DeepSeek Harness：Cordis 微内核 + seam + 组合树

**Cordis 不是 DeepSeek 自研**，来自 Koishi.js 生态的插件化/依赖注入框架（Harness 内 vendored）。内核只干一件事：**插件加载、卸载、依赖解析**。

五个核心原语：

1. **Plugin** —— 导出 `name` 与 `apply(ctx, config)`（或继承 `Service` 的类）。
2. **Context（服务容器）** —— 每个服务占稳定键位（`ctx.tools` / `ctx.llm` / `ctx.sessions` / `ctx.systemPrompt` / `ctx.agents` / `ctx.agentLoop` / `ctx.sandbox` / `ctx.jobs` / `ctx.commands` / `ctx.fs` / `ctx.shell`）。**插件之间按键名查找服务，不直接 import 具体实现**——这是"可替换"的前提。
3. **inject（依赖注入）** —— `export const inject = ['tools']` 声明依赖；Cordis 保证依赖就绪后才调 `apply`；**依赖消失时插件自动卸载，恢复后自动重载**。
4. **类型化事件** —— `emit` / `waterfall` / `parallel` / `serial` 四种分发模式。
5. **可逆副作用** —— 经 `ctx` 做的一切注册（事件监听、工具、定时器）都是副作用，**插件卸载时自动撤销**，不用写 `removeListener`/`clearInterval`。框架管不了的资源（网络连接等）用 `ctx.effect(() => cleanup)` 手动登记。

> ⚠️ **一个反直觉点**：**Cordis 并发挂载条目，顺序来自声明的服务依赖，不是配置文件里的先后排列。** 习惯"按顺序执行中间件"的人会在这里踩坑。

**seam（能力缝）——"一切皆插件"的结构基础**：每个能力缝拆成**只定义约定的接口包** + **一个或多个实现包**。典型例子：

```
packages/sandbox/sandbox        只定义 ctx.sandbox.confine + 词汇表，零后端依赖
packages/sandbox/sandbox-local  实现：Linux bwrap/Landlock、macOS Seatbelt、Windows ACL
```

**换实现 = 换 provider，消费方代码不变**（六边形架构的 port/adapter）。同类设计贯穿 `llm`、`session`、`storage`、`subagent`、`web-search`（deepseek / exa / perplexity）。

**组合规则：bundle → profile → patch**。运行中的 `dsh` 是一棵**按序叠加的插件树**：

```
bundle（组合包）  Cordis 配置项及其挂载代码的分发格式，自带 patch
profile           $DSH_HOME/profiles/<name> 里的具名组装，列出叠放的 bundle、树外插件、用户 cordis.patch.yml
```

叠加顺序（后者覆盖前者）：**各 bundle 按 profile 顺序 → profile 的 `cordis.patch.yml` → home 级 patch → `--patch` 命令行覆盖层**。一条 patch 按 `id` 定位条目并整体替换其 config，或插入新条目。

`dsh-base` 是 web/headless/sdk/acp 的共享第一层（模型适配器、工具、持久化、沙箱与审批、设置、凭据、遥测）；`dsh-web-app` 加浏览器应用，`dsh-headless` 加一次性运行器，`dsh-sdk-app` 加 JSON-RPC 服务器，`dsh-acp-app` 加 ACP 服务端。

**查实际组合树**：`dsh --profile web --dump-config`（`--dump-default-config` 只看 bundle 层）。打印出的任何条目都能被自定义 patch 替换。

**三个事件域**（官方把"选对事件域"列为大多数改动的第一个决定）：

| 事件域 | 性质 | 用途 |
|---|---|---|
| **会话事件**（`turn/*` `step/*` `system/message` `user/message` `assistant/message` `assistant/attempt` `tool/*`） | 追加到日志、经 `session/event` 广播的**持久事实** | 事实需跨重载存活时用它 |
| **Agent 事件**（`agent/*`） | 携带活跃 Agent 的**实时扩展点**（inbox、步骤、状态、请求、验证、续跑） | 观察或拦截进行中的工作 |
| **能力事件**（`fs/*` `tools/*` `telemetry/*`） | 给某个 seam 附加策略与适配器 | 不想引入循环 import 时 |

**轮次流程**：一个 **step** = 一次模型请求 + 它调用的工具；一个 **turn** = 零或多个 step，从领取首条输入时打开，到不再欠任何工作时关闭。

```
turn/start
  claim 下一条输入 + 一条排队消息
  组装 prompt 片段 + 工具 schema，投影运行时上下文
  → agent/pre-step（reject | enter，startsRequestSeries?）
step/start
  agent/request → prepareCall（取消则既不提交 system 也不提交 users）
  追加 user/message，按需记录 request/header、request/context
  由日志派生并冻结 model history
  llm/stream → agent/assistant-stream start / chunk* / end
  assistant/message | assistant/attempt
  tool/call* → tools/pre-execute → tools/execute → tools/post-execute → tool/result*
step/end
  仍有待发请求或新输入到达 → 领取下一个 step
  → agent/turn-stopping → turn/end
```

`AgentLoop` 在启动排队工作前等待**串行** `agent/created` 完成初始化，初始化失败会回滚创建。

**事件溯源会话日志**：append-only 的 `SessionEvent` 日志（内存 + jsonl/sqlite），是全部交互历史的**唯一事实来源**。因此恢复 / 分叉 / 检索 / 回放**共享同一份事件流**；Web UI 的 Trajectory 视图可按来源逐条查看系统提示词、CoT、每次工具调用与返回、子 Agent 调度、上下文注入。**这直接解决"Agent 跑偏了不知道第几步出错"的黑盒问题**，也支持快照回归测试。代价：日志只增不减，长期使用要关注存储增长。

---

## 4. 扩展性：三种哲学的正面交锋（选型最关键的一节）

### 4.1 扩展点覆盖对比

| 你想改什么 | OpenCode | pi | DeepSeek Harness |
|---|---|---|---|
| **加工具给模型调用** | Plugin `tool.definition` | `pi.registerTool()`（同名即覆盖内置） | `ctx.tools.register(defineTool({...}))`，schema 自动进系统提示词 |
| **拦截/改写工具调用** | `tool.execute.before/after` Hook | `tool_call` 事件（可 `{block:true, reason}`）/ `tool_result`（可修改） | `tools/pre-execute` / `tools/post-execute` 事件 |
| **改 system prompt / 消息** | `experimental.chat.system.transform`、`experimental.chat.messages.transform` | `before_agent_start`（注入消息、改系统提示词）、`context`（改消息）、`SYSTEM.md` 整体替换 | `ctx.systemPrompt` 服务、`agent/pre-step` |
| **改压缩策略** | `experimental.session.compacting` | `session_before_compact` / `session_compact`（可完全自定义） | `compaction/*` 包替换 |
| **换模型 provider** | 去 models.dev 提 PR（或插件扩展 provider） | `pi.registerProvider()` / `models.json` | 注册 `ctx.llm` 适配器 |
| **换 shell / 文件系统后端** | 插件层，较难（工具是内置的） | 扩展可覆盖内置工具 | 注册 `ctx.shell` / `ctx.fs` provider（**原生 seam**） |
| **换沙箱/隔离策略** | ❌ 无 OS 沙箱可换 | ❌ 无 | ✅ `ctx.sandbox` 后端（如社区 `sandbox-micro`） |
| **加斜杠命令** | 自定义 Markdown 命令 + `$NAME` 占位符 | `pi.registerCommand()` | `ctx.commands` |
| **后台任务 / 定时** | 有定时任务能力（产品层） | 扩展自行实现 | `ctx.jobs` |
| **改 UI** | TUI 主题 / Web 组件 | `ctx.ui`（select/confirm/input/notify/`custom()` 自定义 TUI、setStatus/setWidget）+ 自定义渲染器 | 驱动 `ctx.agents` 从 `session/event` 渲染；或 `dsh.client.inject` + `dsh.client.platform:"web"` |
| **加子 Agent** | 内置 `task` 工具 + 自定义 Agent（`.opencode/agents/`） | 官方示例有 `async-subagent/`，但需自己写 | `subagent` 包 + `dsh-agent-teams` 类插件 |
| **外部工具协议** | MCP（stdio/SSE/StreamableHTTP）+ LSP + codemode | MCP（较新版本内置，早期非内核设计） | `mcp` 包 + `dsh-mcp-apps` 类插件 |

### 4.2 三种哲学的代价

**OpenCode：钩子式 —— 在既有骨架上挂**
- ✅ 骨架现成，能力齐全，扩展只是"加点东西"
- ⚠️ 扩展跑在**高权限信任边界**内，能改 prompt、工具定义、执行结果——**只装可信插件**
- ⚠️ 底层能力（shell/fs/sandbox）是内置的，**换后端不如 dsh 干净**
- ⚠️ Effect 学习曲线陡（`yield*` / Layer / Context / Scope / Stream / 错误通道）

**pi：全开放 —— 把内核当乐高拆**
- ✅ 扩展面最宽、契约最小（默认导出工厂函数接收 `ExtensionAPI`），jiti 加载 **TS 免编译直接跑**，`/reload` 热重载
- ✅ 事件与 Agent 循环一一对应，从 `project_trust` / `session_start` 到 `tool_execution_start` / `tool_call` / `tool_result` / `turn_end` 全开放
- ✅ 事件处理器**可阻断、可修改、可注入**——权限系统就是"用 `tool_call` 事件自己搭"的
- 🔴 **扩展以你的完整系统权限运行任意代码**，官方明写"只安装你信任的来源"
- 🔴 项目级扩展依赖 Project Trust（`/trust`）
- 🔴 想要开箱功能（子 Agent 文件系统、Plan 模式、权限弹窗）得自己写或装别人的包

**dsh：组合式 —— 换实现不改源码**
- ✅ 契约小到能整个装进脑子：`export const name` + `export function apply(ctx)`，比多数 HTTP 框架中间件还小
- ✅ 本地开发不用打包：`--patch` 覆盖层插绝对路径即可，`dsh plugin --profile plugin-dev add ./pkg` 装进测试 profile
- ✅ `ctx` 注册自动清理，**不存在"装了卸不干净"**
- 🔴 **bundle/profile/patch/seam 是需要学的新心智模型**，且与 LangChain 生态不通用，绑定 Cordis 约定
- 🔴 **组合树全貌难一眼把握**：多层 patch 按 id 覆盖，必须 `--dump-config` 确认实际生效配置
- 🔴 插件运行在宿主进程内，权限由插件自行声明且**无强制隔离**；生态处预览期，供应链审查机制未成熟
- 🔴 打包有静默失败坑：`package.json` 缺 `dsh.bundle.patch` 仍会当普通依赖装上（只打警告、**不激活配置**）；`files` 白名单漏掉 `cordis.patch.yml` 会导致从 registry 安装**静默失败**

### 4.3 三段最小扩展示例（直观感受契约大小）

**OpenCode**（插件 Hook 形态）：
```ts
// 概念示意，完整 Hook 清单见 packages/plugin
export const MyPlugin = async ({ client, $ }) => ({
  "tool.execute.before": async (input, output) => { /* 拦截 */ },
  "experimental.chat.system.transform": async (input, output) => { /* 改 prompt */ },
  tool: { mytool: tool({ description, args, execute }) },
})
```

**pi**（默认导出工厂 + 事件）：
```ts
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent"
import { Type } from "typebox"

export default function (pi: ExtensionAPI) {
  pi.on("tool_call", async (event, ctx) => {
    if (event.toolName === "bash" && event.input.command?.includes("rm -rf")) {
      const ok = await ctx.ui.confirm("Dangerous!", "Allow rm -rf?")
      if (!ok) return { block: true, reason: "Blocked by user" }
    }
  })
  pi.registerTool({
    name: "greet", label: "Greet", description: "Greet someone by name",
    parameters: Type.Object({ name: Type.String() }),
    async execute(toolCallId, params, signal, onUpdate, ctx) {
      return { content: [{ type: "text", text: `Hello, ${params.name}!` }], details: {} }
    },
  })
}
```

**dsh**（name + apply + inject）：
```ts
import type { Context } from '@deepseek-ai/cordis'

export const name = 'hello-plugin'
export const inject = ['tools']          // 依赖就绪后才调 apply

export function apply(ctx: Context) {
  ctx.on('session/created', () => console.log('[hello-plugin] new session'))
  // ctx.tools.register(...) 注册的东西随插件卸载自动清理
  // 框架管不了的资源：ctx.effect(() => { const c = createConnection(); return () => c.close() })
}
```

> **一眼看出差别**：pi 与 dsh 的契约都极小（一个工厂函数 / 两个导出），OpenCode 的插件是"Hook 键值表"形态、覆盖面也不小但绑定了它自己的插件 API 与 Effect 生态。**pi 的扩展自由度最高（可覆盖内置工具、可自定义渲染、可自定义压缩），dsh 的可替换性最强（连沙箱/存储/循环都是 seam），OpenCode 的开箱完成度最高。**

---

## 5. 适用场景矩阵

| 场景 | OpenCode | pi | dsh | 备注 |
|---|:--:|:--:|:--:|---|
| 团队日常编码助手（开箱即用） | ⭐⭐⭐ | ⭐ | ⭐⭐ | OpenCode 能力最齐、文档最全 |
| 做自己的 Agent 产品底座 | ⭐⭐ | ⭐⭐⭐ | ⭐⭐⭐ | pi 代码最好读；dsh 抽象最正 |
| 深度改写 Agent 行为（改循环/压缩/权限） | ⭐⭐ | ⭐⭐⭐ | ⭐⭐⭐ | pi 事件全开放；dsh 可换 loop 实现 |
| 要 OS 级沙箱（不可信仓库/高敏感） | ❌ | ❌ | ⭐⭐⭐ | **唯一分水岭** |
| 多前端同源（终端+IDE+CI+远程） | ⭐⭐⭐ | ⭐⭐ | ⭐⭐⭐ | OpenCode HTTP-first；dsh profile 多形态 |
| 嵌入自己的工具链（SDK/RPC） | ⭐⭐ | ⭐⭐⭐ | ⭐⭐⭐ | pi RPC + SDK；dsh JSON-RPC/Python SDK/ACP |
| 长任务成本敏感 | ⭐⭐ | ⭐⭐⭐ | ⭐⭐ | pi prompt 最小（厂商口径 < 1000 token） |
| 可审计/可回放（要复盘"哪一步错"） | ⭐⭐ | ⭐⭐ | ⭐⭐⭐ | dsh append-only 日志 + Trajectory |
| 事件溯源 / 快照回归测试 | ⭐⭐ | ⭐⭐ | ⭐⭐⭐ | 同上 |
| 中文生态 / 插件市场 / IM 渠道接入 | ⭐ | ⭐ | ⭐⭐⭐ | dsh 中文文档 + qqbot/微信/飞书类插件 |
| 生产稳定性（不能接受 API 破坏性变更） | ⭐⭐⭐ | ⭐⭐⭐ | ⭐ | **dsh 0.1 预览，API 与宿主强相关** |
| 研究 Agent 架构 / 教学 | ⭐⭐ | ⭐⭐⭐ | ⭐⭐ | pi 结构清晰；OpenCode 有 V1/V2 双内核，**读代码要先分清哪套在跑** |
| 与现有 LangChain 生态共存 | ⭐⭐ | ⭐⭐ | ⭐ | dsh 绑定 Cordis，不通用 |

### 5.1 一个必须提前知道的坑：OpenCode 的 V1/V2 双内核

社区源码研读明确指出：**V1/V2 双内核并存**。生产主路径仍是 `packages/opencode/src/session/prompt.ts`（V1，1631 行）；V2 在 `packages/core/src/session/{runner,input,store,projector,context-epoch}`，靠 `event-v2-bridge.ts` 与 `config/v2-compat.ts`（449 行）缝合。

**读 `CONTEXT.md` / `specs/v2/*` 描述的东西，要去 V1 代码里核对是否真的在跑。** 还有 22 个文件在用 legacy wrapper。

> **选型含义**：如果你要为 OpenCode 写插件或做二次开发，**先确认你依赖的是 V1 还是 V2 的 API**——两套语义不同，V2 的 `Tool.make` 单执行器契约、`durable admission` 语义与 V1 不是一回事。这是选 OpenCode 做底座时最容易被低估的成本。

---

## 6. 风险与迁移成本

| 风险项 | OpenCode | pi | dsh |
|---|---|---|---|
| **版本稳定性** | v2.5.1 已发布，但 V1/V2 双内核并存、19 个 patchedDependencies（含 effect、9 个 `@ai-sdk/*`） | 迭代快，各资料版本号不一（0.75.5 / 0.80.2） | 🔴 **0.1 开发者预览**，插件 API 与宿主强相关，升级需重核 |
| **供应链** | `bunfig.toml` 设 `minimumReleaseAge = 259200`（只装发布满 3 天的版本，另配白名单）——**这点做得比多数项目好** | 扩展以完整系统权限运行，只装可信来源 | 插件在宿主进程内、无强制隔离；生态处预览期，**审查机制未成熟** |
| **沙箱缺口** | 🔴 无 OS 沙箱，`--yolo` / `--dangerously-skip-permissions` 一键放开全部权限 | 🔴 明确不内置沙箱，推荐系统级隔离 | ✅ 跨平台沙箱 + CPU/内存限制 + fail-closed |
| **数据出境** | 🔴 `/share` 走 opencode.ai 云，**链接 + secret 即可读完整会话（含工具输出与文件内容）**，需 `OPENCODE_DISABLE_SHARE` 或 `config.share:"disabled"` 关闭 | 取决于所接 provider（远程模型时上下文会发给服务商） | 同 pi，取决于 provider |
| **服务端暴露** | `opencode serve` 应默认监听回环；监听 `0.0.0.0` 必须设 `OPENCODE_SERVER_PASSWORD` 并限网络 | RPC 模式暴露时同理 | Web UI 默认 `127.0.0.1:3080`；Desktop 默认 19387 |
| **Prompt Injection** | 权限层只能拦截部分副作用；仓库文件/网页/MCP 数据都可能含恶意指令 | 同（扩展层自建权限更薄） | 同，但有 `guard` 包与 fail-closed 策略 |
| **长任务状态丢失** | Compaction 有损，需外部化到计划/Todo/文档 | 压缩策略可完全自定义（更可控） | `compaction/*` + 事件溯源可回放 |
| **模型兼容膨胀** | 🔴 模型专用 prompt / schema 转换 / 消息转换 / 工具组合**会持续膨胀**——多模型兼容不是免费抽象 | pi-ai 统一抽象，跨 provider 能力归一化 | `ctx.llm` seam，换适配器即换 provider |
| **工具数量 vs 能力** | 🔴 工具越多 prompt 越长、误选概率越高（它自己也在按模型过滤工具集） | ✅ 4 工具极简是这条的正面解法 | 标准模式工具全量（同样面临此问题）；极简模式刻意只留 2 个 |
| **心智负担** | Effect 学习曲线陡 | 最低（契约最小、TS 免编译、热重载） | 🔴 bundle/profile/patch/seam 新模型 + 组合树需 `--dump-config` |

### 6.1 成本与性能：现有公开数据怎么读

**唯一可用的横向数据**来自 Pydantic 2026-11-25 的 Harness-Bench SWE81 公告（81 个软件任务 × 8 模型），**厂商自测、单次运行**：

| Harness | 八模型平均分 | 单次平均成本 |
|---|---|---|
| Pax | 58.5 | $7.69 |
| **OpenCode** | **58.2** | — |
| deepagents-code | 57.6 | — |
| **pi** | **57.3** | **$6.47** |

> 🔴 **这组数必须克制地读**，理由有四：
> 1. **58.5 vs 58.2 vs 57.3 的差距（0.3–1.2 分）在单次运行里就是噪声**——Pydantic 自己也说"narrowly"。
> 2. **DeepSeek Harness 不在参测列表里**，本表对它无任何信息量。
> 3. **换评分器会翻盘**：Pax 在 Sol 上原版评分器是 51.0 vs Codex 49.8，宽松重评分后变成 64.7 vs 60.1——**结论依赖验收口径**。
> 4. 跨模型费用涉及不同计费来源，**不能与个人订阅额度直接换算**。
>
> **真正有信息量的只有一条**：**pi 在参测 harness 里最便宜（$6.47 vs Pax $7.69），分数低 1.2 分。** 如果你的任务对正确率不那么敏感而对 token 成本敏感，pi 的性价比更好——**但这是厂商口径的单次运行，别当基准。**

另有一个第三方独立研究（"Harness or Model?"）对相同模型的不同 harness 做配对评估，**两个主要对照的平均差异均未被统计上明确区分**。它不是上述厂商结果的复测，也不能否定厂商结果，但提醒你：**harness 效果随任务、模型、配置变化，别把一份榜单当结论。**

---

## 7. 推荐方案

### 7.1 决策树

```
你的核心诉求是什么？
│
├─ 「要一个能用的编码 Agent，团队上手」 ──────────────→ OpenCode
│    └ 但如果：跑不可信仓库 / 高敏感环境 ──→ 必须额外加容器/VM/低权限账户，
│                                            或改选 dsh（唯一自带沙箱）
│
├─ 「要做自己的 Agent 产品 / 深度改写行为」 ────────→ pi
│    ├ 团队愿意写 TypeScript 扩展 ──→ pi（自由度最高、心智负担最低）
│    └ 团队不想写扩展 ──────────────→ 回 OpenCode
│
└─ 「要做可配置替换一切的 Agent 平台」 ────────────→ DeepSeek Harness
     ├ 能接受 0.1 预览版 API 不稳定 ──→ dsh（抽象最正、可审计最强）
     └ 不能接受 ──────────────────────→ pi + 自己搭（可控性换现成度）
```

### 7.2 我的推荐（分场景，附"不该选"条件）

**首选推荐：OpenCode** —— 如果这是一个"选一个来用"的决策。
理由：能力最齐（权限/子 Agent/快照回滚/MCP/LSP/Skills/codemode）、生态最成熟、文档最完整、HTTP-first 让多前端与 CI 驱动都是原生能力、供应链做了 `minimumReleaseAge` 防护。
**不该选它的条件**：① 你需要 OS 级沙箱（它没有，且有 `--yolo` 一键全放开）；② 你要深度改写 shell/fs 后端或沙箱策略（这些是内置的）；③ 你不能接受 `/share` 默认走云（要显式关）。

**次选推荐：pi** —— 如果这是一个"选一个当底座"的决策。
理由：契约最小、事件与循环一一对应且可阻断/可修改/可注入、内置工具只有 4 个（这在"工具越多 prompt 越长误选越高"这条规律下是优势而不是缺陷）、TS 免编译 + `/reload` 热重载、JSONL 会话树支持原地分支、成本最低（厂商口径）。**代码结构是三个里最好读的。**
**不该选它的条件**：① 团队不愿写扩展（那它就是裸机）；② 需要开箱的权限弹窗/Plan/子 Agent；③ 扩展以完整系统权限运行且无沙箱——**只装可信来源**。

**观察推荐：DeepSeek Harness** —— 方向最对，但先别上生产。
理由：**唯一自带跨平台 OS 沙箱**、append-only 事件日志让 resume/fork/replay/search 共享同一事件流、Trajectory 视图直接解决"哪一步错"、seam 机制让换模型/换沙箱/换存储都是配置、四种运行模式（标准/PTC/极简/创造）+ 六个 profile 模板（web/headless/sdk/sdk-minimal/acp/desktop）覆盖交付形态最全、中文生态与 IM 渠道插件现成。
**不该选它的条件**：① **0.1 开发者预览，插件 API 与宿主强相关**，升级要重核兼容性；② bundle/profile/patch/seam 是新心智模型且组合树要 `--dump-config` 才看得清；③ 生态处预览期、供应链审查未成熟；④ 绑定 Cordis 约定，与 LangChain 生态不通用。
**建议姿势**：拿它做 PoC 验证沙箱与事件溯源价值，**同时把 pi 或 OpenCode 作为生产候选**，等 1.0 与 API 稳定再决策。

### 7.3 一个更省事的答案：分层组合

三者不是互斥的。如果你的目标是"**自己的 Agent 产品**"：

- **底座用 pi**（内核最小、扩展最自由、成本最低），需要 OS 级隔离时**在容器/VM 层解决**（pi 官方也是这个建议），而不是指望 harness 自带沙箱；
- **借鉴 dsh 的两个设计**（不引入它的依赖）：**append-only 事件日志作为唯一事实来源**（让 resume/fork/replay/search 共享同一事件流），以及**能力缝 = 接口包 + 实现包分离**（换模型适配器/换存储不改消费方代码）；
- **借鉴 OpenCode 的两个设计**：**工具输出裁剪 + head 摘要/tail 保留的两级压缩**（而不是一次性全量摘要），以及**独立 git-dir 快照**（回滚不依赖用户仓库 Git 状态）。

> 这套组合的价值在于：**pi 的极简内核给你自由度，dsh 的事件溯源与 seam 给你可审计与可替换，OpenCode 的两级压缩与独立快照给你长任务稳定性——三者的长处都不冲突。**

---

## 8. 证据与口径说明

| 结论 | 证据等级 | 来源 |
|---|---|---|
| OpenCode HTTP-first / Effect / 双引擎 / 两级压缩 / findLast 权限 / 独立 git-dir 快照 / V1-V2 双内核 | **B · 官方文档 + 社区源码研读**（未亲自跑源码） | opencode.ai/docs、GitHub 仓库结构、`anomalyco/opencode` 社区研读笔记 |
| OpenCode 232k star、v2.5.1 | **A · GitHub 页面实测**（2026-12-10） | github.com/anomalyco/opencode |
| pi 四包分层 / 4 工具 / Extension API / JSONL 会话树 / AGENTS.md 分层 / 无沙箱 | **B · 官方 docs + 社区源码研读** | pi.dev/docs、仓库 `docs/extensions.md`、`packages/coding-agent/docs/` |
| pi "系统提示词+工具定义 < 1000 token" | **C · 厂商/社区口径** | 官方主页与社区转述 |
| pi SWE81 平均分 57.3 / 成本 $6.47；OpenCode 58.2 | **C · 第三方厂商自测，单次运行** | Pydantic 2026-11-25 公告（**非独立复测**） |
| dsh Cordis 微内核 / seam / bundle-profile-patch / 三事件域 / 轮次流程 / append-only 日志 / 跨平台沙箱 / 四模式 / 六 profile | **B · 官方架构文档**（中文架构文档原文 + 文档站） | deepseekdocs.com/docs/learn/intro/architecture、`docs/architecture.zh.md` |
| dsh 0.1 开发者预览、2026-08-13 开源、MIT | **B · 官方 + 百科口径** | 官方站与百度百科 |
| dsh Star 数（"半小时破万""8/27 超 20 万"）、700+ 插件仓库 | **C · 转述口径，多来源不一致** | 百科与社区文章，**不可作为选型依据** |
| dsh 插件打包静默失败坑（缺 `dsh.bundle.patch` / `files` 漏 `cordis.patch.yml`） | **B · 官方教程 + 社区复现** | 官方 first-plugin 教程、社区分步教程 |

**本人未做的**：未克隆任一仓库、未跑任何 demo、未实测 token 成本与延迟、未验证 OpenCode V1/V2 哪套在生产跑。**所有性能/成本数字均为第三方口径，落地前必须自测。**
