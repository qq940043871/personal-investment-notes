# 20 · CI/CD 落地方案：业内常用做法对齐到 AI 平台

> **本篇定位**：把业内通用的 CI/CD 流水线，对齐到这个 AI 平台的特殊性上——**传统 CI/CD 管"代码变了没坏"，AI 平台还要管"知识库变了没坏、模型换了没坏、DSL 改了没坏"**。
> **状态标注**：`[已定]` 方案已确定 ｜ `[设计]` 未落地 ｜ `[待实证]` 需真机验证。
> **版本基线**：生产 Dify **1.5.0** ｜ 中台 Java 微服务 ｜ MinerU 2.0.6 ｜ 知识库 PostgreSQL + Weaviate。

---

## 0. 一页结论

| 项 | 结论 |
|---|---|
| **CI 的本质** | 不只跑单测——**评测集门禁才是 AI 平台 CI 的核心**，代码测试只是前置 |
| **CD 的本质** | 不只发镜像——**发布包（release）= DSL commit + KB 版本 + 模型配置 + 插件锁**，四件一起打 tag |
| **最大差异** | 传统 CI/CD 的制品是"一个 jar / 一个镜像"；AI 平台的制品是"一套会变的东西"——知识库、模型、prompt 都在制品里 |
| **业内常用栈** | GitLab CI（或 GitHub Actions）+ ArgoCD（GitOps）+ Harbor（镜像）+ pytest + DeepEval/RAGAS（评测门禁） |
| **回滚单元** | release_id（见 `09` §3.3），不是镜像 tag——镜像回滚了，知识库还是新的，等于没回滚 |

**一句话判据**：传统 CI/CD 问"代码对不对"，AI 平台的 CI/CD 还要问"**数据对不对、模型对不对、流程对不对**"——三件事缺一件，流水线就是自欺欺人。

---

## 1. 为什么 AI 平台的 CI/CD 比传统软件难

| 维度 | 传统软件 | AI 平台（本项目） | 后果 |
|---|---|---|---|
| **制品** | 一个 jar / 一个镜像 | DSL + 知识库 + 模型配置 + 插件版本 | 回滚要回四件，不是回一件 |
| **测试** | 单元测试 + 集成测试 | 单元测试 + 集成测试 + **评测集回归** | 评测集跑不完 = 没测 |
| **变更频率** | 代码天天变 | 代码天天变 + **知识库每周变** + 模型偶尔换 | 触发器要多维度 |
| **质量度量** | 测试覆盖率 / 缺陷率 | 召回率 / 引用真实率 / 越权拦截率 | 门禁阈值要业务标定 |
| **回滚** | 回镜像 | 回 release（含 KB 版本指针） | 回镜像不回 KB = 半回滚 |
| **环境** | dev / staging / prod | dev / staging / prod + **影子环境** | 灰度前要先影子比对 |

> **核心矛盾**：传统 CI/CD 假设"制品是确定的"，AI 平台的制品是"活的"——知识库每周在变，模型偶尔在换。所以**发布包机制不是可选项，是必需品**（`09` §3.2）。

---

## 2. CI 流水线：业内常用阶段对齐

### 2.1 全景流水线

```text
代码提交 / DSL 变更 / 知识库增量
        │
        ▼
┌─ 阶段 1：代码质量门禁 ─────────────────────────────┐
│  lint（Python: ruff / Java: Checkstyle）            │
│  类型检查（mypy / TypeScript）                        │
│  单元测试（中台 pytest / JUnit）                     │
│  覆盖率门槛 ≥ 80%（中台核心模块）                    │
└─────────────────────────────────────────────────────┘
        │
        ▼
┌─ 阶段 2：DSL 校验（AI 平台特有）──────────────────────┐
│  YAML schema 校验（Chatflow DSL 结构合法性）          │
│  节点引用完整性（HTTP 节点指向的中台接口是否存在）     │
│  变量池引用检查（{#context#} / {#sys.query#} 等）    │
│  敏感信息扫描（DSL 里不能硬编码 API Key / 密码）      │
└─────────────────────────────────────────────────────┘
        │
        ▼
┌─ 阶段 3：知识库导入流水线（AI 平台特有）──────────────┐
│  MinerU 解析 → 分块 → 元数据校验（16 项缺一不可）     │
│  embedding 生成 → 写入 staging 向量库                │
│  导入后自动跑召回抽检（随机 50 条 query）              │
└─────────────────────────────────────────────────────┘
        │
        ▼
┌─ 阶段 4：评测集门禁（AI 平台 CI 的核心）─────────────┐
│  跑 qa.jsonl（固定测试集，不许临时改题）               │
│  recall@5 ≥ 0.85 / mrr ≥ 0.80 / must_contain = 100% │
│  faithfulness ≥ 0.90 / 引用核验通过率 ≥ 0.95         │
│  越权拦截率 = 100%（红线，不可降级）                   │
└─────────────────────────────────────────────────────┘
        │
        ▼
┌─ 阶段 5：镜像构建 + 推送 ─────────────────────────────┐
│  中台：Maven build → Docker image → push Harbor       │
│  MinerU pipeline：Python build → push                  │
│  镜像 tag = release_id（Git commit hash）             │
└─────────────────────────────────────────────────────┘
        │
        ▼
  staging 环境自动部署 + 冒烟测试
```

### 2.2 各阶段详解

#### 阶段 1 · 代码质量门禁（业内标准，无差异）

| 检查项 | 工具 | 门槛 |
|---|---|---|
| Python lint | `ruff` | 0 error |
| Java lint | `Checkstyle` / `SpotBugs` | 0 error |
| 类型检查 | `mypy`（Python）/ IDE 内置（Java） | 核心模块 0 error |
| 单元测试 | `pytest`（中台 Python 侧）/ `JUnit`（Java 中台） | 全绿 |
| 覆盖率 | `pytest-cov` / `JaCoCo` | 核心模块 ≥ 80% |
| 依赖安全 | `pip-audit` / `OWASP Dependency-Check` | 0 critical |

> 这一段和传统软件 CI 完全一样，不展开。**真正拉开差距的是阶段 2–4**。

#### 阶段 2 · DSL 校验（AI 平台特有，业内做法）

Dify Chatflow DSL 是 YAML，**当代码管**（`05` 决策十），所以 CI 必须校验它。

| 检查项 | 为什么需要 | 怎么做 |
|---|---|---|
| **YAML schema 校验** | 手改 YAML 容易漏字段、加错类型 | 用 Dify 1.5.0 的 DSL schema 做 `jsonschema` 校验 |
| **节点引用完整性** | HTTP 节点指向的中台接口被删了，运行时才报 404 | 解析 DSL 里所有 HTTP 节点 URL，和中台 OpenAPI spec 比对 |
| **变量池引用检查** | `{#context#}` 拼错 → 检索结果不注入 → 答案空 | 正则提取所有 `{#xxx#}` 引用，和 Dify 1.5.0 的系统变量白名单比对 |
| **敏感信息扫描** | DSL 里硬编码 API Key = 泄露 | `gitleaks` / `trufflehog` 扫 DSL 文件 |
| **DSL 版本兼容** | 1.5.0 的 DSL 和 1.20.0 不完全兼容 | 校验 DSL version 字段 == 1.5.0（生产基线） |

```yaml
# .gitlab-ci.yml 片段：DSL 校验
dsl-lint:
  stage: validate
  script:
    - pip install jsonschema gitleaks
    - python scripts/validate_dsl.py dify-dsl/*.yml --schema dify-1.5.0-schema.json
    - python scripts/check_node_refs.py dify-dsl/*.yml --openapi openapi-middleware.json
    - gitleaks detect --source dify-dsl/ --no-git
  rules:
    - changes:
        - "dify-dsl/**/*.yml"
```

#### 阶段 3 · 知识库导入流水线（AI 平台特有，业内做法）

知识库不是代码，但**变更频率比代码高**——每周都有新政策文件入库。业内通用做法：**把知识库变更也做成 CI 流水线**。

```text
新政策文件 PDF
    │
    ▼
MinerU 解析（pipeline / vlm 双后端页级路由）
    │
    ▼
分块（按「条」切，>512 token 按款再切，每块带条头）
    │
    ▼
元数据校验（16 项缺一不可，缺一 → 拒绝入库 + 告警）
    │
    ▼
embedding 生成（bge-m3 / Qwen embedding）
    │
    ▼
写入 staging 向量库（与生产隔离）
    │
    ▼
自动跑召回抽检（随机 50 条 query，看 recall@5 是否达标）
    │
    ▼
通过后 → 人工审批 → 合并到生产库
```

| 环节 | 业内常用工具 | 本项目对齐 |
|---|---|---|
| 文档解析 | MinerU / Unstructured.io / LlamaIndex Reader | MinerU 2.0.6（`14` 篇源码级） |
| 分块 | LangChain `RecursiveCharacterTextSplitter` / 自定义 | 按「条」切，自维护分块器（`16` 篇） |
| 元数据校验 | 自定义 schema 校验脚本 | 16 项缺一不可（`05` 决策八） |
| embedding | OpenAI / BGE / 通义千问 embedding | 内网自建，合规不出网 |
| 向量库 | Weaviate / Milvus / pgvector | Dify 1.5.0 默认 Weaviate（`17` 篇） |
| 召回抽检 | `rag-eval-lite` / 自定义脚本 | `rag-eval-lite` 零依赖基线（`10` 篇 P1） |

> **关键纪律**：知识库导入流水线**必须跑在 staging 库**，不许直接写生产库。抽检通过 + 人工审批后才合并。这是"数据 CI"和"代码 CI"最大的不同——**数据错了影响面比代码大**。

#### 阶段 4 · 评测集门禁（AI 平台 CI 的核心）

这是传统 CI/CD 没有的阶段，也是 AI 平台 CI 最有价值的部分。

| 门禁项 | 阈值 | 来源 | 不可降级？ |
|---|---|---|---|
| `recall@5` | ≥ 0.85 | `10` 篇 P1-5 阈值表 | 否（可降级但需审批） |
| `mrr` | ≥ 0.80 | 同上 | 否 |
| `must_contain` 通过率 | = 100% | 同上 | **是（硬红线）** |
| `faithfulness` | ≥ 0.90 | 同上 | 否 |
| 引用核验通过率 | ≥ 0.95 | 同上 | 否 |
| **越权拦截率** | = 100% | `03` §7.2 验收口径 | **是（硬红线）** |
| 数字一致率 | = 100% | 同上 | **是（硬红线）** |

**三条纪律**（`10` 篇 P2-1 已定义，这里展开执行细节）：

1. **门禁跑的是固定测试集**——`qa.jsonl` 进 Git，变更走 PR，`relevant_ids` 必须人工核对，不许模型生成。
2. **红灯只允许两种处理**：修问题，或显式批准降级并记录原因与责任人。禁止"重跑一次碰运气"。
3. **评测集本身要版本化**——每次改分块策略 / 换 embedding / 改 DSL，都跑同一份 `qa.jsonl`，前后对比。

```yaml
# .gitlab-ci.yml 片段：评测门禁
eval-gate:
  stage: test
  script:
    - pip install git+https://github.com/narayana006/rag-eval-lite
    - python scripts/run_eval.py --qa qa.jsonl --staging-url http://staging-dify:5001
    - python scripts/check_gate.py --report eval-report.json
      # 退出码 0 = 全过，1 = 有红线未过，2 = 有非红线未过
  artifacts:
    paths:
      - eval-report.json
    expire_in: 30 days
  rules:
    - changes:
        - "dify-dsl/**/*.yml"
        - "qa.jsonl"
        - "knowledge-base/**/*"
    - when: manual  # 发版前必跑
```

> **业内常见坑**：评测门禁跑在 staging 环境，但 staging 的向量库和生产不同步 → 门禁过了上线还是翻车。**解法：staging 向量库每次发版前从生产同步一份快照**，保证门禁跑的是和生产等价的数据。

#### 阶段 5 · 镜像构建（业内标准）

| 组件 | 构建方式 | 镜像 tag |
|---|---|---|
| 中台（Java） | `mvn package` → `docker build` → push Harbor | `middleware-{release_id}` |
| MinerU pipeline | `pip install` → `docker build` → push | `mineru-pipeline-{release_id}` |
| Dify | **不自己构建**，用官方镜像 + 自定义 `.env` | 官方 tag + release_id label |

> Dify 不自己构建镜像——升级走官方镜像 pull + `.env` 配置变更（`05` 决策十三）。自己构建 Dify 镜像是"二开债"的起点。

---

## 3. CD 流水线：业内常用阶段对齐

### 3.1 全景流水线

```text
CI 全绿
    │
    ▼
┌─ 阶段 1：生成发布包（release）──────────────────────┐
│  release_id = Git commit hash + KB 版本 + 模型配置  │
│  四件一起打 tag：DSL commit / KB 指针 / 模型 / 插件  │
│  写入 release 表（`09` §5 数据模型）                │
└─────────────────────────────────────────────────────┘
        │
        ▼
┌─ 阶段 2：staging 部署 + 冒烟 ───────────────────────┐
│  ArgoCD 同步 staging 中台镜像                       │
│  DSL 导入 staging Dify                              │
│  staging 向量库同步生产快照                          │
│  冒烟测试：10 条核心 query 全链路跑通                │
└─────────────────────────────────────────────────────┘
        │
        ▼
┌─ 阶段 3：影子流量比对 ──────────────────────────────┐
│  复制一份线上请求给新 release，不返回给用户          │
│  比对答案差异、越权拦截、成本增量                    │
│  通过 → 进入灰度；不通过 → 阻断                     │
└─────────────────────────────────────────────────────┘
        │
        ▼
┌─ 阶段 4：灰度发布 ─────────────────────────────────┐
│  按会话维度分流（不是按请求！见 `09` §3.1）         │
│  5% → 20% → 50% → 100%，每档观察指标               │
│  指标劣化 → 自动回切 v1（熔断）                     │
└─────────────────────────────────────────────────────┘
        │
        ▼
┌─ 阶段 5：全量 + 旧版本下线 ─────────────────────────┐
│  存量会话全部收敛（绑定表无活跃旧版本记录）          │
│  旧 release 标记 disabled，保留 30 天用于追溯        │
└─────────────────────────────────────────────────────┘
```

### 3.2 各阶段详解

#### 阶段 1 · 生成发布包

```python
# scripts/create_release.py（伪代码）
release_id = f"rel-{git_commit_hash[:8]}-{kb_version}-{model_config_hash}"

release = {
    "release_id": release_id,
    "dsl_commit": git_commit_hash,        # DSL 的 Git commit
    "kb_version": kb_version,            # 知识库/索引版本指针
    "model_config": model_config_json,    # 模型 + 参数 + prompt 版本
    "plugin_lock": plugin_versions_json, # 插件版本锁
    "eval_report": eval_report_path,     # 上线前评测集结果（门槛证据）
}
# 写入 release 表（`09` §5）
```

> **为什么不直接用镜像 tag 当 release**：镜像 tag 只代表中台代码，不代表知识库和 DSL。**回滚镜像 ≠ 回滚 release**——回滚了镜像但知识库还是新的，等于半回滚。release_id 才是回滚单元。

#### 阶段 2 · staging 部署（业内 GitOps 做法）

| 组件 | 部署方式 | 工具 |
|---|---|---|
| 中台 | ArgoCD 监听 Git 仓库的 Helm values 变更 → 同步 K8s | ArgoCD |
| DSL | CI 调 Dify API 导入 staging 应用 | Dify API |
| 向量库 | staging 从生产同步快照（发版前一次性） | 自定义脚本 |
| Dify | 不动（staging 用独立 Dify 实例） | docker-compose |

```yaml
# ArgoCD Application（staging）
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: middleware-staging
spec:
  source:
    repoURL: https://gitlab.internal/middleware.git
    targetRevision: main
    path: deploy/helm
  destination:
    server: https://kubernetes.default.svc
    namespace: staging
  syncPolicy:
    automated:
      prune: true
      selfHeal: true
```

#### 阶段 3 · 影子流量比对（业内 Canary 做法）

这是灰度前的"安全网"——**新版本先接影子流量，不返回给用户，只比对**。

| 比对项 | 判定 | 不通过的后果 |
|---|---|---|
| 答案差异可解释 | 差异来自 DSL 变更或知识库变更，不是随机波动 | 阻断灰度 |
| 新增越权 | 影子流量里越权拦截率 > 0 | **阻断，红线** |
| 成本增量 | token 消耗增量 ≤ 20% | 阻断，需评估 |
| P95 延迟 | 不劣化超过 10% | 阻断 |

```python
# 影子流量实现（伪代码）
def shadow_compare(request):
    v1_answer = call_dify(app_v1, request)   # 线上正常返回
    v2_answer = call_dify(app_v2, request)    # 影子调用，结果不返回
    diff = compare(v1_answer, v2_answer)
    log_shadow_diff(request.trace_id, v1_answer, v2_answer, diff)
    return v1_answer  # 用户只看到 v1
```

#### 阶段 4 · 灰度发布（详见 `09` 篇）

这里只列和 CI/CD 流水线的衔接点：

| 灰度阶段 | 流量比例 | 观察指标 | 自动回切条件 |
|---|---|---|---|
| 1 | 5% | 拒答率 / P95 / 成本 | 拒答率 > 基线 × 2 |
| 2 | 20% | 同上 + 越权拦截 | 越权 > 0（红线） |
| 3 | 50% | 同上 + 用户反馈 | 负反馈率突增 |
| 4 | 100% | 全量观察 | — |

> **会话粘性是灰度的前提**（`09` §3.1）：按会话锁版本，不是按请求。权重调整只影响新会话，存量会话继续跑完。

#### 阶段 5 · 全量 + 旧版本下线

```sql
-- 旧版本下线检查
SELECT COUNT(*) FROM session_binding
WHERE release_id = 'old-release-id'
  AND expire_at > now();
-- 结果 = 0 → 可以下线
-- 结果 > 0 → 还有存量会话在跑，等收敛
```

旧 release 标记 `disabled`，保留 30 天用于事后追溯（`09` §5 数据模型）。**不立即删除**——出了问题要能回溯"当时线上跑的是哪一版"。

---

## 4. 触发器：什么变更触发什么流水线

| 变更类型 | 触发 CI | 触发 CD | 备注 |
|---|---|---|---|
| 中台代码提交 | ✅ 阶段 1–2 | staging 自动部署 | 代码合并 → CI → staging |
| DSL 变更（PR） | ✅ 阶段 2–4 | 影子 → 灰度 | DSL 是代码，走 PR + review |
| 知识库增量导入 | ✅ 阶段 3–4 | 人工审批后合并 | 数据 CI，不自动上生产 |
| 模型更换 | ✅ 阶段 4（评测门禁） | 影子 → 灰度 | 模型变更影响面大，必须全量评测 |
| 插件版本变更 | ✅ 阶段 2（DSL 校验） | staging 验证 | 插件锁版本（`09` §3.2） |
| Dify 版本升级 | ✅ 阶段 4（全量回归） | 独立环境全量回归 → 上线 | `05` 决策十三，不走常规 CD |
| 配置变更（.env） | ❌ 不走 CI | 手动 + 评审 | 配置不走流水线，走变更管理 |

> **关键原则**：**代码走 CI，数据走审批，模型走评测**。三类变更的流水线不同，不能混在一个 pipeline 里。

---

## 5. 工具链选型（业内常用，本项目对齐）

| 环节 | 业内常用 | 本项目选型 | 理由 |
|---|---|---|---|
| CI 引擎 | GitLab CI / GitHub Actions / Jenkins | **GitLab CI** | 自建 GitLab，CI 原生集成 |
| CD / GitOps | ArgoCD / Flux / Spinnaker | **ArgoCD** | K8s 原生，GitOps 声明式 |
| 镜像仓库 | Harbor / Docker Hub / AWS ECR | **Harbor** | 自建，合规不出网 |
| 代码质量 | SonarQube / CodeClimate | **SonarQube** | 多语言支持，Java + Python |
| Python 测试 | pytest / unittest | **pytest** | 业内标准 |
| Java 测试 | JUnit / TestNG | **JUnit 5** | Spring Boot 标准 |
| DSL 校验 | jsonschema / yamllint | **jsonschema + 自定义脚本** | Dify DSL 无官方 schema，需自建 |
| 评测门禁 | DeepEval / RAGAS / promptfoo | **DeepEval 或 RAGAS 二选一** | `10` 篇 P1-4，不混用 |
| 召回基线 | rag-eval-lite / 自定义 | **rag-eval-lite** | 零依赖，先建基线 |
| 知识库 CI | 自定义 / Airflow / Prefect | **自定义脚本 + GitLab CI** | 轻量，不引入编排引擎 |
| 告警 | Prometheus + Alertmanager | **同左** | `10` 篇 P2-4 四类告警 |

> **选型纪律**：不引入新工具除非现有工具覆盖不了。Airflow / Prefect 对这个规模过重——知识库导入流水线用 GitLab CI + 自定义脚本足够。

---

## 6. 流水线编排示例（GitLab CI 完整配置）

```yaml
# .gitlab-ci.yml
stages:
  - validate
  - test
  - build
  - deploy-staging
  - eval
  - release

variables:
  DIFY_STAGING_URL: "http://staging-dify:5001"
  MIDDLEWARE_IMAGE: "harbor.internal/middleware"
  RELEASE_ID: "${CI_COMMIT_SHORT_SHA}"

# ── 阶段 1：代码质量 ──────────────────────────────
code-quality:
  stage: validate
  script:
    - ruff check middleware-python/
    - mvn checkstyle:check middleware-java/
    - pytest middleware-python/tests/ --cov --cov-fail-under=80
  rules:
    - changes: ["middleware-python/**/*", "middleware-java/**/*"]

# ── 阶段 2：DSL 校验 ─────────────────────────────
dsl-lint:
  stage: validate
  script:
    - python scripts/validate_dsl.py dify-dsl/*.yml --schema dify-1.5.0-schema.json
    - python scripts/check_node_refs.py dify-dsl/*.yml --openapi openapi-middleware.json
    - gitleaks detect --source dify-dsl/
  rules:
    - changes: ["dify-dsl/**/*.yml"]

# ── 阶段 3：知识库导入（数据 CI）──────────────────
kb-import:
  stage: test
  script:
    - python scripts/import_kb.py --source knowledge-base/incoming/ --target staging
    - python scripts/check_metadata.py --kb staging --strict  # 16 项缺一不可
    - python scripts/rag_eval_lite.py --qa qa.jsonl --url $DIFY_STAGING_URL --sample 50
  rules:
    - changes: ["knowledge-base/incoming/**/*"]
  when: manual  # 数据导入需人工触发

# ── 阶段 4：评测门禁 ─────────────────────────────
eval-gate:
  stage: eval
  script:
    - python scripts/run_eval.py --qa qa.jsonl --staging-url $DIFY_STAGING_URL
    - python scripts/check_gate.py --report eval-report.json
  artifacts:
    paths: ["eval-report.json"]
  rules:
    - changes: ["dify-dsl/**/*.yml", "qa.jsonl", "knowledge-base/**/*"]
    - when: manual  # 发版前必跑

# ── 阶段 5：镜像构建 ─────────────────────────────
build-middleware:
  stage: build
  script:
    - mvn package -DskipTests
    - docker build -t $MIDDLEWARE_IMAGE:$RELEASE_ID middleware-java/
    - docker push $MIDDLEWARE_IMAGE:$RELEASE_ID
  rules:
    - changes: ["middleware-java/**/*"]

# ── 阶段 6：staging 部署 ─────────────────────────
deploy-staging:
  stage: deploy-staging
  script:
    - python scripts/deploy_staging.py --release-id $RELEASE_ID
    - python scripts/smoke_test.py --url $DIFY_STAGING_URL --cases smoke-cases.json
  environment:
    name: staging
  rules:
    - if: $CI_COMMIT_BRANCH == "main"

# ── 阶段 7：生成发布包 + 影子比对 ────────────────
create-release:
  stage: release
  script:
    - python scripts/create_release.py --release-id $RELEASE_ID --eval-report eval-report.json
    - python scripts/shadow_compare.py --v1 app-v1 --v2 app-v2 --duration 24h
  rules:
    - when: manual  # 灰度前人工确认
```

---

## 7. 回滚方案（业内常用 + 本项目对齐）

### 7.1 回滚单元

| 回滚对象 | 单元 | 操作 | 时间 |
|---|---|---|---|
| 中台镜像 | release_id | ArgoCD 改 image tag | ≤ 5 分钟 |
| DSL | release_id 的 dsl_commit | Dify API 导入上一版 DSL | ≤ 5 分钟 |
| 知识库 | release_id 的 kb_version | 路由表改指针，不碰 Dify 配置 | ≤ 1 分钟 |
| 模型配置 | release_id 的 model_config | 路由表改指针 | ≤ 1 分钟 |
| **全量回滚** | **release_id** | **路由表 release_id 改回上一版** | **≤ 5 分钟** |

> **全量回滚 = 改一行路由数据**（`09` §3.3）。不碰 Dify 配置、不改前端、不重建镜像。

### 7.2 回滚触发条件

| 触发条件 | 自动？ | 回滚范围 |
|---|---|---|
| 灰度期间越权拦截率 > 0 | **自动** | v2 摘除，存量会话回 v1 |
| 灰度期间 P95 延迟劣化 > 50% | 自动 | v2 摘除 |
| 灰度期间拒答率 > 基线 × 2 | 自动 | v2 摘除 |
| 人工发现严重 bug | 人工 | 全量回滚到上一 release |
| 知识库导入后召回率骤降 | 人工 | KB 版本回退 + DSL 不变 |

### 7.3 回滚后必做

1. **保留现场**：出问题的 release 标记 `disabled`，不删除。
2. **写复盘**：根因 → 修复 → 回归 → 重新发版。
3. **不跳过评测**：回滚后重新发版，必须重跑评测门禁。

---

## 8. 与现有文档的关系

| 文档 | 关系 |
|---|---|
| `07-持续集成与迭代/01-工程决策.md` 决策十 | **DSL 进 Git 的决策依据**——本篇是它的执行层 |
| `07-持续集成与迭代/01-工程决策.md` 决策十三 | **Dify 升级不走常规 CD**——独立环境全量回归后上线 |
| `07-持续集成与迭代/02-Agent版本路由与灰度发布方案评审.md` | **CD 的发布包机制、会话粘性、回滚单元**——本篇 §3 衔接它 |
| `05-评测体系/02-AI平台可观测落地路线-P0P1P2.md` P2-1 | **CI 门禁的验收标准**——本篇 §2.2 阶段 4 是它的执行细节 |
| `05-评测体系/02-AI平台可观测落地路线-P0P1P2.md` P2-2 | **bad case 回流 SOP**——本篇不重复，引用它 |
| `03-完整业务流程/01-政策解读Agent-RAG完整设计.md` §7.2 | **验收口径**——评测门禁阈值以此为准 |
| `04-关键步骤/01-知识库分级与建库方案.md` | **知识库导入流水线的数据模型**——本篇 §2.2 阶段 3 引用它 |
| `02-技术选型与组件/04-MinerU源码级PDF解析链路.md` | **知识库 CI 的解析环节**——本篇不重复，引用它 |

---

## 9. 面试 / 汇报讲法

**标准版（60 秒）**

> 我们把传统 CI/CD 对齐到 AI 平台的特殊性上。CI 不只跑单测——DSL 校验、知识库导入流水线、评测集门禁三个阶段是 AI 平台特有的。CD 不只发镜像——发布包是 DSL commit + 知识库版本 + 模型配置 + 插件版本四件一起打 tag，回滚单元是 release_id 不是镜像 tag。灰度前先跑影子流量比对，灰度按会话维度分流不是按请求。回滚就是改一行路由数据，5 分钟生效。

**追问「和传统 CI/CD 最大的区别」**

> 传统 CI/CD 的制品是确定的——一个 jar 一个镜像，回滚就是回镜像。AI 平台的制品是活的——知识库每周在变，模型偶尔在换，DSL 天天在改。所以必须引入发布包机制，四件一起打 tag，回滚要回四件不是回一件。这是 AI 平台 CI/CD 和传统软件最本质的区别。

**追问「评测门禁怎么保证不放水」**

> 三条纪律：测试集进 Git 走 PR，`relevant_ids` 必须人工核对；红灯只允许修问题或显式批准降级，禁止重跑碰运气；staging 向量库每次发版前从生产同步快照，保证门禁跑的是和生产等价的数据。

**追问「知识库变更为什么要走 CI 而不是直接导」**

> 知识库变更频率比代码高——每周都有新政策文件入库。如果不走 CI，直接导生产库，导入出错（元数据缺字段、分块错误、embedding 模型不一致）无法回退。走 CI 的好处是：staging 先跑、抽检召回率、人工审批后合并，出问题能回退到上一个 KB 版本。

---

## 10. 待实证清单

| # | 待验证 | 影响 | 验证方式 |
|---|---|---|---|
| 1 | Dify 1.5.0 DSL 导入 API 是否支持版本回退 | 决定 DSL 回滚方式 | 调 `/v1/apps/import` 接口 |
| 2 | staging Dify 实例是否与生产隔离 | 决定 staging 部署方案 | 检查 docker-compose 网络 |
| 3 | 知识库快照同步脚本的耗时 | 决定发版前同步窗口 | 实测全量同步时间 |
| 4 | 影子流量对线上性能的影响 | 决定影子流量采样率 | 压测比对 |
| 5 | ArgoCD 同步中台镜像的延迟 | 决定 staging 部署时间 | 实测同步耗时 |

---

*配套：`07-持续集成与迭代/01-工程决策.md` 决策十/十三（DSL 进 Git / 升级纪律）｜ `07-持续集成与迭代/02-Agent版本路由与灰度发布方案评审.md`（发布包 / 灰度 / 回滚）｜ `05-评测体系/02-AI平台可观测落地路线-P0P1P2.md` P2（CI 门禁 / bad case 回流）｜ `03-完整业务流程/01-政策解读Agent-RAG完整设计.md` §7.2（验收口径）｜ `00-导航.md`*
