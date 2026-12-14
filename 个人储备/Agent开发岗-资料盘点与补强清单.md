# Agent 开发岗 · 资料盘点与补强清单

> 盘点日期：2026-12-01（2026-12-01 二次修订：按"公司实战项目 vs 个人原理工程"重新分层）
> 范围：`personal-ai-engineering` 全仓库
> 视角：Agent 开发岗面试备战（不是泛 AI 岗），按"面试官会怎么追问"组织。

---

## 0. 结论摘要

**项目分两类，叙事必须分清：**

| 类别 | 工程 | 定位 |
|---|---|---|
| **公司实战项目** | `ai-rag-dify` | 真实落地：Dify 平台上的文档解析（MinerU 链路）+ RAG（上传/切分/质量闸门/检索校验） |
| **个人原理工程** | `harness-java`、`ai-agent-harness-alibaba`、`ai-rag-self-engineering` | 为搞懂原理亲手实现：Agent 运行时 / 多智能体平台 / 自研 RAG 全链路 |

| 维度 | 评级 | 一句话 |
|---|---|---|
| 实战项目 | ★★★★☆ | Dify 平台真实落地，文档解析+RAG 亲手做，够写进简历主栏 |
| 个人工程硬核度 | ★★★★★ | 手写 Agent Harness + 企业级多智能体平台，报文级深度 |
| 理论文档 | ★★★★☆ | 认知框架 6 篇 4367 行，够撑追问 |
| RAG 链路（个人） | ★★★★★ | ownrag 21 篇 + 37 张面试卡片，直接可背 |
| 面试题库 | ★★☆☆☆ | 只有一个 152 行 index.html，严重单薄 |
| 评估体系（eval） | ★★★★★ | 双侧闭环：RAG 黄金集 50 题基线 47/50；agent 任务集 12 题基线 12/12（离线），live runner 就绪 |
| 叙事线 | ★★★☆☆ | 两条线已分清（实战+原理），但缺 30 秒整合稿（见 §3） |

**底子比多数候选人厚。实战有落地、原理有手写，两头都能答到模块级——差的只是组织 + 两块硬缺口（eval、题库）。**

---

## 1. 资产盘点

### 1.1 公司实战项目 —— Dify 平台（文档解析 + RAG）

**位置**：`ai-rag-dify/`

这是**真实做过的项目**，简历主栏就写它。你负责的部分：

- **文档解析链路**（`01-minerU-block/`）：MinerU PDF→Markdown 解析、append 改进与标题处理、按期切分、dataset 创建、文档/子块上传、**质量闸门（09_quality_gate）**、**检索校验（10_validate_retrieval）**
- OCR 侧（`02-ocr/`）有实际工作记录
- Dify / RAGFlow 上传器（`03-dify-uploader/`、`04-ragflow-uploader/`）：API 对接脚本
- 沉淀文档（`00_doc/`）：切分质量治理（空块与一句话块）、向量化准确性校验、RAG 线上幻觉排查归因分叉方法论、MinerU 复杂 PDF 识别优化方案与选型分析

**面试用法**：这是"我做过生产 RAG"的证据。追问"切分怎么做的、解析质量怎么保证、检索效果怎么验证"都有真实答案 + 沉淀文档兜底。

**注意口径**：公司项目细节受保密约束，对外只讲方法论与职责范围，不泄露内部数据/架构。

### 1.2 个人原理工程 · 编排执行层 —— 手写 Agent Harness

**位置**：`ai-agent-harness/harness-java/`（JDK 1.8 + Spring Boot 2.7.18，OkHttp 手写 HTTP 薄客户端，无任何模型 SDK）

模块清单（README 模块映射表已核实）：

- 主循环：`MainLoop.java`（Think→Act→Observe）+ `StatefulMainLoop.java`
- Provider 层：`OpenAiCompatProvider` / `ClaudeProvider` / `ProviderFactory`（裸 HTTP + Jackson）
- 工具系统：`ToolRegistry`（含 `dispatchParallel` 并发分发）、Filesystem / Shell 工具
- Session：`SessionManager`（session.json + messages.jsonl + checkpoint.json）
- 成本：`CostTracker` ｜ 追踪：`Tracer`（JSONL Span）
- 上下文：`ContextCompactor`（阶梯降级）
- 中间件：`MiddlewareChain`（审批机制）
- Subagent：隔离上下文 + 工具裁剪 + 超时
- 多智能体：`MultiAgent`（Orchestrator 规划 → 并发 Worker → 汇总）
- 记忆：`MemoryManager`（文件持久化五类记忆）｜ 防死循环：`SystemReminders`
- Web 层：REST + SSE 流式（turn_start / tool_call / token_delta / compaction / done）
- 测试：22 例（`mvn test`）

**面试用法**：回答"agent loop 怎么设计的、工具并发怎么处理、上下文爆了怎么办"能答到代码级。定位是**原理工程**，叙事里它是"为了搞懂框架背后做了什么，我自己实现了一遍"。

**弱点**：Java 栈。国内 agent 岗主流是 Python（LangChain/LangGraph），需准备"为什么用 Java 手写"的口径（课程原版是 Python，Java 平移验证对运行时机制的理解不依赖语言；Python 侧 LangChain 学习代码在 `ai-study-labs/20_learn/langchain/`，深度不成比例，需补强）。

### 1.3 个人原理工程 · 平台化层 —— 企业级多智能体平台

**位置**：`ai-agent-harness-alibaba/`（Spring AI Alibaba + ReactAgent，前后端分离）

- 智能体 / 工具 / 模型管理 + **MCP 配置**
- 工作空间四种协同：路由 / 串行 / 并行 / 主管
- HITL 人工在环、SSE 流式、成本追踪、链路追踪、技能商店

**面试用法**：证明"不止会玩具 demo，能做平台化"。MCP 在平台里有落点，但只是"平台支持 MCP 配置"，不是"我研究过 MCP 协议本身"——见缺口 G2。

### 1.4 个人原理工程 · RAG 数据链路层 —— ownrag 自研工程

**位置**：`ai-rag-self-engineering/`

- `公众号系列/`：21 篇对外整合稿（00 总览 / 01 全景 / 02 文档解析 6 篇 / 03 向量化 3 篇 / 04 检索 3 篇 / 05 重排序 / 06 评测集 / 07 生产排查 3 篇 / 08 优化方案 / 09 工程落地 / 10 视频精读）
- `内部资料/07-面试问答卡片.md`：**37 张可背诵卡片**，含"问 → 答 → 指代码"三段式、口径红线（哪些数字能说哪些不能说）、30 秒自我介绍版
- `内部资料/08-白板讲解脚本.md`：白板讲解用

**面试用法**：Agent 岗几乎必考 RAG。37 张卡片是全套资料里**组织度最高**的一份，直接可背。**关键定位**：ownrag 与公司 Dify 项目方法论同构（解析→切分→索引→检索→重排→闸门→评测），叙事里它是"把公司项目里用 Dify 做的链路，自己实现一遍验证理解"——不是另起炉灶。

### 1.5 理论文档层 —— 认知框架

**位置**：`ai-rag-dify/00_doc/01-认知框架/`（共 4367 行）

| 文档 | 行数 | 用途 |
|---|---|---|
| Agent-Harness-LLM报文全链路拆解.md | 1723 | 报文级深挖，追问到协议层时的弹药 |
| Harness-详细设计与项目落地.md | 641 | 设计文档主参考 |
| Agent-详细设计与项目落地.md | 575 | Agent 设计主参考 |
| AI治理与护栏-分层设计与上线准入清单.md | 544 | 治理/护栏题（2026 高频） |
| LLM-Agent-Harness-三层认知深度解读.md | 452 | 认知框架总纲 |
| AI工程能力补强手册.md | 432 | 补强路线图 |

另有 `00_doc/02-平台工程/`（2439 行）：RAG 线上幻觉排查归因分叉方法论、WorkBuddy 工程化实现思路、机制拆解——实战侧的沉淀文档。

**面试用法**：回答"你怎么理解 agent / RAG 怎么保证质量"这类开放题的深度来源。

### 1.6 题库层 —— 严重单薄

**位置**：`ai-study-note/courses/exam/index.html`（152 行 / 23KB，仅"专项""期数"两级入口）

README 声称有"专项、期数、综合测试与架构图"，实际落地只有一个 index.html 壳。**全套资料里最弱的一环**，且是唯一"按面试题型组织"的资产。

### 1.7 与 agent 岗无关、勿上简历的部分

`ai-tools/` 大部分（JVM 诊断、批量改名、货币列表、抖音/B站下载等）、`ai-rag-ollama/`（本地玩具实验）、`ai-study-labs/20_learn/` 的 pytorch/paddle/paddlex 等传统 ML 学习代码。塞简历会稀释浓度。

---

## 2. 缺口清单（面试官刀往哪儿捅）

| # | 缺口 | 严重度 | 说明 |
|---|---|---|---|
| G1 | **Agent 评估体系（eval）** | ✅ 已闭环 | RAG 侧：ownrag-java 黄金集 50 题 + 首轮基线 47/50（实测，2026-11）。**Agent 侧（2026-12-02 落地）**：harness-java `src/main/resources/eval/agent-tasks.json` 12 题端到端任务集（读/写/编辑/命令/多步/并行/护栏/错误恢复/零工具/预算终止），离线回归 runner（脚本 Provider 重放期望轨迹，`mvn test` 免 key 跑）**基线 12/12**，报告落 `eval-output/`；真实模型实测 runner 就绪（`AGENT_EVAL_LIVE=true mvn test -Dtest=LiveAgentEval`，软轨迹 + 硬关键词/状态断言） |
| G2 | **MCP / 工具协议专题** | 🟡 中 | 平台支持 MCP 配置 ≠ 研究过协议。缺：MCP 握手流程、与 function calling 差异、server/client 架构、A2A |
| G3 | **Python 生态短板** | 🟡 中 | 手写 harness 是 Java；LangChain 学习代码偏教程级。需准备 Python 侧口径或补一份 LangGraph 实践笔记 |
| G4 | **面试题库单薄** | 🟡 中 | 152 行壳 vs 需要的"八股 + 项目深挖 + 系统设计"三层题库 |
| G5 | **叙事线整合稿** | 🟡 中 | 实战线（dify）和原理线（harness/alibaba/ownrag）素材都在，缺一段把它们串起来的 30 秒稿（见 §3 模板） |
| G6 | **视频精读未串成系列** | 🟢 低 | ownrag 10-视频精读有素材但未成体系，通勤复习用 |

---

## 3. 30 秒面试叙事线（模板，背熟）

> "我的经历分两层。**实战层**：在公司 Dify 平台上负责文档解析和 RAG 链路——MinerU 解析 PDF、按期切分、上传子块、质量闸门、检索校验，整条链路亲手落地过，也沉淀了切分质量治理和线上幻觉排查的方法论。**原理层**：为了搞懂框架背后到底做了什么，我自己实现了三样东西——一个 Java 版 Agent Harness（无模型 SDK、OkHttp 裸 HTTP，MainLoop 六机制全部手写，22 例测试）、一套基于 Spring AI Alibaba 的多智能体管理平台（路由/串行/并行/主管四种协同 + MCP 配置）、以及一条自研 RAG 全链路。**所以'Dify 替我做了什么'和'这些东西自己写一遍是什么原理'，我两头都能答到模块级。**"

口径纪律（来自 ownrag 卡片 C01/C02，直接沿用）：

- ownrag 是个人工程，不写进公司项目清单；讲 ownrag 时点明"与公司项目方法论同构，是验证理解"
- Harness 补编排执行层，ownrag 补数据链路层，六机制在 ownrag 是承接不是重设计
- 公司项目细节受保密约束，只讲方法论与职责范围
- 不编数字：设计文档指标标【设计】/【待实测】，只说实测过的（bge-m3 1024 维、rerank 区分度 0.9888 vs 0.0、8/8 召回 + 2/2 拒答）

---

## 4. 补强行动清单（按性价比排序）

| 优先级 | 动作 | 产出物 | 建议落点 |
|---|---|---|---|
| P0 | ~~给 ownrag 补 eval~~ **已完成**（2026-11-22 黄金集 50 题 + 基线 47/50，见 §2 G1） | `ownrag-java/src/main/resources/eval/golden-set.json` | 已落地 |
| P0 | ~~给 harness-java 补 agent eval~~ **已完成**（2026-12-02：12 题任务集 + 离线 runner 基线 12/12 + live runner，详见 §2 G1） | `harness-java/src/main/resources/eval/agent-tasks.json` + `src/test/.../eval/` | 已落地 |
| P0 | 扩**面试题库**：agent 专项八股（MCP/eval/护栏/多智能体）+ 项目深挖题（dify 实战 + 原理工程对照）+ 系统设计题（"设计一个客服 agent"） | `ai-study-note/courses/exam/` 重构为多文件 | study-note |
| P1 | 写 **MCP 专题笔记**：握手流程、tools/resources/prompts 三类能力、与 function calling 差异、结合 alibaba 平台的 MCP 配置实战 | 一篇 认知框架 级文档 | `ai-rag-dify/00_doc/01-认知框架/` |
| P1 | 补 **Python 侧口径**：LangGraph 实践笔记（对照 harness-java 的 MultiAgent 讲"同样的编排换个语言怎么写"） | 一篇对照笔记 | `ai-study-labs/20_learn/langchain/` 旁 |
| P2 | ownrag **10-视频精读** 串成复习系列（已有素材） | 视频系列 | `ai-rag-self-engineering/公众号系列/10-视频精读/` |
| P2 | 全仓库资料挂 **agent 岗索引页**（本文件即 v1） | 索引文档 | 仓库根 |

---

## 5. 文件速查（现有资产 → 面试场景）

| 面试问题 | 去哪翻 |
|---|---|
| "做过什么真实项目？" | `ai-rag-dify/01-minerU-block/`（解析链路）+ `00_doc/02-平台工程/`（方法论沉淀） |
| "切分怎么做的、解析质量怎么保证？" | `01-minerU-block/09_quality_gate.py` + `00_doc/切分质量治理-空块与一句话块.md` |
| "检索效果怎么验证？" | `01-minerU-block/10_validate_retrieval.py` + `00_doc/如何校验向量化内容准确性.md` |
| "线上幻觉怎么排查？" | `00_doc/02-平台工程/RAG线上幻觉排查-归因分叉方法论.md` |
| "agent loop 怎么设计？" | `ai-agent-harness/harness-java/loop/` + 认知框架《Agent-Harness-LLM报文全链路拆解.md》 |
| "工具并发怎么处理？" | `ToolRegistry.dispatchParallel` + `MainLoop.executeToolsParallel` |
| "上下文爆了怎么办？" | `compactor/ContextCompactor.java`（阶梯降级） |
| "多智能体怎么协同？" | `multiagent/MultiAgent.java` + alibaba 平台四种工作空间模式 |
| "怎么做平台化？" | `ai-agent-harness-alibaba/`（管理/工具/模型/MCP/HITL/成本/追踪） |
| "RAG 全链路（原理）？" | ownrag 公众号系列 00–09 + 37 张面试卡片 |
| "怎么保证效果？" | ownrag 06-评测集 + harness-java `eval/agent-tasks.json`（12 题基线 12/12） |
| "MCP 了解多少？" | alibaba 平台 MCP 配置【缺口 G2：专题待补】 |
| "AI 治理/护栏？" | 《AI治理与护栏-分层设计与上线准入清单.md》 |
| "自我介绍/项目口径？" | ownrag 卡片 C00/C01/C02 + 本文 §3 |

---

## 6. 三个前置警告的处理口径（2026-12-02 落地）

> 背景：AI 部分进简历前的三个前置条件。处理方式 = 每条配一段可背口径 + 明确"什么已解决、什么还没"。

### W1 · eval 软肋 —— ✅ 已闭环（双侧）

**现状**：RAG 侧 eval 实测闭环（ownrag-java 黄金集 50 题，基线 47/50）；agent 侧 2026-12-02 落地——harness-java 12 题端到端任务集 + 离线 runner 基线 12/12 + live runner。两侧都有"跑出来的基线"，不再是设计文档里的【待实测】。

**口径（被问"你怎么证明一次改动让 agent 变好了"）**：

> "我建了两层评测。RAG 侧是黄金评测集：50 题，42 人工出题 + 8 直击回归，判定三档——期望词全含、拒答必须拦下、直击掉链即判坏，首轮基线 47/50，3 个 fail 全是真实缺陷，每个都对应一个具体修复。Agent 侧有两处：harness-java 12 题端到端任务集（离线回归基线 12/12）；AI 低代码开发平台（ai-agent-driven-dev）也落了主动评测轨——题目集 + 批量跑题 + 关键词判定 + 执行记录，与平台记忆系统的 BadCase 被动采集互补。所以我说'改动变好了'不是感觉，是评测集上的前后对比。"

**红线**：live 实测基线（真实模型跑分）还没跑过——跑之前不说"实测 X/12"，只说离线回归 12/12。

### W2 · Java 栈口径 —— "为什么不用 Python/LangChain 手写"

**口径**：

> "课程原版是 Python，我平移到 Java 手写了一遍。选 Java 不是偏好，是验证命题：**运行时机制的理解不依赖语言**——MainLoop 的六机制（工具并发、上下文压缩、检查点、中间件审批、子代理隔离、成本追踪）用 OkHttp 裸 HTTP + Jackson 实现，没有任何模型 SDK，说明我对协议层的理解是自己的，不是框架封装给我的。国内 agent 岗主流是 Python，我为此补了 LangChain 学习代码，但那条线是学习级、和手写 harness 深度不成比例——我如实区分两者，不混着讲。"

**红线**：不吹 Python 生态熟练度；LangChain 那条线只说"学习代码"，不说"实践"。

### W3 · 保密红线 —— 简历 AI 段落已复核

**现状**：简历（`personal-investment-notes/01-个人简历/00-完整简历-精修版.md`）的 AI 智能服务平台段落已复核：只写方法论与职责范围（六路选型复盘、MinerU 解析改造、入库口径、度量定义），无内部数据 / 客户名 / 架构细节。三类应用（智能客服 / 知识检索 / 政策解读）属产品级表述，可公开。

**红线**：面试口述同样口径——公司项目只讲"我负责什么、怎么做的、什么方法论"，不展开平台内部实现；追问细节时用"保密约束，具体实现不便展开，但方法论是……"接住，然后立刻切回方法论。
