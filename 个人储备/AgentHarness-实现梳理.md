# WorkBuddy / CodeBuddy 这类 Agent Harness 是怎么实现的

> 梳理日期：2026-12-01
> 资料来源：WorkBuddy 官方产品文档、CodeBuddy Code CLI 官方文档（均为公开资料），辅以对客户端界面功能的对应分析。
> 说明：本文区分「文档明确写明」和「基于界面/通用架构的推断」，推断部分会标注。

---

## 0. 一句话结论

**Agent Harness 不是「更聪明的模型」，而是套在模型外面的一整套运行时系统。**

模型只负责「下一步说什么 / 调什么工具」；真正让长任务跑得完、跑不偏、跑坏了能救回来的，是 Harness 提供的：

> 会话状态机 + 工具执行网关 + 上下文预算管理 + 权限沙箱 + 检查点/回退 + 调度器 + 多代理协作 + 结果交付层

WorkBuddy 是这套 Harness 的桌面/Team 形态，CodeBuddy Code 是同一套思路的 CLI 形态。两者共享大量概念（工作空间、技能、MCP、记忆、`.codebuddy/` 配置、Plan 模式、检查点）。

---

## 1. 先把边界划清楚：模型负责什么，Harness 负责什么

| 维度 | 模型（LLM） | Harness |
|---|---|---|
| 决策 | 理解意图、拆解步骤、决定调用哪个工具、生成回复 | 不产生智能，只提供「决策所依赖的上下文」和「决策落地的能力」 |
| 记忆 | 只看当前上下文窗口 | 负责会话历史、跨会话记忆、项目指令、RAG 资料注入 |
| 行动 | 输出 tool call 的 JSON | 真正执行文件读写、命令、网络请求，并做权限拦截 |
| 长任务 | 每轮只能看到眼前 | 负责目标循环、压缩上下文、定时触发、后台执行、子代理分身 |
| 安全 | 不知道什么是危险 | 沙箱、三态规则、审批弹窗、敏感信息脱敏、备份 |
| 出错 | 会跑偏、会幻觉、会循环 | 停止、回退、检查点、git worktree、验证闭环 |

**关键洞察**：长任务的瓶颈从来不是「模型不够聪明」，而是「上下文会满、工具会失败、用户会离开、改动会污染」。Harness 的绝大部分设计，都是在解决这四个问题。

---

## 2. 一次长任务到底经历了什么（完整链路）

### 阶段 0：任务创建 = 绑定运行边界

用户点「新建任务」那一刻，Harness 已经做了几件界面上看不见的事：

1. **创建独立工作空间**：每个对话对应一个独立任务，各自维护工作空间与上下文；未指定目录时系统自动创建独立工作目录。
2. **注入上下文**：项目指令、项目资料库（RAG）、个人记忆、已启用的技能描述、连接器/MCP 能力清单、`.codebuddy/` 下的 rules/agents/commands/CODEBUDDY.md。
3. **确定权限模式**：默认权限 or 完全访问；工作区是否可信（含 `.codebuddy` 配置目录时首次弹信任框）。
4. **确定执行形态**：普通任务 / Git worktree 任务 / 定时任务 / 项目任务 / 远程助理任务。

> 官方文档明确：项目任务创建时，「项目指令拼入模型上下文、项目资料库以 reference 形式进入、个人记忆拼入上下文」。这就是「界面配置 → 上下文注入」的直接证据。

### 阶段 1：需求澄清与规划（防止白跑）

- **Ask 模式**：只读不改，用来问清楚需求。
- **Plan 模式**：先补齐关键变量、输出可审阅方案，用户确认后才执行；可反复「调整计划」。官方文档的说法很直白：在几十秒内纠正方向，而不是等结果跑完才发现思路错了。
- **规格落盘**：CodeBuddy 最佳实践建议，大功能先让 Agent 用 `AskUserQuestion` 深挖细节，把完整需求写入 `SPEC.md`，**然后在干净的新会话里实现**。这是长任务里极其重要的一招：用文件替代对话记忆。

### 阶段 2：Agent Loop = 工具调用循环

核心循环就是三件事，但 Harness 在外面套了层层控制：

```
用户消息 → 模型决策 → 工具调用（经权限闸门）→ 观察结果 → 模型再决策 → ... → 输出回复
```

界面上看到的「正在分析数据」「正在生成报告」、可展开的中间步骤、工具截图/读图过程、MCP 连接进度（已连接数/服务总数）、图片视频生成进度，本质都是 **执行事件流** 被实时投影到 UI。

几个容易忽略的细节：

- **执行中可继续发消息**：新消息进入输入框上方的队列，当前一轮工具调用结束后按顺序处理；可编辑、删除、拖动排序，但不会打断正在进行的输出。这是一个「用户反馈不打断当前原子操作」的设计。
- **循环执行确认**：检测到可能陷入循环时，在工具调用执行前暂停，让用户选择继续或终止。这是防幻觉空转的硬刹车。
- **工具输出过大**：完整输出保存到 `tool-results/`，模型只收到截断内容和文件路径指针，按需读取。

### 阶段 3：长任务不崩的四件套

这是整个 Harness 最值钱的部分。

**① 上下文预算管理**

上下文包含每条消息、每个读取的文件、每个命令输出。接近饱和时模型会「遗忘」早期指令、错误率上升。手段：

- 自动压缩 + 手动 `/compact <指令>`（如「只保留 API 相关的改动」）
- 在 `CODEBUDDY.md` 里写压缩规则（压缩时始终保留改过的文件列表和测试命令）
- `/clear` 清上下文：任务切换时、同一问题纠正两次仍不对时
- 把探索交给子代理，文件读取不进主对话
- 分层 `CODEBUDDY.md`：根目录放通用规则，子目录按需加载；`.codebuddy/rules/` 支持 `paths` glob 条件触发
- 拒绝读取无关路径：`permissions.deny: ["Read(./**/dist/**)"]`
- LSP 代码智能替代全树 grep；worktree `sparsePaths` 只检出需要的目录
- 技能渐进披露：先只加载所有技能的名称/描述，选中后才加载全文

**② 目标循环 `/goal`**

这是「让它一直干到完成」的官方实现，机制相当工程化：

- 用 `/goal <条件>` 设定完成条件，立即开始一轮
- **每轮结束**由小模型（`lite` 槽位）评估器读当前 condition + 对话，返回三态：`ok` / `not-yet` / `impossible`
- `not-yet` 时把 reason 以 `isMeta=true` 的内部消息注入历史，主模型下一轮就能看到「还差哪几步」
- `impossible` 时立即清除目标，避免死循环
- 注入 `createdAt`，只评估该时间点之后的对话，防止「刚设置就被历史里的成功记录误判为达成」
- condition 上限 4000 字符，可写「or stop after 20 turns」做兜底
- 本质是对**会话级 prompt-based Stop hook** 的一层封装

**③ 定时 / 循环任务**

- `/loop [间隔] <指令>` 自动转 cron；每轮执行后 AI 自主决定下一轮提前/延后/结束
-  jitter：循环任务最多延迟周期 10%（上限 15 分钟），避免拥堵
- 循环任务 3 天自动过期；每会话最多 50 个；最小间隔 1 分钟；错过不补跑
- 会话级任务退出即消失；Web UI 可持久化到 `.codebuddy/scheduled_tasks.json`
- 任务默认归属创建它的会话；显式 `agentId` 才进专属任务会话
- WorkBuddy 客户端形态更完整：本地/项目/云端三种来源，云端沙箱离线也能跑，可推送到企业微信（仅 WebSocket 长连接），有完整运行记录与失败原因

**④ 子代理与并行**

- 子代理有独立上下文、独立系统提示、受限工具集；结果回传前经过「去毒」处理（改写仿冒的 system-reminder 等）
- 后台子代理用 `TaskOutput` 拿结果；并发上限默认 20，嵌套深度 5，每会话 spawn 预算 200
- Git worktree 给每个并行任务完全隔离的目录，分支命名 `workbuddy/{base}-{8位哈希}`，创建失败自动回滚
- Agent Teams 更进一步：team-lead + 多个独立 CodeBuddy 实例 + 共享任务列表 + 信箱消息系统（message/broadcast/shutdown_request/plan_approval_response），成员可自主认领任务，数据落在 `~/.codebuddy/teams/...` 和 `~/.codebuddy/tasks/...`

### 阶段 4：人工介入点（Harness 的刹车系统）

| 介入方式 | 发生时机 | 效果 |
|---|---|---|
| 停止 | 执行中任意时刻 | 中断当前执行，上下文保留，可改需求后继续 |
| 消息排队 | 执行中发新消息 | 不打断当前轮，结束后依次处理 |
| 权限确认弹窗 | 越界/高危操作前 | 展示操作类型、路径、拦截规则，可取消 |
| 循环确认 | 疑似死循环 | 继续 or 终止本次工具调用与请求 |
| Plan 确认 | 执行前 | 开始执行 / 调整计划 |
| 待确认状态 | 定时任务无人值守 | 任务停住，等用户回来 |

### 阶段 5：安全与回滚

- **权限模式**：默认权限（工作空间内自由，越界/高危询问） vs 完全访问（全局、少确认、高风险）
- **沙箱三态**：文件/命令/网络分别可设允许、询问、拒绝；远程 HTTP 默认询问，本地 HTTP 默认放行
- **自动备份**：默认开启，每轮对话同一文件首次修改前生成快照，共享 3000MB 上限
- **删除保护**：优先移入回收站；一次删除 ≥50 个需审批
- **敏感保护**：命中密钥/凭证时可选「允许加密访问」，上下文里走密文，输出时还原
- **工具管控**：按工具/MCP 服务启停，禁用后在调用前拦截
- **检查点**：每个用户提示创建一个检查点，跨会话持久，30 天清理；支持仅对话/仅代码/两者一起回退。**注意：只跟踪文件编辑工具，bash 命令和外部改动不跟踪**——这是很多人踩的坑

### 阶段 6：交付与验收

右侧结果区不是装饰，是 **artifact store + diff viewer**：

- 产物（文档/表格/PPT/报告）、网页（内置浏览器多页签）、工作空间文件（文件树）、变更（本次任务的文件修改）
- 操作：打开文件夹、默认应用打开、添加到对话作为引用、复制路径、另存为、上传云端/腾讯文档/ima/乐享
- 对话侧支持回退、编辑消息后重跑、刷新最后一条回复；**每一步都会弹确认框列出受影响的产物版本**（回退至某版本 / 回退至历史版本 / 将被删除 / 保持当前版本）
- 产物分享：链接、微信、企业微信；项目任务流转会把产物 + 进度摘要 + 自定义字段打包移交

### 阶段 7：跨会话延续

- 会话历史保存在本地，可 `--continue` / `--resume`，任务列表按状态筛选、可继续追问
- 记忆：每晚从会话抽取事实、偏好、人物关系、跟进事项；注入系统提示词 + 支持会话历史检索；用户可编辑删除关闭
- CLI 侧分层记忆：`~/.codebuddy/CODEBUDDY.md`（用户）、`~/.codebuddy/rules/*.md`（用户规则）、项目 `CODEBUDDY.md`、`.codebuddy/rules/*.md`、`CODEBUDDY.local.md`；Auto Memory 的 `MEMORY.md` 前 200 行自动加载；Typed Memory 分 user / feedback / project / reference 四类
- 长会话压缩后，回退菜单只保留压缩后的提问——这是有意设计，不是 bug

---

## 3. 界面功能 → 内部机制映射表（重点）

这张表直接回答你「参考界面设置的功能梳理」的需求。

| 界面上看得见的东西 | 背后对应的 Harness 机制 |
|---|---|
| 左侧任务列表、分组、置顶、状态标记 | 会话状态机（进行中/已完成/失败/待处理/规划中/已归档）+ 持久化存储；状态按「待确认 > 已完成未读 > 失败 > 进行中」聚合显示 |
| 搜索任务/分组/产物/资料库 | 统一索引层；全局搜索跨任务、文档、产物、RAG 资料库 |
| Agent / Plan / Ask 三种模式 | 工具权限与行为策略的预设：全执行 / 先规划后执行 / 只读问答 |
| 输入框 `@` 引用、拖拽文件、粘贴截图、语音输入 | 上下文装配器：把非结构化输入转成模型可消费的上下文片段 |
| 执行中追加消息进入队列 | 消息调度器：当前工具调用原子期内不打断，轮次结束后按顺序消费 |
| 对话区的阶段说明、可展开中间步骤、工具截图 | 执行事件流（流式输出到 UI） |
| MCP 连接进度、已连接/未连接分组 | MCP 客户端管理器 + 能力发现；临时事件不写入历史消息 |
| 技能市场、专家中心、连接器 | 能力扩展包 + 渐进披露（先名称描述，命中后加载完整内容） |
| 回退 / 编辑消息 / 刷新回复 | 检查点系统 + 产物版本管理 + 会话树分叉 |
| 权限状态按钮、安全中心 | 策略引擎：文件/命令/网络三态规则、工具管控、敏感保护、删除保护、审计 |
| 定时任务页面、运行记录、立即运行 | 调度器 + 身份继承 + 并发占位 + 失败重试 + 通知通道 |
| 项目（指令/专家/技能/连接器/资产） | 共享上下文注入层；资料库以 RAG 进入任务 |
| 项目任务「流转」 | 上下文打包：产物 + 进度摘要 + 附件 → 新会话 |
| 记忆设置页 | 定时抽取 + 检索/注入 + 用户可控编辑 |
| Git 分支选择器、Worktree 开关 | 工作区隔离与分支生命周期管理 |
| 结果区四个页签 | 产物存储 + 内置浏览器 + 工作区文件浏览 + diff 视图 |
| 助理（微信/企微/飞书远程） | Channel Adapter + 来源校验 + 高风险二次确认 |
| 循环执行确认弹窗 | 死循环检测器 + 前置拦截 |
| 停止按钮 | 执行中断，保留上下文 |

---

## 4. 长任务真正难的七个问题，以及它们的解法

| 难题 | 表现 | Harness 的解法 |
|---|---|---|
| **上下文有限** | 读到一半忘了开头要求，越跑越蠢 | 压缩/清空、分层指令、子代理隔离探索、规格写盘、稀疏 worktree、按需技能 |
| **方向跑偏** | 跑了半小时发现理解错了 | Plan 模式先确认、AskUserQuestion 采访、`SPEC.md` 落盘、目标评估器每轮判定 |
| **死循环 / 空转** | 反复调同一个工具，token 烧光 | 循环检测前置确认、`impossible` 三态判定、超时/轮数预算、停止按钮 |
| **改坏文件** | 批量改错、删错 | 检查点、自动备份、沙箱三态、删除保护、git worktree、产物版本回退 |
| **并行冲突** | 两个 Agent 改同一个文件 | Worktree 文件系统级隔离、共享任务列表、文件所有权划分、Agent Teams 消息协调 |
| **用户不在场** | 任务要等确认、电脑关机 | 定时任务预置完全访问、云端沙箱、运行记录、失败原因、手机/企微通知 |
| **跨会话失忆** | 每次都要重复交代背景 | 分层 memory、Typed Memory、项目指令、RAG 资料库、会话恢复 |

---

## 5. 如果自己实现一个最小可用版本

按优先级排，别一上来就搞多智能体辩论。

### 第一优先级：把「工具回路 + 检查点 + 权限闸门」做扎实

```python
while True:
    msg = queue.pop_or_wait()          # 支持执行中排队、不打断当前原子操作
    ctx = assemble_context(            # 工作空间 + 项目指令 + 记忆 + 按需技能
        session, workspace, memory, skills
    )

    if need_plan(msg):
        plan = ask_model_for_plan(ctx)
        if not user_approves(plan):
            continue

    for step in plan:
        call = model.decide(ctx, step)         # 只产出 tool call 意图
        if not policy.allow(call):             # 三态规则：allow / ask / deny
            call = ask_user(call)
            if call is None:
                continue
        snapshot.before(call)                  # 检查点 + 文件快照
        result = tools.execute(call)           # 真正落地
        ctx.append(call, result)
        emit_event_to_ui(call, result)         # 流式事件，供界面展示

    verdict = evaluator.check(ctx, goal)       # 小模型，三态
    if verdict.ok:
        deliver_artifacts()
        break
    if verdict.impossible:
        report_blocked()
        break
    ctx.append_meta(verdict.reason)            # 把「还差什么」喂给下一轮
```

### 第二优先级：数据模型

```
Session      { id, workspace, status, parent, createdAt }
Message      { id, sessionId, role, content, refs[], isMeta }
ToolCall     { id, name, args, policyDecision, resultRef, timestamp }
Artifact     { id, path, version, derivedFromMessageId }
Checkpoint   { id, sessionId, fileSnapshots[], beforeMessageId }
TaskSpec     { id, prompt, schedule, scope, permission, notify }
```

### 第三优先级：上下文预算

给每次模型调用算 token 预算，超限时按优先级裁剪：系统规则 > 当前任务指令 > 最近 N 轮 > 工具结果摘要 > 历史对话。工具输出超过阈值就落盘给路径指针。

### 第四优先级：调度与隔离

- 调度器：队列 + 并发占位 + jitter + 失败重试 + 错过不补跑
- 隔离：每个任务一个工作目录；代码任务直接上 git worktree
- 扩展：MCP 做工具标准化，Skill 做流程封装，Hook 做确定性控制（不依赖模型自觉）

### 别先做的

多智能体辩论、自动美化排版、花哨 UI。这些是锦上添花，解决不了「跑偏」和「跑不完」。

---

## 6. 事实与推断的边界

**文档明确写明的**：三种工作模式、消息排队、循环确认、检查点规则、权限三态、自动备份、定时任务的全部配置项与限制、`/goal` 评估器机制、`/loop` 的 jitter 与过期、子代理并发上限、Agent Teams 消息类型与存储路径、技能渐进披露、记忆分层与 Typed Memory、worktree 分支命名。

**基于界面与通用架构的推断**（本文中出现时未逐条标注，请按推断看待）：

- 内部具体的数据结构、事件总线实现、状态机字段命名
- 上下文压缩的具体算法与阈值
- 「产物版本管理」与「检查点」在底层是否共用同一套存储
- 定时任务调度器是否复用同一个 daemon 进程（文档提到 daemon 接管 durable 调度，但客户端侧实现未公开）

**确认不了也别猜的**：模型选择策略、内部 prompt 细节、云端沙箱的具体隔离技术。

---

## 7. 官方资料索引

### WorkBuddy 产品文档
- 简介：https://www.workbuddy.cn/docs/workbuddy/Overview
- 创建任务：https://www.workbuddy.cn/docs/workbuddy/Create-Task
- 任务管理：https://www.workbuddy.cn/docs/workbuddy/Task-Management
- 任务对话：https://www.workbuddy.cn/docs/workbuddy/Conversation
- 结果查看：https://www.workbuddy.cn/docs/workbuddy/Results
- 新建任务栏（模式/技能/权限）：https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Task-Bar
- 权限与沙箱：https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Permission-Modes
- 记忆：https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Memory
- 定时任务：https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Automation-Guide
- 项目：https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Project
- 技能：https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market
- Git 集成与并行开发：https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Worktree-Task
- 助理（远程任务）：https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Assistant

### CodeBuddy Code CLI 文档
- 检查点：https://www.workbuddy.cn/docs/cli/checkpointing
- Hooks 入门：https://www.workbuddy.cn/docs/cli/hooks-guide
- 目标循环：https://www.workbuddy.cn/docs/cli/goal
- 定时任务：https://www.workbuddy.cn/docs/cli/scheduled-tasks
- 子代理：https://www.workbuddy.cn/docs/cli/sub-agents
- Agent Teams：https://www.workbuddy.cn/docs/cli/agent-teams
- 记忆管理：https://www.workbuddy.cn/docs/cli/memory
- 大代码库配置：https://www.workbuddy.cn/docs/cli/large-codebases
- 最佳实践：https://www.workbuddy.cn/docs/cli/best-practices
- 目录结构：https://www.workbuddy.cn/docs/cli/codebuddy-dir
