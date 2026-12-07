# 07 · Dify 1.5.0 知识库召回测试 + Langfuse 接入实战

> **本篇定位**：两张网，各管一件事——
> **召回测试网**回答"检索得准不准"（离线、可量化、进 CI）；
> **Langfuse 追踪网**回答"哪一步慢了 / 哪一步丢了数据"（在线、可视化、反哺测试集）。
> **版本基线**：**生产 = Dify 1.5.0**（本文全部接入步骤以此为准）｜ **学习 = Dify 1.20.0**（用于验证新特性，不与生产混用）｜ Langfuse **v4**（自托管物理机）
> **业务场景**：电力政策解读 RAG ｜ **部署形态**：本地物理机私有化，数据不出内网

---

## 0. 版本基线与照抄前必看

**两个环境各司其职，本文只讲生产 1.5.0**：

| 环境 | Dify 版本 | Trace 实现 | Langfuse 接入方式 |
|---|---|---|---|
| **生产** | **1.5.0**（2025-06-25） | `langfuse~=2.51.3` 核心直接依赖，走旧版 REST ingestion | 按本文 Part B（`dual` 模式） |
| **学习** | **1.20.0**（2026-11-18） | 9 个 workspace trace 插件包 + `dify-trace-sdk`，走 OTLP | 走官方 OTLP 路径，不套用到生产 |

两版源码实证见 `02-技术选型与组件/03-Dify第三方插件与依赖选型清单.md`。**原文里"1.20.0 原生支持 Langfuse v4"是学习环境的结论，生产的 1.5.0 不适用**——两边的 Trace 通道根本不是一套实现。

照抄原文前另外两处要注意：

| 原文说法 | 核实结果 | 本文处理 |
|---|---|---|
| "在 Dify 的 `.env` 里加 `LANGFUSE_PUBLIC_KEY` 等全局环境变量即可" | **不生效**。Dify 官方路径是**按应用配置**（Monitoring → Tracing app performance），`.env` 那几项只是备查 | 按应用级配置写，`.env` 方案标注为无效 |
| "自托管 Langfuse 直接用 v4 就行" | 生产 1.5.0 走旧版 REST ingestion（`/api/public/ingestion`），v4 默认 `events_only` 会**直接丢弃**旧接口数据，Celery 还照样打印 success | 部署 v4 时必须改 `dual`，见 §8 |

> **一句话**：选型结论（Langfuse 胜出）没问题，但学习环境 1.20.0 的原生能力不能套到生产 1.5.0；本文所有接入步骤只针对生产 1.5.0。

---

## 1. 总体架构：两张网怎么配合

```text
                        ┌─────────────────── 召回测试网（离线 / CI）──────────────────┐
  电力政策题库 JSONL ──▶│ Dify 原生检索测试 → RAGAS / DeepEval → rag-eval-lite      │──▶ 门禁指标
  （问题 + 期望分段ID）  │ 回答"改了分块/换 Embedding 后，核心条款还召回得到吗"        │
                        └──────────────────────┬─────────────────────────────────────┘
                                               │ 测试集反哺
  用户真实提问 ──▶ Dify 1.5.0 Chatflow ──▶ ────┘
                        │
                        │ Celery 异步上报（应用级 Tracing 开关）
                        ▼
                 ┌──────────────┐   dual 模式   ┌──────────────────┐
                 │ Dify worker  │ ────────────▶ │ Langfuse v4 + CH │──▶ Trace / Retriever / Token
                 └──────────────┘               └────────┬─────────┘
                                                         │ 线上 bad case 导出
                                                         └──▶ 回流进测试集（闭环）
```

**分工原则**：日常调分段/检索策略 → 用召回测试网快速给数字；线上出问题 → 用 Langfuse 定位到具体节点，再把那条 bad case 变成测试集里的一个新 case。**别指望一个工具干两件事**，Langfuse 不是评测框架，DeepEval 也不是 trace 工具。

---

# Part A ｜召回测试：四层工具箱

## 2. A1 · Dify 原生检索测试（零代码，1.5.0 直接可用）

**入口**：知识库 → 左侧栏「检索测试 / Retrieval Test」。

**能做什么**：
- 输入真实政策问题（如"分布式光伏 2025 年上网电价如何确定"），看 Top K 召回片段的 **Score**、**来源文档/分段**。
- 现场切换 **向量检索 / 全文检索 / 混合检索**，切换 Rerank 模型开关，直观对比同一问题在不同配置下的排名变化。
- 1.5.0 新增的**父子检索**（官方称召回率提升约 17.5%）和 1.1.0 起的**元数据过滤**（字符串/数值/时间三类）都在这里验证——正好对应你"按条款号、发文年份、效力级别拆库"的设计。

**1.5.0 的边界（别期待过高）**：
- 原文说的"参考问题 + 绑定期望分段 + 一键回归评测"在 1.5.0 上**不一定具备完整形态**（不同版本 UI 差异较大）。请进 UI 实测：若只有标注/检索测试、没有批量回归按钮，**不要自己改 Dify 源码补**——按你既定原则"扩展走插件/HTTP/DSL"，用 Part A2 的 DeepEval 脚本补这一层。
- Dify 的 Score 是**检索相似度**，不是"回答正确率"。分数高 ≠ 政策条款引用对，一定要人工核对来源分段。

## 3. A2 · CI/CD 拦截：DeepEval / RAGAS

这两个是"把召回测试写成代码"的主力，选一个即可，别两个全上（会陷入指标海洋）。

| 框架 | 风格 | 适合的指标 | 在电力政策场景的用法 |
|---|---|---|---|
| **DeepEval** | pytest 风格，`deepeval test run` 直接跑 | `ContextPrecision` / `ContextRecall` / 自定义 | 把政策题库写成 `test_*.py`，知识库增量更新或 DSL 提交时自动跑，红灯就拦 PR |
| **RAGAS** | 数据集 + 指标管线 | `Context Precision` / `Context Recall` / Faithfulness | 用 LLM-as-a-Judge 量化"检索到的条款是否真的能回答问题"，专治幻觉 |

**DeepEval 用例骨架**（可直接进 `tests/`）：

```python
from deepeval import assert_test
from deepeval.test_case import LLMTestCase
from deepeval.metrics import ContextPrecisionMetric

def test_price_policy_recall():
    case = LLMTestCase(
        input="分布式光伏 2025 年上网电价如何确定？",
        actual_output="<Dify API 返回的回答>",
        retrieval_context=["<召回到的政策分段文本列表>"],
        expected_output="按当地燃煤基准价+市场化交易形成……"
    )
    assert_test(case, [ContextPrecisionMetric(threshold=0.7)])
```

**关键取舍**：LLM-as-a-Judge 要调模型，要么走内网自建 Qwen 的 OpenAI 兼容端点，要么接受 API 消耗。你既然本地物理机部署，建议** Judge 模型也放内网**——政策文本出内网这事儿本身就过不了合规。

## 4. A3 · 底层离线跑批：rag-eval-lite

纯 Python、零第三方依赖、无 API Key、不调模型，正好配你"关注底层 SQL 性能和检索算法"的口味。

**⚠️ 安装坑（必看）**：PyPI 上 `rag-eval-lite` 是**同名不同项目**，直接 `pip install rag-eval-lite` 装错包。必须从 GitHub 装：

```bash
pip install git+https://github.com/narayana006/rag-eval-lite   # Python ≥ 3.10
```

**数据集格式**（一行一个 JSON，放 `qa.jsonl`）：

```json
{"id":"q01","question":"分布式光伏 2025 年上网电价如何确定？","relevant_ids":["发改价格〔2025〕xx号#3"],"expected_answer":"按当地燃煤基准价+市场化交易形成","must_contain":["燃煤基准价"]}
{"id":"q02","question":"电力辅助服务补偿费用由谁承担？","relevant_ids":["国能发监管〔2024〕xx号#7"],"expected_answer":"由发电侧与用户侧按规则分摊"}
```

`relevant_ids` 就是你**按条切块时的条款 ID**——这跟项目里"分块按条 + 元数据 16 项"的设计天然对齐，不用另造 ID 体系。

**跑分（三种接法）**：

```bash
# 1) 用自带 BM25 基线跑自建语料
rag-eval-lite score --dataset qa.jsonl --corpus ./policy_chunks -k 5

# 2) 接你自己的检索函数（Flask 封装的 Dify API / ClickHouse 直查都行）
rag-eval-lite score --dataset qa.jsonl --retriever my_retriever:search -k 5

# 3) 非 Python 链路：先录制 run.jsonl 再离线打分（CI 友好）
rag-eval-lite score --dataset qa.jsonl --run run.jsonl -k 5
```

**指标口径**：`recall@k`（前 k 条命中标准答案的比例）、`precision@k`、`hit@k`、`mrr`（第一个相关结果排第几）、`ndcg@k`（分级相关性）、`exact_match / contains / token_f1 / groundedness`（答案侧确定性校验）。输出支持结构化 JSON 与单文件 HTML 报告，直接进 CI 做阈值门禁。

> **提醒**：这个包是 0.1.0 的早期版本，模型型 faithfulness/relevance **没有内置**（只留了 Judge 接口）。别把它当 RAGAS 用，它的价值是"零依赖、可复现、算得准的经典 IR 指标"。

## 5. A4 · 可视化追踪：Arize Phoenix

本地 Docker 拉起，看 RAG 链路每个节点的耗时和召回偏差。但在你已经选定 Langfuse 的前提下，**不要为了"可视化"再养一套 Phoenix**——两者能力重叠，多一个服务多一份运维。

**Phoenix 的真正适用场景**：只在你**自建 Flask RAG API、暂时没接 Langfuse** 时作为临时诊断工具；或者需要它独有的 "RAG 评估 + 数据集版本"组合功能时再引入。当前项目直接走 Langfuse 即可。

## 6. A5 · 选型矩阵（照着这张表决策即可）

| 测试阶段 | 推荐工具 | 核心优势 | 触发时机 |
|---|---|---|---|
| 日常分段/检索策略调优 | **Dify 原生检索测试** | 零代码，直观对比 Score 与来源分段 | 每次改分段、换 Embedding、调 Rerank |
| CI/CD 自动化拦截 | **DeepEval**（优先）/ RAGAS | pytest 风格，标准化 LLM 指标 | DSL 提交、知识库增量更新 |
| 底层算法与离线跑批 | **rag-eval-lite** | 纯 Python 零依赖，经典 IR 指标 | 对比向量/全文/混合、调阈值 |
| 全链路瓶颈排查 | **Langfuse**（已选） | 树状 Trace，定位节点耗时与召回偏差 | 线上问题、性能抖动 |

---

# Part B ｜Langfuse v4 接入 Dify 1.5.0（可照抄步骤）

## 7. B0 · 前置检查（先确认两边都活着）

```bash
# Langfuse 健康检查
curl -s http://127.0.0.1:3000/api/public/health
# 期望：{"status":"OK","version":"4.x.x"}

# 关键：确认 Dify 的 api 和 worker 容器都能访问 Langfuse（worker 不通 = 静默丢数据）
docker exec docker-api-1    curl -s -m 8 http://<宿主机IP>:3000/api/public/health
docker exec docker-worker-1 curl -s -m 8 http://<宿主机IP>:3000/api/public/health
```

`docker-api-1` / `docker-worker-1` / `langfuse-web-1` / `langfuse-worker-1` 四个容器都得在跑。

## 8. B1 · 部署 Langfuse v4（**必须改写入模式**）

```bash
git clone https://github.com/langfuse/langfuse.git
cd langfuse && docker compose up -d
```

在 **Langfuse 部署目录的 `.env`** 里加入（**web 和 worker 两边都要有**）：

```dotenv
# Dify 1.5.0 内置 langfuse 2.51.x SDK 走旧版 /api/public/ingestion，v4 默认 events_only 会直接丢数据
LANGFUSE_MIGRATION_V4_WRITE_MODE=dual
# 让控制台继续走 v3 读体验，Traces 列表能立刻看到旧表数据
LANGFUSE_MIGRATION_V4_ALLOW_PREVIEW_OPT_IN=false
```

改完 `docker compose down && docker compose up -d`，再跑一次 B0 健康检查。

> **三种模式对照**：`events_only`（v4 新部署默认，Dify **不可用**）｜`dual`（旧表+新表双写，本次采用）｜`legacy`（只走旧表，能接 Dify 但丢 v4 新能力）。

## 9. B2 · 生成 API Key

进 Langfuse Web（`<宿主机IP>:3000`）→ 新建 Organization / Project → Settings → Create API Keys。记下 **Public Key（`pk-lf-...`）**、**Secret Key（`sk-lf-...`）**、**Host**。

自托管首次初始化也可以用环境变量预置（**值不要加引号**）：

```dotenv
LANGFUSE_INIT_PROJECT_PUBLIC_KEY=pk-lf-xxxxxxxx
LANGFUSE_INIT_PROJECT_SECRET_KEY=sk-lf-xxxxxxxx
```

## 10. B3 · Dify 侧配置（应用级，不是全局）

1. 打开要监控的**电力政策解读应用**（每个应用要单独配）。
2. 左侧菜单 → **Monitoring（监测）** → **Tracing app performance**。
3. 点 Configure，填入：
   - **Secret Key** = `sk-lf-...`
   - **Public Key** = `pk-lf-...`
   - **Host** = `http://<宿主机IP>:3000`（**基础 URL，不带 `/api/public`**）
4. 保存，页面显示连接状态。

**Host 填写是头号翻车点**：
- ❌ `http://localhost:3000` / `http://127.0.0.1:3000` —— 容器里的 localhost 是容器自己，不是宿主机。
- ❌ `https://cloud.langfuse.com` —— 你私有化了，别往外网发政策文本。
- ✅ `http://192.168.x.x:3000`（宿主机内网 IP）；若 Dify 与 Langfuse 在同一 docker network 可用容器名，但默认 compose 通常不在同一网络，**用宿主机 IP 最稳**。

> **补充**：官方文档当前版本说 Dify 通过 OTLP 发往 `/api/public/otel/v1/traces`，自托管 Langfuse 需 ≥ **3.63.0**——那是**学习环境 1.20.0** 的形态（Trace 已插件化 + `dify-trace-sdk`）。**生产 1.5.0 内置的是 `langfuse~=2.51.3`，走 REST ingestion**，所以 §8 的 `dual` 不能省。两套环境分开配，别把学习环境的配置抄到生产上（1.5.0 → 1.20.0 之间还有 Python 3.13 / flask-restx / litellm 三处 breaking change，见 `03-...选型清单.md` §5）。

## 11. B4 · 验收清单（三项缺一不可）

配置保存 ≠ 数据到了。发起一次真实提问，等 2~5 秒（Celery 异步），在 Langfuse → Traces 检查：

| 验收项 | 期望看到 | 没看到怎么办 |
|---|---|---|
| **Trace** | 一条 `name=message` 的记录，可点进去 | 检查 worker 容器能否 curl 通 Host；检查 `apps.tracing` 是否 enabled |
| **Prompt** | Generation 的 Input 里有用户问题 | 新 Agent 应用默认关闭"采集内容"，需在 Dify 侧开启 |
| **Token** | Generation 上有 `promptTokens` / `completionTokens` / `totalTokens` | 若只有空 Trace：可能是 generation 缺 `id`，见下方补丁 |
| **Retriever** | `dataset_retrieval` 观察记录，含 `documents` 和耗时 | 1.4.1 有节点级 trace 丢失 bug，1.4.2 已修，1.5.0 应正常 |

**Langfuse v4 的隐藏补丁**：v4 处理 ingestion 时会跳过 `id` 为空的 observation。1.5.0 内置 SDK 创建 Generation 时经常只填 `trace_id` 不填 `id` → Trace 进去了、Generation 进不去、Token 只躺在 Trace.input 的 JSON 里。症状是"页面只有一条光秃秃的 Trace"。需在容器内 `dify_trace_langfuse/langfuse_trace.py` 的 `add_span` / `add_generation` 里，缺 id 时补一个 UUID。**注意这是 site-packages 补丁，重建 `docker-api-1` / `docker-worker-1` 后会丢，要重新打**。按你"不改 Dify 核心"的原则，这个补丁属于运维层临时修复；学习环境 1.20.0 已换成 `dify-trace-sdk`，是否还需要补丁要单独验证，别把结论直接搬过来。

## 12. B5 · 排错速查表

| 症状 | 根因 | 处理 |
|---|---|---|
| Dify 保存配置报 `Invalid Credentials` | 密钥错 / Host 不通 / Langfuse 没起 | Dify 保存前会调 `auth_check`，先 curl 健康接口 |
| 配置成功但 Langfuse 一条都没有 | v4 `events_only` 丢弃旧 ingestion | 改 `dual`，web + worker 都改并重起 |
| worker 日志报 success 但没数据 | Dify 只看 HTTP 没抛异常，不知道被丢 | 看 `langfuse-web` 日志有无 `Rejected ... legacy /api/public/ingestion` |
| Trace 有、Generation 没有 | observation 缺 `id` 被 v4 跳过 | 打 §B4 的 UUID 补丁 |
| 工作流节点级 span 缺失 | 1.4.1 的 bug | 升到 ≥1.4.2（你 1.5.0 已覆盖） |
| 看不到用户问题原文 | 新版 Agent 默认关闭"采集内容" | 打开应用 Tracing 配置里的采集内容开关 |

---

# Part C ｜联动：把 Langfuse Trace 变成回归测试集

这是整套方案的"闭环"步骤，也是最容易漏掉的一步：

1. **捞 bad case**：在 Langfuse 里按低分 / 用户反馈筛出回答不准的 Trace，导出其 `input`（用户问题）与 `dataset_retrieval.documents`（实际召回的分段）。
2. **转成测试 case**：写入 `qa.jsonl`，`relevant_ids` 用人工核对后的正确条款 ID；`expected_answer` 用政策原文关键句。
3. **进 CI 门禁**：每次知识库增量更新或 DSL 变更，跑 `rag-eval-lite score --dataset qa.jsonl --run run.jsonl -k 5`，阈值建议 `recall@5 ≥ 0.85`、`mrr ≥ 0.8`（**电力政策宁可少答不可错答，阈值宁高勿低**，与项目既有决策一致）。
4. **用 Langfuse 验证修复**：改完重跑线上同一问题，看新 Trace 的 Retriever 节点是否召回到正确条款、耗时有无劣化。

---

## 13. 落地路线图（三阶段，别一口吃成胖子）

| 阶段 | 做什么 | 产物 |
|---|---|---|
| **一期 · 看得见** | Dify 原生检索测试建初始题库（20~50 条真实政策问题）；Langfuse v4 按 §B 接入并验收 Trace/Token | 基线指标 + 可观测链路 |
| **二期 · 测得准** | `rag-eval-lite` 离线跑批对比向量/全文/混合/Rerank；把 Dify 检索测试题库迁成 JSONL | 固定测试集 + 指标基线 |
| **三期 · 拦得住** | DeepEval 用例进 CI，知识库增量更新自动触发；Langfuse bad case 回流测试集 | 自动化质量门禁 + 闭环 |

---

## 14. 一句话速记

> **召回准不准用 rag-eval-lite / DeepEval 给数字，链路堵在哪用 Langfuse 看 Trace；Dify 1.5.0 的 Langfuse 是应用级配置，v4 必须 `dual`，Host 别写 localhost。**

---

### 参考来源（核实时间 2026-12-05）
- Dify 官方文档《集成 Langfuse》— 应用级配置、OTLP、版本要求
- `02-AI智能体/02-技术选型与组件/03-Dify第三方插件与依赖选型清单.md` — 1.5.0（langfuse~=2.51.3 直接依赖）↔ 1.20.0（9 trace 插件包 + dify-trace-sdk）源码实证
- Dify 1.5.0 Release（2025-06-25）— 工作流调试增强、父子检索、MatrixOne
- GitHub dify issue #20779 — 1.4.1 节点级 trace 缺失、1.4.2 修复
- 实战文章《Dify 接入 Langfuse 做链路追踪：配置与排错》— v4 `events_only` 丢数据、`dual` 模式、UUID 补丁
- `narayana006/rag-eval-lite` README — 安装方式、指标口径、JSONL 格式
