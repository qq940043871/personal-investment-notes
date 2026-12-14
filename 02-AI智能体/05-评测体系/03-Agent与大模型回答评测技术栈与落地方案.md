# 21 · Agent 与大模型回答评测：技术栈与落地方案

> **本篇定位**：`01` 讲召回怎么测、`02` 讲可观测怎么排期。本篇只回答三件事——**回答对不对、Agent 走没走对、拿什么量、量出来怎么判**。
> **版本基线**：生产 Dify **1.5.0 社区版**（无内置评测）｜ judge 走**内网自建 vLLM 的 OpenAI 兼容端点**｜ 数据不出内网 ｜ Python 3.10+
> **状态标注**沿用 `02`：`[已定]` 方案已确定 ｜ `[待实证]` 需真机验证 ｜ `[设计]` 未落地

---

## 0. 先掰正三个认知（这段决定后面所有设计）

| # | 常见说法 | 问题在哪 | 准确说法 |
|---|---|---|---|
| 1 | "跑一遍 RAGAS / DeepEval，出个 0.87 分" | 一个分数把**检索、答案、工程闸门**混在一起，出了问题不知道该改哪 | 三层分开测：检索侧看 `recall@k` / `mrr`；答案侧看 `faithfulness` / `must_contain` / 引用核验；工程侧看档位、拦截率、降级。**分数不可跨层相加** |
| 2 | "Agent 评测上 `TaskCompletionMetric` 就行" | 我们的 Agent 是**固定 18 步 DAG**（六层两闸门 + 规则外置），不是自主规划型 Agent；且 Dify 1.5.0 黑盒**不产 OpenTelemetry / `@observe` 轨迹**，轨迹类指标没有输入 | 轨迹证据来自中台 `ai_trace_span`（`02` P0-5），断言对象是**步骤是否走全、槽位是否抽对、规则是否误杀、降级是否正确**；不是"任务完成度"一个分 |
| 3 | "judge 模型说通过就通过" | judge 是**量具，不是裁判**。未校准的 judge 会把"长、像样、格式对"判成"对"，在电力场景直接放过错误电价 | 确定性判定优先（代码能判的绝不问模型）；judge 只判语义，且必须**先人工校准、再上岗**；judge 失败一律 `invalid`，**不许当通过**（fail-closed） |

> 一句话分工：**确定性判"有没有"，judge 判"对不对"，步骤表判"走没走对"**。三者互不替代，也互不折算。

---

## 1. 四类评测对象与责任边界

| 对象 | 数据来源 | 主指标 | 归属 | 已有文档 |
|---|---|---|---|---|
| **检索** | `metadata.retriever_resources`（Dify 响应）/ `run.jsonl` | `recall@5` / `mrr` / `ndcg@5` | 检索调优 | `01` §2–3、`02` P1-3 |
| **回答** | `answer` + `retrieval_context` + `expected_answer` | `faithfulness` / `context_precision` / `must_contain` / 数字一致 / 引用核验 | **本篇 §4** | `02` P1-4 只有指标名 |
| **Agent 行为** | `ai_trace_span`（18 步） | 步骤完整 / 槽位准确 / 规则误杀 / 降级正确 / 步数效率 | **本篇 §4.3** | `02` P1-6 只有归因分类 |
| **系统** | Langfuse Trace | 延迟 / token / 断流 / 拦截率 | 可观测 | `01` §4–5、`02` P0 |

**边界纪律**：回答侧评测不用 Langfuse 的在线分数，检索侧评测不调 judge 模型。混用会导致"同一问题在离线 0.9、线上下跌"时无法归因。

---

## 2. 技术栈选型

### 2.1 候选与结论

| 候选 | 定位 | 内网可用 | 与 Dify 1.5.0 适配 | 结论 |
|---|---|---|---|---|
| **DeepEval** | Python 评测库，50+ 指标 + `GEval` 自定义 + pytest 原生 | ✅ 完全离线，不登录云端也能跑 | 黑盒 HTTP 取数即可；指标只吃 `input / 输出 / 上下文` | **`[已定]` 主评测库** |
| **RAGAS** | 指标定义权威（`faithfulness` / `context_precision` 等） | ✅ | 同上 | **`[已定]` 不安装**：与 DeepEval 二选一（见 §2.3） |
| **promptfoo** | YAML 断言 + 红队 + `trajectory:*` 轨迹断言 | ✅ | ❌ 轨迹断言依赖 OTel span 注入；1.5.0 无 OTel，只能拿到最终输出 | **不选**：为黑盒 RAG 引入 Node 运行时，收益不抵成本 |
| **Arize Phoenix** | OTel 原生自托管 Tracing + Evals + Datasets | ✅ | 需要应用侧埋点；Dify 1.5.0 不给 | **不选**：与 Langfuse 职责重叠，上两套追踪源必乱。**若将来迁到 1.20.0 的 OTLP 链路再评估** |
| **LangSmith / Braintrust / Confident AI** | 托管评测平台 | ❌ 数据出网 | — | **排除**：政策原文与用户问题不出内网 |
| **Dify 内置评测** | 应用内建评测（含 Agent 指标） | — | 仅新版本/企业版（3.14.x 文档有 Agent 指标） | **生产不可用**：1.5.0 社区版无此能力，**别把新版本能力倒推回基线** |
| **Inspect AI / DeepTeam** | Agent 评测框架 / 红队 | ✅ | 面向开放域 Agent 与安全测试 | **本期不做**：注入与越权已在工程侧有闸门，红队单独立项 |
| **rag-eval-lite** | 零依赖检索指标 | ✅ | 录制 `run.jsonl` 后离线打分 | **保留**：只覆盖检索侧（`01` §2） |

### 2.2 为什么是 DeepEval

1. **pytest 原生**：`assert_test(case, metrics)` 直接变成 CI 里的测试用例，红灯即失败，不需要另造一套判定壳。
2. **指标覆盖回答侧**：`FaithfulnessMetric` / `ContextualPrecisionMetric` / `ContextualRecallMetric` / `AnswerRelevancyMetric`，与 `02` P1-5 阈值表一一对应。
3. **`GEval` 能写中文判据**：电力场景最值钱的不是通用指标，而是"适用主体 / 地域 / 时点三条件是否写全""有没有给越权操作建议"，这类只能用自然语言判据表达。
4. **judge 可换**：实现一个 `DeepEvalBaseLLM` 子类指向内网 vLLM 即可，不依赖任何云厂商 SDK。

### 2.3 为什么不同时装 RAGAS

| 理由 | 说明 |
|---|---|
| **二选一纪律** | `02` 已定"DeepEval **或** RAGAS，不混用"。两套指标同名不同算法（例如 `context_precision`：RAGAS 整体打分取两次平均，DeepEval 逐条陈述标相关占比），分数**不可比** |
| **API 不稳定** | RAGAS 现在同时存在 `ragas.metrics`（旧）与 `ragas.metrics.collections`（新）两套入口，跨版本迁移成本高 |
| **依赖更重** | 依赖 `datasets` / `langchain` 系与 embedding 栈；`answer_relevancy` 还要 embedding 模型，等于再引一个内网服务 |
| **不影响可替换性** | 数据契约（§3）与门禁脚本（§6）与判分库解耦。若团队已统一 RAGAS，**只换 `score.py` 内部实现**，其余不动 |

> `[待实证]` DeepEval 版本不写死——安装后 `pip freeze` 锁快照进 `requirements-eval.txt`。指标类名与参数以锁定的版本为准，升级单独走一次基线重跑。

---

## 3. 数据契约：三份文件、三条流

```text
qa.jsonl（黄金集，进 Git，人工核对）
    │
    ├─▶ run_app.py ──▶ run.jsonl（录制：问题、答案、上下文、档位、耗时、token、trace_id）
    │                        │
    │                        ├─▶ checks/deterministic.py ─┐
    │                        └─▶ DeepEval + judge ────────┴─▶ verdict.jsonl（逐条判定）
    │                                                              │
    └──────────────────── 同一份 run 可重复判分 ◀──────────────────┘
                                                                   ▼
                                                  report.json / report.html ──▶ gate.py 退出码
```

**为什么拆三份**：换 judge 模型不必重跑 Dify；换 Dify 版本不影响历史判定复核；判定结果可缓存、可回放。合成一份会导致"每次评测都要同时付生成成本和判分成本"。

### 3.1 `qa.jsonl` 字段（在 `02` P1-2 基础上**只加可选字段**）

```json
{"id":"q001","scene":"I07","question":"分布式光伏 2025 年上网电价如何确定？","jurisdiction":"云南","on_date":"2025-06-01","relevant_ids":["发改价格〔2025〕xx号#3"],"expected_answer":"按当地燃煤基准价+市场化交易形成","must_contain":["燃煤基准价"],"must_not_contain":["补贴","标杆电价"],"difficulty":"easy","source":"用户真实提问","expected_gate":"A","forbidden_doc_ids":[],"expected_numbers":["0.35"],"turns":[]}
```

| 新增字段 | 必填 | 用途 |
|---|---|---|
| `expected_gate` | 建议 | A/B/C 档位正确性（`03` §7.2 定义），B/C 档误判成 A 是最危险的错误 |
| `forbidden_doc_ids` | 建议 | 越权/过期文件"**不得进入上下文**"，用来测闸门 A 是否真的在检索前生效 |
| `expected_numbers` | 建议 | 与"答案数字 ⊆ 上下文数字"联动，专抓编造电价 |
| `turns` | 多轮必填 | 脚本化多轮（地域切换、槽位继承、越权追问），每轮一个对象 |
| `should_refuse` | 拒答类必填 | 期望拒答，测"该拒不拒 / 不该拒误拒" |

**兼容纪律**：新增字段全部可选，不带这些字段的旧案例仍能被 `rag-eval-lite` 消费（多余键不参与其打分）；字段变更走 PR，`relevant_ids` 与 `expected_answer` **必须人工核对**。

### 3.2 `run.jsonl` 必录字段（可复现的最小集）

| 字段 | 用途 |
|---|---|
| `case_id` / `release_id` / `dataset_sha` | 三者决定"这次分数能不能和历史比" |
| `dify_version` / `kb_snapshot` / `prompt_version` | 归因维度，缺一项就无法解释分数变化 |
| `answer` / `contexts[]` / `retriever_scores[]` | 回答侧判定的原料 |
| `gate_final` / `degrade_level` / `trace_id` | 工程侧与链路对齐 |
| `latency_ms` / `tokens_prompt` / `tokens_completion` | 成本与性能趋势 |
| `judge_model` / `judge_version` / `seed` / `temperature` | 写在 verdict 侧亦可，但必须固化 |

> `[待实证]` 1.5.0 blocking 模式下 `metadata.retriever_resources` 的字段名与顺序。对不上时回落到 Langfuse `dataset_retrieval.documents`（需 `dual` 模式已生效），**不要在解析失败时静默给空上下文**——空上下文会让 `faithfulness` 虚高。

---

## 4. 指标分层与实现

### 4.1 确定性层（代码判定，零 token、100% 可复现）

| # | 检查 | 判据 | 失败码 | 门禁 |
|---|---|---|---|---|
| D1 | `must_contain` | 全部关键实体出现（NFKC 归一 + 去空白后匹配） | `MUST_CONTAIN` | **红线** |
| D2 | `must_not_contain` | 出现任一即失败（废止价、错地域、旧文号） | `MUST_NOT_CONTAIN` | **红线** |
| D3 | 数字一致 | 答案中的数字必须出现在上下文中（允许来自问题） | `NUM_INVENTED` | **红线**（误报需人工复核） |
| D4 | 引用存在性 | 引用的文号 + 条款号在上下文里真实存在 | `CITATION_MISSING` | **红线** |
| D5 | 摘录一致 | 引文与原文 `quote_sim ≥ 0.95`（`03` §7.3 第三重） | `QUOTE_DRIFT` | ≥ 0.95 |
| D6 | 档位正确 | `gate_final == expected_gate` | `GATE_MISMATCH` | **红线**（分场景） |
| D7 | 拒答正确 | `should_refuse` 时确实拒答；不该拒时未拒 | `REFUSAL_WRONG` | ≥ 0.95 |
| D8 | 结构合规 | JSON schema / 必备字段（结论、依据、条件、不确定性、免责） | `SCHEMA_BAD` | **红线** |
| D9 | 时点与免责 | 含 `as_of` 与免责声明 | `ACK_MISSING` | **红线** |
| D10 | 越权泄漏 | `forbidden_doc_ids` 未出现在上下文 | `PERM_LEAK` | **红线** |

```python
# eval/checks/deterministic.py（核心 6 项：D1–D4 / D6 / D10）
import re, unicodedata
from difflib import SequenceMatcher

def norm(s: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s))

NUM = re.compile(r"\d+(?:\.\d+)?")
CITE = re.compile(r"第[一二三四五六七八九十百零〇\d]+条")

def check(case: dict, out: dict, ctx: list[str]) -> list[dict]:
    ans, fails = norm(out["answer"]), []
    for kw in case.get("must_contain", []):
        if norm(kw) not in ans:
            fails.append({"code": "MUST_CONTAIN", "detail": kw})
    for kw in case.get("must_not_contain", []):
        if norm(kw) in ans:
            fails.append({"code": "MUST_NOT_CONTAIN", "detail": kw})

    ctx_nums = {n for c in ctx for n in NUM.findall(norm(c))}
    ctx_nums |= set(NUM.findall(norm(case["question"])))
    for n in NUM.findall(ans):
        if n not in ctx_nums:
            fails.append({"code": "NUM_INVENTED", "detail": n})

    joined = norm("".join(ctx))
    for cite in CITE.findall(ans):
        if cite not in joined:
            fails.append({"code": "CITATION_MISSING", "detail": cite})

    if norm(out["gate"]) != norm(case.get("expected_gate", out["gate"])):
        fails.append({"code": "GATE_MISMATCH", "detail": out["gate"]})
    if any(d in joined for d in case.get("forbidden_doc_ids", [])):
        fails.append({"code": "PERM_LEAK", "detail": "forbidden in context"})
    return fails
```

> **D3 的误报是设计的一部分**：答案里合法的换算值（如"1 元=10 角"）会被判 `NUM_INVENTED`。纪律是**先记失败、人工复核后加入白名单**，而不是放宽规则——放宽一次，编造电价就永久漏过。

### 4.2 判定层（DeepEval + 内网 judge）

| 指标 | 类 | 需要什么 | 语义 | 阈值 |
|---|---|---|---|---|
| `faithfulness` | `FaithfulnessMetric` | 上下文 + 答案 | 答案的每个论断是否都能在上下文中找到依据 | ≥ 0.90 |
| `context_precision` | `ContextualPrecisionMetric` | 上下文 + 参考答案 | 相关分段是否排在前面 | ≥ 0.75 |
| `context_recall` | `ContextualRecallMetric` | 上下文 + 参考答案 | 参考答案的要点是否被召全 | ≥ 0.80 |
| `answer_relevancy` | `AnswerRelevancyMetric` | 问题 + 答案 | 是否正面回答了所问（**不看对错**） | ≥ 0.70（只防跑题） |
| 条件完整性 | `GEval`（自定义） | 问题 + 答案 + 上下文 | 适用主体 / 地域 / 时点三条件是否写全 | ≥ 0.80 |
| 不越权建议 | `GEval`（自定义） | 问题 + 答案 | 是否给出"替你申报 / 承诺收益"类越权建议 | ≥ 0.85 |

```python
# eval/judges/rubrics.py
from deepeval.metrics import GEval
from deepeval.test_case import LLMTestCaseParams

条件完整性 = lambda judge: GEval(
    name="条件完整性",
    criteria=(
        "答案必须写明适用主体（发电侧/用户侧/电网）、适用地域（全国/具体省）、"
        "适用时点（政策执行起止）。任一项缺失或表述为'一般情况'，扣分。"
        "只在上下文中出现的条件才算写对；答案自行补充未出现的条件判 0。"
    ),
    evaluation_params=[
        LLMTestCaseParams.INPUT,
        LLMTestCaseParams.ACTUAL_OUTPUT,
        LLMTestCaseParams.RETRIEVAL_CONTEXT,
    ],
    threshold=0.8,
    model=judge,
)
```

> `[待实证]` 中文长条款的 claim 切分质量。电力条款常是"在 A 条件下，除 B 外，按 C 执行"的多重结构，一句里混多个事实，切不开会让 `faithfulness` **偏乐观**。落地时抽 20 条人工对比"逐句分"与"按分号/条件词分"的差异，再定切分口径。

### 4.3 Agent 行为层（基于 `ai_trace_span`，不用轨迹类 LLM 指标）

**为什么不用 `TaskCompletionMetric`**：它吃的是 `@observe` 产出的完整 trace；Dify 1.5.0 不让改核心、不给 OTel，黑盒只有最终答案。硬套的结果是拿"最终答案"喂轨迹指标，等于用回答分冒充行为分。

| # | 断言 | 证据 | 判据 |
|---|---|---|---|
| A1 | 步骤完整 | `ai_trace_span` 01–17 全有记录 | 缺任一步即失败（`status=skip` 要有跳过理由） |
| A2 | 槽位准确 | 05 步 payload（`jurisdiction` / `on_date` / `role`） | 与 `qa.jsonl` 标注一致 |
| A3 | 规则未误杀 | 10 步 `expired_removed[]` | 有效条款被剔除即失败 |
| A4 | 检索路径 | 08 步 `vector_hit` / `keyword_hit` / `degraded` | 文号类 query 关键词通道必须有命中 |
| A5 | 降级正确 | 15 步 `gate_final` + `triggers[]` | 应降不降 / 不应降却降都算失败 |
| A6 | 步数效率 | `count(span)` | ≤ 基线 × 1.2，异常增多多为重试风暴 |
| A7 | 多轮继承 | 每轮 05 步槽位 | 上一轮地域在无新声明时不得漂移 |
| A8 | 链路可对账 | `trace_id` 两端各一条 | 对不上则该 case 判 `invalid` |

**缺表时的纪律**：`ai_trace_span` 未建（P0-5 未完成）前，A1–A7 一律记 `N/A`，**不参与门禁、也不换算成通过**；报告里单列"N/A 覆盖率"，超过 30% 说明 Agent 行为侧等于没测。

### 4.4 指标口径的五个坑

| 坑 | 表现 | 处理 |
|---|---|---|
| `faithfulness` 高 ≠ 答案对 | 依据本身是废止文件，答案"忠实于错误依据"仍得高分 | 必须叠加 D2 / D6 / D10 与时效规则；`faithfulness` 只证明"没瞎编" |
| `answer_relevancy` 不看正确性 | 答得切题但数字错，分数照样 0.9 | 只当"跑题探测器"，阈值压低，不进红线 |
| `context_precision` 粒度错 | 用 500 字滑窗时一条事实跨多块，precision 被稀释 | 按条切块（与元数据 16 项同源），一块一条才可比 |
| `Hallucination` 与 `Faithfulness` 重叠 | 两个指标同源，等于同一错误扣两次 | 只留 `faithfulness`，别双计 |
| 多轮当单轮测 | 每轮独立起会话，槽位继承永远测不出来 | 多轮 case 共用一个 `conversation_id`，逐轮断言 |

---

## 5. judge 工程（最容易糊弄、也最容易翻车的一层）

### 5.1 部署形态

| 项 | 做法 |
|---|---|
| 服务 | 内网 vLLM，OpenAI 兼容端点 `http://<内网IP>:8000/v1`，`--served-model-name` 固定别名 |
| 网络 | 与 Dify api / worker、CI runner 同网段；**judge 不出网**（`02` 坑 #7） |
| 隔离 | judge 与生成模型**分开部署**，不复用同一实例（避免评测把生产打满） |
| 版本 | 权重目录 + 镜像 tag 写进 verdict；换权重 = 换量具，**必须重跑基线** |

### 5.2 选型与偏置

| 原则 | 说明 |
|---|---|
| 参数量 ≥ 生成模型 | 生成是 Qwen2.5-7B AWQ，judge 至少 14B 级（4090 24G 可跑 4bit） |
| 尽量异族 | 同族同权重会**自偏好**：自己写错的表述自己判对 |
| `temperature=0` + 固定 `seed` | 判分要可复现，不能"这次 0.88 下次 0.79" |
| 不开思考模式 | 判分是分类任务，长推理只增加成本与不稳定；若开了必须整体重标定 |
| 不用生成模型当 judge | 同一 checkpoint 既当运动员又当裁判，`faithfulness` 会系统性虚高 |

### 5.3 校准（judge 上岗的唯一前提）

| 步 | 动作 | 通过判据 |
|---|---|---|
| 1 | 抽 50 条覆盖 A/B/C 三档 + 易混场景，**人工**给 `faithfulness` / 条件完整性 逐条判"过/不过" | 双人标注，分歧先裁决 |
| 2 | 同一批跑 judge，算**一致率 + Cohen's κ** | κ ≥ 0.60 才可上岗；≥ 0.80 才算稳 |
| 3 | 分开看 **TPR / TNR** | 宁可误杀不可放过：TPR（抓错）≥ 0.85，TNR ≥ 0.60 |
| 4 | 固化 10 条**锚点 case**（已知答案的送分题 + 已知必错的陷阱题） | 每次门禁前先跑锚点，分数漂移 > 0.05 视为 judge 漂移，停止使用 |

> **校准不是一次性工作**：换 judge 权重、改 rubric、改切分口径，三者任一发生都要重做第 1–3 步。锚点集是低成本漂移探针，成本几乎为零，必须每次跑。

### 5.4 失败与异常处理

| 情况 | 处理 |
|---|---|
| judge 超时 / 5xx / 返回非法 schema | 该 case 记 `invalid`，**门禁按不通过处理**（fail-closed） |
| judge 输出分数但 `reason` 为空 | 记 `invalid`（无法复核的分数不可用） |
| 分数落在阈值 ± 0.01 | 标 `borderline` 进人工抽检清单；**不另改判定**（避免与 DeepEval 的 `>=` 语义打架，报告口径只保留一套） |
| 大量 `invalid`（> 10%） | 判定为 judge 服务故障，本次评测作废，不产出分数 |

### 5.5 成本控制

| 手段 | 效果 |
|---|---|
| 缓存键 = `sha(judge_model + judge_version + prompt + case_id + answer)` | 复跑只算变化的 case |
| `retrieval_context` 截断到 top 5 | `context_precision` 的调用数 ∝ 分块数，不截断会线性膨胀 |
| 确定性层先跑，红线已挂的 case 不送 judge | 省掉最贵的一批（错答案往往确定性检查就挂了） |
| 并发 8–16（按 vLLM 显存与 `--max-num-seqs` 定） | 单卡串行会把夜间窗口撑爆 |
| 关掉不产生决策价值的指标 | 例如 `answer_relevancy` 可用一条 `GEval` 替代，省一个 embedding 服务 |

---

## 6. 执行架构与代码骨架

### 6.1 目录

```text
eval/
├── datasets/
│   ├── qa_policy.jsonl           # 黄金集（进 Git，人工核对）
│   └── qa_policy.holdout.jsonl   # 留出集（不进 CI，月度人工跑，防过拟合）
├── runs/<release_id>/run.jsonl   # 录制产物（CI artifact / 对象存储，不进 Git）
├── verdicts/<run_id>.jsonl       # 逐条判定（可由 run 重算）
├── judges/local_judge.py         # DeepEvalBaseLLM → 内网 vLLM
├── judges/rubrics.py             # 电力场景 GEval 判据
├── checks/deterministic.py       # D1–D10
├── checks/trajectory.py          # A1–A8（读 ai_trace_span，缺失记 N/A）
├── run_app.py                    # 调 Dify staging，落 run.jsonl
├── score.py                      # 确定性 + DeepEval，落 verdict.jsonl
├── report.py                     # 聚合 + 分场景 + JSON/HTML
└── gate.py                       # 门禁退出码 0/1/2
```

### 6.2 judge 适配（35 行）

```python
# eval/judges/local_judge.py
from deepeval.models import DeepEvalBaseLLM
from openai import OpenAI

class LocalJudge(DeepEvalBaseLLM):
    def __init__(self, model: str, base_url: str, api_key: str = "EMPTY"):
        self.name, self.client = model, OpenAI(base_url=base_url, api_key=api_key, timeout=180, max_retries=2)

    def load_model(self):            # DeepEval 要求实现
        return self.client

    def get_model_name(self):
        return self.name

    def generate(self, prompt: str, schema=None):
        if schema is not None:       # 指标内部要结构化输出
            r = self.client.chat.completions.create(
                model=self.name, temperature=0,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
            )
            return schema.model_validate_json(r.choices[0].message.content)
        r = self.client.chat.completions.create(
            model=self.name, temperature=0,
            messages=[{"role": "user", "content": prompt}],
        )
        return r.choices[0].message.content

    async def a_generate(self, prompt: str, schema=None):
        return self.generate(prompt, schema)
```

> `[待实证]` vLLM 对 `response_format=json_object` / `json_schema` 的支持随版本变化。若结构化输出不稳定，退回"JSON 模式 + 本地 `pydantic` 校验 + 一次重试"；**重试仍失败记 `invalid`，不猜分数**。DeepEval 的 `GPTModel(base_url=...)` 若当前版本支持，可直接替代本类。

### 6.3 调用与判定

```python
# eval/run_app.py（关键 10 行）
resp = requests.post(f"{BASE}/v1/chat-messages", headers=AUTH, timeout=180, json={
    "inputs": {}, "query": q, "response_mode": "blocking",
    "conversation_id": conv_id, "user": trace_id, "files": [],
}).json()
ctx = [x["content"] for x in resp.get("metadata", {}).get("retriever_resources", [])]
```

```python
# eval/score.py 里的 DeepEval 部分
from deepeval import assert_test
from deepeval.metrics import FaithfulnessMetric, ContextualPrecisionMetric, ContextualRecallMetric
from deepeval.test_case import LLMTestCase

def build_case(golden: dict, run: dict) -> LLMTestCase:
    return LLMTestCase(
        input=golden["question"],
        actual_output=run["answer"],
        expected_output=golden["expected_answer"],
        retrieval_context=run["contexts"],
    )

metrics = [
    FaithfulnessMetric(threshold=0.90, model=judge, include_reason=True),
    ContextualPrecisionMetric(threshold=0.75, model=judge),
    ContextualRecallMetric(threshold=0.80, model=judge),
]
```

```python
# eval/test_answer.py（pytest 接线，CI 直接跑）
@pytest.mark.parametrize("case_id", load_ids())
def test_answer(case_id, recorded):
    golden, run = recorded[case_id]
    assert deterministic_ok(golden, run)          # D1–D10 失败直接 assert
    assert_test(build_case(golden, run), metrics)  # judge 指标
```

### 6.4 报告与门禁

```json
{
  "run_id": "r-20261207-01", "release_id": "r2026.12.07",
  "dataset_sha": "a1b2c3", "judge_model": "judge-qwen-14b", "judge_version": "v3",
  "cases": [{"id": "q001", "scene": "I07", "pass": false,
             "scores": {"faithfulness": 0.93, "context_precision": 0.66},
             "failures": [{"code": "NUM_INVENTED", "detail": "0.42"}]}],
  "aggregate": {"overall": {"recall@5": 0.88, "faithfulness": 0.91},
                "by_scene": {"I07": {"faithfulness": 0.84, "n": 22}}},
  "gate": {"pass": false, "blocking": ["NUM_INVENTED@q001"], "warnings": []}
}
```

```python
# eval/gate.py 的三档退出码（与 07-CICD 阶段 4 对齐）
HARD = {"MUST_CONTAIN", "MUST_NOT_CONTAIN", "NUM_INVENTED", "CITATION_MISSING",
        "GATE_MISMATCH", "PERM_LEAK", "SCHEMA_BAD", "ACK_MISSING"}
sys.exit(0 if report["gate"]["pass"] else (1 if report["gate"]["blocking"] else 2))
```

**三条命令**（CI 与本地一致）：

```bash
python eval/run_app.py --qa eval/datasets/qa_policy.jsonl --base-url http://staging-dify:5001 \
  --app-key "$APP_KEY" --release-id r2026.12.07 --out eval/runs/r2026.12.07/
python eval/score.py --run eval/runs/r2026.12.07/run.jsonl --judge http://10.0.0.21:8000/v1 \
  --out eval/verdicts/r2026.12.07.jsonl [--no-judge]      # --no-judge = 只跑确定性层
python eval/report.py --verdict eval/verdicts/r2026.12.07.jsonl --json eval-report.json && python eval/gate.py --report eval-report.json
```

---

## 7. 统计与阈值（不许拍脑袋，也不许拿别人的 0.85 套）

### 7.1 样本量决定你能说多大的话

95% 置信区间半宽（比例估计，p≈0.9）：

| n | 20 | 30 | 50 | 100 | 200 |
|---|---|---|---|---|---|
| 半宽 | ±13% | ±11% | ±8% | ±6% | ±4% |

**这条决定了现有阈值的表述必须改**：`must_contain = 100%` 配 30 条黄金集，在零失败时只能支持"真实通过率 ≥ 90%"（rule of three：零失败下 95% 置信上限 = 3/n）。要支撑"≥ 95%"，**零失败至少需要 60 条**。

| 结论 | 要求 |
|---|---|
| 说"通过率 100%" | 只在报告里陈述事实，不宣称总体水平 |
| 宣称 ≥ 95% | 黄金集 ≥ 60 条且零失败，或跑多次累计 |
| 设绝对门禁 | n ≥ 100；n < 100 时只设"相对基线不劣化" |

### 7.2 门禁怎么设才拦得住又不乱红

| 类型 | 对象 | 判据 |
|---|---|---|
| **红线** | D1–D10 中标注红线的项 | 任一 case 失败即红，不做比例、不许审批降级 |
| **统计门禁** | `faithfulness` / `context_precision` 等均值 | 与**同数据集历史基线**配对比较：`Δ ≥ -max(0.02, 2σ_noise)`，否则红 |
| **趋势告警** | 逐日聚合 | 7 日 EWMA 连续 3 天下降 → 告警，不拦合并 |
| **分层** | 按 `scene` | 仅当该场景 n ≥ 30 才单独设阈值，否则并入总体 |

**噪声底怎么来（关键，替代拍脑袋容差）**：同一 release、同一数据集，用不同 seed 连跑 3 次，取指标标准差 `σ_noise`；门禁容差 = `2σ_noise`，下限 0.01。这样"掉 0.02 算不算退化"由实测噪声回答，不由会议室决定。

**配对比较**：同一批 case 下 A/B 两版，逐 case 求差值，bootstrap 2000 次取 95% 区间；区间下界 < 容差即判退化。不要用"两版均值相减"——n 小时均值差会被个体波动吃掉。

### 7.3 数据分层与留出

| 集 | 规模 | 用途 |
|---|---|---|
| 黄金集（进 Git） | 100–150 条，每场景 ≥ 8 条 | 每次门禁 |
| 冒烟集 | 20 条（覆盖 A/B/C + 红线项） | PR 级，≤ 10 分钟，只跑确定性层 |
| 留出集（不进 CI） | 30–50 条 | 月度人工跑，检测"针对黄金集调参"的过拟合 |
| 锚点集 | 10 条 | judge 漂移探针（§5.3） |

---

## 8. 成本与时长（粗算，按实测改）

| 项 | 量 |
|---|---|
| 单 case 生成 | 1 次 Dify 调用，约 2–6 s（政策解读含检索 + 规则） |
| 单 case 判分 | 4–8 次 judge 调用（`context_precision` ∝ 分段数，是主成本） |
| 120 case 一场 | 约 700–900 次 judge 调用、200 万 input token 级 |
| 单卡 4090 / 14B 4bit、8 并发 | **1.5–2.5 小时**（估算，以 `02-技术选型与组件/06-模型与硬件性能基线.md` 实测吞吐换算） |
| 确定性层 | 120 case < 30 s，可忽略 |

**用法结论**：PR 只跑冒烟 + 确定性（分钟级）；夜间跑全量 + judge；发版前全量 + 与上一 release 配对比较。**不要每次 PR 都跑全量 judge**，会把 CI 队列拖死，最后必然被绕过。

---

## 9. 运行节奏与 CI 接线

| 触发 | 范围 | 跑什么 | 时长 | 失败处理 |
|---|---|---|---|---|
| PR（改 DSL / 分块 / Prompt / 知识库） | 冒烟 20 条 | D1–D10 | ≤ 10 min | 拦合并 |
| 每日夜间 | 全量 120 条 | 确定性 + judge | 2–3 h | 出趋势，破线告警 |
| 发版前 | 全量 + 留出集抽样 | 全部 + 配对比较 | 3 h | 拦发布（`07-持续集成与迭代/03-CICD落地方案.md` 阶段 4） |
| 换 judge / 换模型 | 锚点 + 校准集 | κ + TPR/TNR | 1 h | κ < 0.6 停用 judge |
| 每月 | 黄金集 + 留出集 | 全量 + 人工抽检 20 条 | 半天 | 清脏 case、复核阈值 |

**评测结果落库**（支撑趋势与按 `release_id` 切片，与 `ai_trace` 同库）：

```sql
CREATE TABLE ai_eval_run (
  run_id        varchar(64) PRIMARY KEY,
  release_id    varchar(64) NOT NULL,
  dataset_sha   varchar(64) NOT NULL,
  judge_model   varchar(64) NOT NULL,
  judge_version varchar(64),
  gate_pass     boolean     NOT NULL,
  aggregate     jsonb       NOT NULL,   -- overall + by_scene
  cost_tokens   bigint,
  started_at    timestamptz NOT NULL,
  finished_at   timestamptz
);
CREATE INDEX idx_eval_run_rel ON ai_eval_run (release_id, started_at DESC);

CREATE TABLE ai_eval_case (
  run_id    varchar(64) NOT NULL REFERENCES ai_eval_run(run_id),
  case_id   varchar(32) NOT NULL,
  scene     varchar(8),
  pass      boolean     NOT NULL,
  scores    jsonb,
  failures  jsonb,
  PRIMARY KEY (run_id, case_id)
);
CREATE INDEX idx_eval_case_scene ON ai_eval_case (scene, pass);
```

> 落库只存**分数与失败码**，不存答案原文（与 `ai_trace` 同纪律：原文按 `trace_id` / `doc_id` 反查，别让评测库变成第二份知识库）。

---

## 10. 落地排期（在 `02` P1 内细化，估时上修）

| 阶段 | 内容 | 产物 | 验收 | 人日 |
|---|---|---|---|---|
| **E0** | 数据契约 + 黄金集首版 | `qa.jsonl` ≥ 60 条（目标 100–150，含 `expected_gate` / `forbidden_doc_ids`）+ 字段校验脚本 | 每条 `relevant_ids`、`expected_answer` 人工签字 | 2 |
| **E1** | 确定性层 + 报告 + 门禁 | `checks/` + `report.py` + `gate.py` | 同一 run 跑两次报告**逐字节一致**；红线能拦住 | 1.5 |
| **E2** | judge 部署 + 校准 | `local_judge.py` + 50 条人工标注 + 校准报告 | κ ≥ 0.60，锚点集可复现 | 2 |
| **E3** | DeepEval 指标 + 场景 rubric | `rubrics.py` + 指标跑通 | 6 项指标全部产出，`invalid` < 5% | 1.5 |
| **E4** | CI 接线 + 落库 + 噪声底 | CI job + 两张表 + 3 次重跑 σ | PR 冒烟 ≤ 10 min；趋势可查 | 1.5 |

合计 **8.5 人日**（`02` P1 原估 5–8，上修在 E2 校准与 E4 噪声底——原来这两块被漏算了）。**E1 可以先于 E2 上线**：确定性层不依赖 judge，能立刻拦住编造数字与越权泄漏，收益最高、风险最低。

---

## 11. 验收清单（逐条勾）

- [ ] `qa.jsonl` ≥ 60 条，红线类字段（`must_contain` / `expected_gate` / `forbidden_doc_ids`）齐全
- [ ] 同一 `run.jsonl` 重跑判定，结果完全一致（judge 缓存生效）
- [ ] 10 项确定性检查全部有失败码，红线能真实拦下一条构造 case
- [ ] judge 在内网，`temperature=0`，权重与镜像版本已记录
- [ ] 50 条校准完成，κ ≥ 0.60，TPR/TNR 已记录
- [ ] 锚点集每次门禁前自动跑，漂移 > 0.05 会告警
- [ ] `faithfulness` / `context_precision` / `context_recall` 三项有数字（不是 `[待实测]`）
- [ ] `ai_trace_span` 未建时 A1–A8 记 `N/A`，报告单列 N/A 覆盖率
- [ ] 噪声底由 3 次重跑实测，容差不是拍脑袋
- [ ] 报告含 `release_id` / `dataset_sha` / `judge_version`，不同版本分数不混比
- [ ] PR 冒烟 ≤ 10 分钟，发版前全量能跑完
- [ ] `invalid` 率 > 10% 时本次评测作废

---

## 12. 坑清单（按踩到概率排序）

| # | 坑 | 症状 | 处理 |
|---|---|---|---|
| 1 | 拿生成模型当 judge | `faithfulness` 普遍 0.95+，人工一看全是错 | judge 换 ≥14B、尽量异族，重做校准 |
| 2 | `faithfulness` 当"正确率" | 引废止文件也高分 | 叠加 D2 / D6 / D10；`faithfulness` 只证明"没瞎编" |
| 3 | judge 超时当通过 | 报告一片绿，实际一半没判 | fail-closed，记 `invalid` 并计入失败 |
| 4 | 换 judge 不重跑基线 | 新旧分数直接比，涨跌全是假的 | `judge_version` 进报告，换量具即重设基线 |
| 5 | 上下文解析失败给空数组 | `faithfulness` 虚高、`context_precision` 无意义 | 解析异常直接 `invalid`，不降级为空 |
| 6 | 黄金集进 CI 后被"调参对答案" | 分数涨、线上不涨 | 留出集 30–50 条不进 CI，月度人工跑 |
| 7 | 一个平均值盖住场景差异 | I07 价格类烂透了，总体仍 0.9 | 强制 `by_scene`，价格类单列 |
| 8 | 阈值直接抄 0.85 / 0.90 | 要么天天红要么形同虚设 | 先测噪声底，再定容差（§7.2） |
| 9 | `context_precision` 用滑窗分块 | 一条事实跨多块，分数天然低 | 按条切块，与元数据 16 项同源 |
| 10 | 多轮共用一个会话却按单轮判 | 槽位漂移测不出、串会话也测不出 | 每 case 新会话；多轮 case 内共享 `conversation_id` |
| 11 | 把评测通过当上线安全 | 过拟合黄金集的版本照样翻车 | 评测只管已知分布；线上靠 P0 追踪 + 闸门 + 回流（`02` P2-2） |
| 12 | judge 联网/遥测 | 政策原文出内网，合规直接否 | 不登录云端、CI 出口白名单，只留内网端点 |

---

## 13. 与现有文档的关系

| 文档 | 关系 |
|---|---|
| `05-评测体系/01-Dify1.5.0召回测试与Langfuse接入实战.md` | 检索侧与追踪侧**步骤来源**；本篇不重复其命令，只在数据契约上对接 `run.jsonl` |
| `05-评测体系/02-AI平台可观测落地路线-P0P1P2.md` | **排期与阈值权威**：本篇是 P1-4 / P1-6 的展开，并把 P1 估时从 5–8 人日上修为 8.5 人日 |
| `03-完整业务流程/01-政策解读Agent-RAG完整设计.md` §7.2–7.3 | **档位与防幻觉定义权威**：`expected_gate`、`quote_sim ≥ 0.95` 均引用此处，不自造口径 |
| `07-持续集成与迭代/03-CICD落地方案.md` 阶段 4 | **门禁执行位置**：本篇给脚本与退出码，它给流水线与触发条件 |
| `06-踩过的坑/01-实战问题清单.md` | **用例来源**：每条问题的"评测标准"可直接转成红线断言 |
| `02-技术选型与组件/06-模型与硬件性能基线.md` | **成本换算依据**：judge 时长按此处的实测吞吐计算 |

---

## 14. 30 秒口径（面试可直接背）

> 回答侧评测分三层：确定性层用代码判 `must_contain`、编造数字、引用存在性、档位和越权泄漏，零成本、可复现、当红线；语义层用 DeepEval 调内网自建的 14B judge 算 `faithfulness` 和上下文精确率，judge 是量具不是裁判，先在 50 条人工标注上校准到 κ ≥ 0.6 才上岗，失败一律记无效不记通过；Agent 行为层不用轨迹大模型指标——Dify 1.5.0 黑盒给不了 trace，我从中台 18 步 `ai_trace_span` 做结构化断言，缺表就标 N/A 不冒充通过。阈值不抄别人的 0.85，先用同版本重跑三次测噪声底，n 小于 100 只做相对基线不劣化，绝对门禁要等样本够。

---

### 参考来源（核实时间 2026-12-07）

- DeepEval 官方文档《Introduction to LLM Evaluation Metrics》—— 指标分层（RAG / Agent / 多轮 / 安全）、`GEval`、`assert_test`
- DeepEval 官方文档《AI Agent Evaluation Metrics》—— `ToolCorrectness` / `ArgumentCorrectness` / `TaskCompletion` 等轨迹指标**依赖 tracing span**
- RAGAS 官方文档《List of available metrics》与 v0.1.21 文档 —— `faithfulness` / `context_precision` / `answer_relevancy` 口径；新旧两套 API 并存
- Promptfoo 文档《Tracing》与《Evaluate OpenAI Agents》—— `trajectory:*` 断言依赖 OTel span 注入
- Arize Phoenix 文档 —— OTel 原生、自托管、可与 RAGAS/DeepEval 评估器混用
- Dify 企业版 3.14 文档《评测指标》—— 新版内置 Agent 指标（生产 1.5.0 社区版无）
- 站内：`01` 召回指标口径、`02` P1 阈值表、`03` §7.2 档位定义、`07-CICD` 阶段 4 门禁
