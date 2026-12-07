# 17 · Dify 1.5.0 全流程技术栈与模型清单

> **定位**：回答"**一次请求走完七层，每一层背后到底是什么组件、什么模型、什么版本、什么默认参数**"。
> 与 [`02-技术选型与组件/05-Dify1.5.0源码级ChatFlow与RAG执行链路.md`](./02-技术选型与组件/05-Dify1.5.0源码级ChatFlow与RAG执行链路.md) 分工：**15 讲"函数按什么顺序跑"，本篇讲"每一步跑的是什么"**。15 是流程图，本篇是零件清单。
> 与 [`../个人储备/16-技术栈与模型全清单.md`](../个人储备/16-技术栈与模型全清单.md) 分工：16 是**跨系统横向盘点**（MinerU 解析层 + Dify 检索/生成层各一段），本篇是 **Dify 纵向逐层挂载**，精确到默认值和配置文件行号。
>
> **版本锚点**：Dify **1.5.0**（2025-06-25），tag `1.5.0`。
> **源码来源**：GitHub `langgenius/dify` 该 tag 实拉。参数默认值、配置项名、文件行号均按源码原样记录。
>
> ⚠️ **一条前置纪律**：本篇所有"默认值"都是 **1.5.0 源码里的默认值**，不是 UI 上看到的默认值。两者经常不一致——UI 会在创建知识库时覆盖成 4，而代码兜底是 2。**面试被追问"默认多少"时，先说清是"代码兜底"还是"UI 默认"。**

---

## 〇、三十秒速查：七层 × 技术栈

| 层 | 干什么 | 技术栈（具体） | 模型 |
|---|---|---|---|
| ① 入口 | 收 HTTP、建会话、起线程 | nginx + Flask 3.1 + gunicorn 23/gevent | 无 |
| ② 装配 | 备变量池、载会话变量 | PostgreSQL 15 + SQLAlchemy 2.0 | 无 |
| ③ 调度 | 推图、并行分支 | **纯 Python 线程池**（不是 Celery） | 无 |
| ④ 检索节点 | 选库、限流、拼元数据过滤 | PG 子查询 + Redis 滑窗 | 无 |
| ⑤ RAG 内核 | 向量 / 关键词 / 全文三路召回 + 重排 | **Weaviate 1.19.0** + jieba 0.42.1 + 插件 rerank | **embedding（插件）/ rerank（插件）** |
| ⑥ 生成 | 渲染 prompt、注入 memory、调 LLM | Jinja2 + tiktoken + 推理服务 | **Qwen2.5-7B-Instruct（AWQ 4bit）** |
| ⑦ 输出 | 事件转 SSE | Flask 流式响应 + 线程队列 | 无 |

**一句话**：**七层里只有第⑤⑥层有模型，其余五层全是"数据搬运 + 流程控制"**。这解释了为什么"Dify 慢"通常不在模型，而在检索和序列化。

---

## 一、全景：组件视角，不是代码视角

15 篇的图是"函数调用链"，本篇先给一张**进程/容器视角**的图——面试问"你们部署了几套东西"时看这张。

```
                    ┌──────────────┐
   浏览器 ──────────▶│   nginx      │  latest
                    └──────┬───────┘
                           │
                    ┌──────▼───────────────────┐
                    │  dify-api  1.5.0         │  Flask + gunicorn(gevent)
                    │  ├─ Web 进程（同步 WSGI） │
                    │  └─ Celery worker（异步） │
                    └──┬────┬────┬────┬────────┘
                       │    │    │    │
        ┌──────────────┘    │    │    └──────────────┐
        │                   │    │                   │
   ┌────▼─────┐   ┌─────────▼──┐ │        ┌──────────▼─────────┐
   │postgres  │   │  redis     │ │        │ dify-plugin-daemon │
   │15-alpine │   │  6-alpine  │ │        │ 0.1.2-local        │
   │元数据/分段│   │队列/缓存/锁│ │        │ 独立进程 + 独立 venv│
   └──────────┘   └────────────┘ │        └──────────┬─────────┘
                                 │                   │
                    ┌────────────▼──────┐   ┌────────▼─────────┐
                    │ weaviate 1.19.0   │   │ GPUStack / vLLM  │
                    │ （向量库，可换）   │   │ Qwen2.5-7B-AWQ   │
                    └───────────────────┘   └──────────────────┘
```

| 容器 | 镜像 | 作用 | 能不能省 |
|---|---|---|---|
| `api` | `langgenius/dify-api:1.5.0` | Flask + Celery worker（同镜像两个进程） | 不能 |
| `web` | `langgenius/dify-web:1.5.0` | Next.js 前端 | 只用 API 可省 |
| `db` | `postgres:15-alpine` | 元数据、分段、会话变量、关键词倒排表 | 不能 |
| `redis` | `redis:6-alpine` | Celery broker + 缓存 + 分布式锁 | 不能 |
| `sandbox` | `langgenius/dify-sandbox:0.2.12` | Code 节点执行隔离 | 不用 Code 节点可省 |
| `plugin_daemon` | `langgenius/dify-plugin-daemon:0.1.2-local` | 模型/工具插件宿主 | **不能省（1.5.0 起）** |
| `weaviate` | `semitechnologies/weaviate:1.19.0` | 向量库（26 选 1） | 可换 |
| `ssrf_proxy` | `ubuntu/squid:latest` | 出站白名单 | 内网可省 |
| `nginx` | `nginx:latest` | 反代 + 静态 | 可省 |

> 💡 **1.5.0 的架构分水岭就在 `plugin_daemon` 这一行**。1.4 之前模型供应商是核心代码的一部分，1.5.0 全部搬进插件进程。这不是"多了一个容器"，是**模型接入从"改代码"变成"装插件"**。

---

## 二、第①层 入口：nginx + Flask + gunicorn/gevent

### 2.1 组件与版本

| 组件 | 版本 | 事实来源 |
|---|---|---|
| Python | `>=3.11,<3.13` | `api/pyproject.toml` |
| Web 框架 | **Flask `~=3.1.0`** | 同上 |
| WSGI 服务器 | gunicorn `~=23.0.0` | 同上 |
| 并发模型 | gevent `~=24.11.1` | 同上 |
| 序列化 | pydantic `~=2.11.4` | 同上 |
| 流式传输 | Flask `Response(generator)` | `app_generator` 层 |

### 2.2 为什么是 Flask 而不是 FastAPI

这是个高频追问，而且答案不是"历史包袱"这么敷衍：

| 维度 | Flask + gevent | FastAPI + uvicorn |
|---|---|---|
| 流式 | `Response(generator)` 天然支持 | 也支持（`StreamingResponse`） |
| 生态 | 1.5.0 的 ORM/蓝图/Celery 全是同步栈 | 要混 async |
| 改造代价 | — | 图引擎、ORM、Celery 三处都要重写 |

> 源码里 `starlette==0.41.0` 确实在依赖表里，但只用于个别工具链，**主服务不是 ASGI**。面试别说"我们用了 FastAPI"，会被一句"哪个文件"问住。

### 2.3 SSE 的传输链

```
浏览器 fetch(stream) → nginx（proxy_buffering off）→ Flask Response(generator)
   → AdvancedChatAppGenerateTaskPipeline._process_stream_response()
   → yield "data: {...}\n\n"
```

**这条链上唯一的技术栈要点**：nginx 必须关 `proxy_buffering`，否则分片被攒成一坨——**"前端看不到打字机效果"90% 是这个原因，不是模型慢**。

---

## 三、第②层 装配：PostgreSQL 里的四张表

这一层没有模型，但有**数据落点**。面试问"会话变量存哪"就靠这一节。

| 数据 | 表 | 关键字段 | 谁写 |
|---|---|---|---|
| 会话 | `conversations` | `id` / `app_id` / `from_source` | Generator |
| 消息 | `messages` | `answer` / `tokens` / `parent_message_id` | TaskPipeline |
| 会话变量 | `conversation_variables` | `conversation_id` / `name` / `value` | **VariableAssignerNode 显式写** |
| 分段 | `document_segments` | `content` / `keywords` / `index_node_id` / `status` | IndexingRunner |

| 组件 | 版本 | 作用 |
|---|---|---|
| PostgreSQL | `15-alpine` | 以上四张表 + 元数据 |
| SQLAlchemy | `~=2.0.29` | ORM |
| psycopg2 | `~=2.9.6` | 驱动 |
| 连接池 | `SQLALCHEMY_POOL_SIZE` 默认 30 / `MAX_OVERFLOW` 10 | `configs/middleware/__init__.py` |

> ⚠️ **一个常被说错的点**：会话变量**不是**"一轮结束统一回写"。15 篇查过 `app_runner` / `workflow_entry` / `generate_task_pipeline` 三处都没有回写逻辑，真正写库的是 `VariableAssignerNode` v2 → `ConversationVariableUpdater.update()` + `flush()`。**只有变量赋值节点能改会话变量，LLM 的输出不会自动落进去。**

---

## 四、第③层 调度：纯 Python 线程池，不是 Celery

这是最容易被误解的一层。很多人以为"Dify 的图执行是 Celery 跑的"——**不是**。

| 能力 | 实现 | 技术栈 |
|---|---|---|
| 单节点推进 | `GraphEngine._run()` 主循环 | 纯 Python `while` + 队列 |
| 并行分支 | `_run_parallel_branches()` | `concurrent.futures.ThreadPoolExecutor` |
| 节点重试 | `_run_node()` 内 `retry` 循环 | 纯 Python |
| 步数上限 | `max_steps` 配置 | 纯 Python |
| **Celery 干什么** | **只跑离线索引、清理任务** | `CELERY_BROKER_URL` |

```python
# extensions/ext_celery.py
celery_app = Celery(
    app.name,
    task_cls=FlaskTask,
    broker=dify_config.CELERY_BROKER_URL,
    backend=dify_config.CELERY_BACKEND,
    task_ignore_result=True,     # ← 不存结果，只做"派活"
)
```

| Celery 配置 | 默认 | 说明 |
|---|---|---|
| `CELERY_BROKER_URL` | `redis://.../1` | 与缓存分库 |
| `CELERY_BACKEND` | `redis://.../2` | 同上 |
| `task_ignore_result` | `True` | **不存结果**，所以别指望从 backend 查任务返回值 |
| Sentinel | `CELERY_USE_SENTINEL=False` | 生产高可用才开 |

> 💡 **为什么图执行不走 Celery**：图执行是**请求内同步等待**的（用户等着 SSE），Celery 是"投递即返回"。把图丢进 Celery，SSE 就得跨进程回传，架构复杂十倍换不来收益。**Celery 只用在"用户不需要等"的地方**——这是很干净的一条边界。

---

## 五、第④层 检索节点：SQL 子查询 + Redis 滑窗

这一层也没有模型，但有两个"看不见的组件"。

### 5.1 可用库筛选：不是遍历，是一条 SQL 子查询

```sql
-- 15 篇 §5.3 已核，这里是"技术栈"视角
WHERE indexing_status = 'completed'
  AND enabled = TRUE
  AND archived = FALSE
  AND provider = 'vendor'
  AND id IN (:dataset_ids)
```

| 判据 | 类型 | 后果 |
|---|---|---|
| `indexing_status == "completed"` | 枚举 | 索引没跑完的库**静默跳过** |
| `enabled == True` | 布尔 | 被禁用的库不报错，直接消失 |
| `archived == False` | 布尔 | 归档库同上 |
| `DocumentSegment.status == "completed"` | 枚举 | 父块回查时再筛一次 |

> ⚠️ **"库里有文档但检索为空"的头号原因就是这四个条件**。它们全是**静默过滤**，日志里一行都不打。

### 5.2 限流：Redis 滑动窗口

| 项 | 实现 |
|---|---|
| 存储 | Redis（与缓存共用实例） |
| 粒度 | 按 `tenant_id` |
| 窗口 | 滑动窗口计数（`knowledge_retrieval` 限流配置） |
| 触发后 | 抛 `RateLimitExceededError`，节点失败 |

### 5.3 元数据过滤：三档，不调模型

| 档位 | 行为 | 实现 |
|---|---|---|
| `disabled` | **直接返回空**（不是"不过滤"） | 提前 return |
| `automatic` | LLM 抽取条件 | 调一次 LLM 生成过滤表达式 |
| `manual` | 用户填的固定条件 | 直接拼进向量库 filter |

> ⚠️ `disabled` 返回空是**反直觉的设计**：名字叫"禁用"，行为是"查不出东西"。配错了会以为是检索坏了。

---

## 六、第⑤层 RAG 内核：唯一"重技术栈"的一层

这一层是全文重点，因为**面试问"你们 RAG 怎么做的"，答的全在这一层**。

### 6.1 三路召回：并发，但共享一个 30 秒死线

| 路 | 触发条件 | 实现 | 技术栈 |
|---|---|---|---|
| 向量 | `semantic_search` 或 `hybrid_search` | `Vector.search_by_vector()` | Weaviate / 26 选 1 |
| 关键词 | `keyword_search` 或 `hybrid_search` | `Keyword.search()` | **jieba 0.42.1 + PG 倒排表** |
| 全文 | `full_text_search` | `Vector.search_by_full_text()` | 向量库自带全文能力 |

```python
# retrieval_service.py :: retrieve —— 三路丢线程池
with ThreadPoolExecutor(max_workers=len(tasks)) as executor:
    futures = [executor.submit(...) for ...]
    wait(futures, timeout=30)      # ← 统一死线，不是每路各 30 秒
```

| 参数 | 值 | 后果 |
|---|---|---|
| 并发方式 | `ThreadPoolExecutor` | 每路一个线程 |
| 总超时 | **`wait(timeout=30)`** | 任一路慢，整轮最多等 30 秒 |
| 异常处理 | 每路 `try/except` 收进 `exceptions` 列表 | **单路失败不阻断其他路** |

> 💡 **"三路并发 + 统一死线 + 单路容错"** 这三个词连起来说，比"我们用了混合检索"专业得多。

### 6.2 embedding：插件提供，库级绑定，换模型=重建

| 项 | 事实 |
|---|---|
| 提供方 | **插件**（`model_providers` 核心目录只剩 `__base`） |
| 绑定粒度 | **Dataset 级**（一个库一个 embedding 模型） |
| 我们的通道 | GPUStack 插件（0.0.8 → 0.0.23） |
| 我们的口径 | **1024 维中文 embedding**，具体型号属部署配置 |
| 换模型代价 | **全库重建**（向量空间不可比） |

```python
# vector_factory.py :: Vector._get_embeddings
embedding_model = model_manager.get_model_instance(
    tenant_id=self._dataset.tenant_id,
    provider=self._dataset.embedding_model_provider,   # ← 库级属性
    model_type=ModelType.TEXT_EMBEDDING,
)
```

> ⚠️ **多库检索有个硬约束**（`dataset_retrieval.py`）：多个库的 `embedding_model` 不一致时，**必须配 rerank**，否则拒绝合并。原因是不同模型的分数不可比——这不是 Dify 的限制，是向量空间的数学事实。

### 6.3 向量库：代码默认是 `None`，不是 Weaviate

这一条要修正一个流传很广的说法。

```python
# configs/middleware/__init__.py
class VectorStoreConfig(BaseSettings):
    VECTOR_STORE: Optional[str] = Field(..., default=None)   # ← 代码层无默认
```

| 层 | 默认值 |
|---|---|
| **代码** | `None` → 不配就抛 `ValueError("Vector store must be specified.")` |
| **docker-compose** | `VECTOR_STORE=weaviate` |
| **UI 新建知识库** | 跟随环境变量 |

**准确说法**：**"docker-compose 默认给 Weaviate，代码层强制显式配置"**。说"默认 Weaviate"不算错，但被追问"哪个文件"就露馅。

| 组合 | 版本 | 什么时候选 |
|---|---|---|
| weaviate | `1.19.0` | 开箱即用，混合检索原生 |
| qdrant | `langgenius/qdrant:v1.7.3` | 过滤性能要求高 |
| pgvector | `pgvector/pgvector:pg16` | 不想多一个中间件 |
| milvus | `v2.5.0-beta` + etcd 3.5.5 + minio | 亿级 |
| elasticsearch | `8.14.3` | 已有 ES 集群 |

**Weaviate 的三个默认参数**（`configs/middleware/vdb/weaviate_config.py`）：

| 参数 | 默认 | 说明 |
|---|---|---|
| `WEAVIATE_GRPC_ENABLED` | `True` | gRPC 比 HTTP 快，但防火墙要放行 |
| `WEAVIATE_BATCH_SIZE` | `100` | 写入批大小 |
| `WEAVIATE_ENDPOINT` | `None` | 必填 |

### 6.4 分数语义：`score = 1 - distance`，这是跨库不可比的根因

```python
# weaviate_vector.py
.with_additional(["vector", "distance"])
score = 1 - res["_additional"]["distance"]     # ← 距离转相似度
content["certainty"] = kwargs.get("search_distance")   # ← 阈值走 certainty
```

| 库 | score 语义 | 阈值字段 |
|---|---|---|
| weaviate | `1 - distance` | `certainty` |
| qdrant | cosine 直接返回 | `score_threshold` |
| pgvector | `1 - cosine_distance` | 同上 |
| 关键词路 | **候选集内 TF-IDF 余弦** | — |

> ⚠️ **四个来源、四种口径**。所以 11 篇说的"多库 score 不同源"不是配置问题，是**四套打分语义本来就不同**。把 0.5 当"及格线"跨库用，是典型的自欺欺人。

### 6.5 关键词：jieba 0.42.1 + PG 倒排表，不是 BM25

| 环节 | 实现 | 关键参数 |
|---|---|---|
| 分词 | `jieba.analyse.extract_tags` | **`max_keywords_per_chunk = 10`** |
| 存储 | `DatasetKeywordTable.keyword_table`（JSON） | `KEYWORD_DATA_SOURCE_TYPE=database` |
| 检索 | 查倒排表 → 按命中数排序 | — |
| 并发锁 | `redis_client.lock("keyword_indexing_lock_{dataset_id}", timeout=600)` | — |

```python
# jieba.py:18
max_keywords_per_chunk: int = 10        # ← 第 11 个词之后不进倒排表
```

> 💡 **"关键词只取 10 个"是个真实的召回上限**：长尾术语（比如政策文号"云发改价格〔2024〕xx号"）排不进前 10，关键词路就永远召回不到。**这是调 `topK` 才能解决的事，换 rerank 模型没用。**

### 6.6 rerank：三种状态，默认关闭

> 严格说 `RerankMode` 枚举只有**两个值**（`weighted_score` / `reranking_model`），"关闭"是 `reranking_enable=False` 这个开关，不是第三个枚举值。下面按"三种状态"列，是为了对齐 UI 上的三个选项。

| 状态 | 枚举值 | 实现 | 需不需要模型 |
|---|---|---|---|
| 关闭 | —（`reranking_enable=False`） | 直接用召回分 | 否 |
| 加权融合 | `weighted_score` | `WeightRerankRunner` | 否（纯算术） |
| 模型重排 | `reranking_model` | `RerankModelRunner` | **是（Cross-Encoder 插件）** |

**加权融合的精确公式**（15 篇 §6.4 已核，这里只记参数）：

```
score = vector_weight × cosine_similarity + keyword_weight × tfidf_cosine
```

| 顺序 | 说明 |
|---|---|
| ① 各自归一化 | 向量分与关键词分先各自 min-max |
| ② 加权求和 | 权重和通常为 1 |
| ③ **阈值截断** | `score_threshold` 在加权**之后** |
| ④ **top_n 截断** | 在排序**之后** |

**`RerankModelRunner` 有一个隐藏行为**（`rerank_model.py`）：

```python
if document.provider == "dify" and document.metadata["doc_id"] not in doc_ids:
    doc_ids.add(document.metadata["doc_id"])
    docs.append(document.page_content)
```

**按 `doc_id` 去重**——同一个 segment 在多路召回里出现多次，只送一次给 rerank。**这既是去重，也意味着 rerank 的候选池比召回条数少。**

### 6.7 默认值：`top_k = 2`

```python
# retrieval_service.py:22-28
default_retrieval_model = {
    "search_method": "semantic_search",
    "reranking_enable": False,
    "reranking_model": {"reranking_provider_name": "", "reranking_model_name": ""},
    "top_k": 2,                       # ← 代码兜底是 2
    "score_threshold_enabled": False,
}
```

| 参数 | 代码兜底 | UI 常见值 | 我们该说哪个 |
|---|---|---|---|
| `top_k` | **2** | 4 | 说"代码兜底 2，我们配 4" |
| `search_method` | `semantic_search` | 混合 | — |
| `reranking_enable` | `False` | 按需 | — |
| `score_threshold_enabled` | `False` | 按需 | — |

> ⚠️ **`top_k=2` 这个默认值很容易被追问**："两段够吗？"正确答法是"默认是 2，实际按场景配 4–8；**默认值偏保守是为了控 token**"。

---

## 七、第⑥层 生成：Qwen2.5-7B + Jinja2 + tiktoken

### 7.1 LLM 规格

| 项 | 值 | 来源 |
|---|---|---|
| 模型 | **Qwen2.5-7B-Instruct** | 08 篇容量卡 |
| 参数量 | 7.6 B | 同上 |
| 层数 / hidden | 28 / 3584 | 同上 |
| Q head / KV head | 28 / **4**（GQA） | 同上 |
| 词表 | 152064 | 同上 |
| 量化 | **AWQ 4bit ≈ 4.5 GB** | 同上 |
| 上下文 | 4K | 同上 |

### 7.2 推理服务

| 方案 | 版本（2025.06） | 定位 |
|---|---|---|
| **vLLM** | 0.9.1 | 多卡服务化，PagedAttention |
| Ollama | v0.9.4 | 本地单机 |
| **GPUStack** | 0.6.2（插件 0.0.8） | **本项目接入主通道** |

**接入路径二选一**：GPUStack 插件（LLM/embedding/rerank/STT/TTS 全覆盖）或 `OpenAI-API-compatible` 插件（指向 `/v1`）。

### 7.3 prompt 渲染：Jinja2 + `{#context#}`

| 环节 | 实现 | 关键点 |
|---|---|---|
| 变量替换 | `VariablePool.convert_template()` | 把 `{{#node.var#}}` 换成值 |
| 上下文注入 | `{#context#}` 占位符 | 数组先 `_fetch_context()` 拼字符串 |
| 模板引擎 | Jinja2 | 节点级 `jinja2_variables` |
| token 计数 | tiktoken / GPT2Tokenizer / embedding tokenizer | 三选一 |

### 7.4 memory：默认 2000 token

```python
# token_buffer_memory.py:29
def get_history_prompt_messages(self, max_token_limit: int = 2000, message_limit: Optional[int] = None):
```

| 参数 | 默认 | 后果 |
|---|---|---|
| `max_token_limit` | **2000** | 超了从最早的消息开始丢 |
| `message_limit` | `None` | 不按条数限，只按 token 限 |
| 丢消息策略 | 保留最后一条（`len(prompt_messages) > 1`） | 不会把历史丢空 |

> 💡 **"多轮对话突然忘事"的第一个排查点就是这个 2000**。它和模型的 4K 上下文不是一个概念——**memory 是 prompt 里的历史预算，不是模型窗口**。

### 7.5 `completion_params` 是透传，没有默认值

```python
# nodes/llm/entities.py
class ModelConfig(BaseModel):
    provider: str
    name: str
    mode: LLMMode
    completion_params: dict[str, Any] = {}     # ← 空字典，没有默认 temperature
```

| 事实 | 后果 |
|---|---|
| 实体层不给默认 temperature | 不填就由**模型供应商插件**决定 |
| 不同插件默认值不同 | 同一个工作流换插件，输出风格会变 |
| UI 上填的值直接透传 | Dify 不做参数校验 |

> ⚠️ **这是"换模型后效果变差"的隐形原因**：不是模型不行，是 `temperature` / `top_p` 的默认值跟着插件变了。**建议在节点里显式写死**。

---

## 八、第⑦层 输出：线程队列 → SSE

| 环节 | 实现 | 技术栈 |
|---|---|---|
| 节点事件 | `GraphEngine` 产出 `QueueEvent` | 纯 Python |
| 事件转换 | `_process_stream_response()` | 纯 Python |
| answer 累加 | 内存字符串拼接 | — |
| token 回填 | 结束后一次性 `_save_message()` | SQLAlchemy |
| 传输 | `yield "data: ...\n\n"` | Flask 流式 |

> 💡 **这一层没有 Redis pub/sub**。事件在**同一进程内**通过队列传递——所以 `api` 容器必须是单进程处理同一请求，**不能靠多 worker 分担同一个 SSE 连接**。这是"部署多个 gunicorn worker 后流式偶发中断"的根因之一。

---

## 九、离线侧：文档进库的技术栈

### 9.1 只有三种索引类型，不是四种

```python
# index_processor/constant/index_type.py
class IndexType(StrEnum):
    PARAGRAPH_INDEX = "text_model"            # 通用分段
    QA_INDEX = "qa_model"                     # Q&A 分段
    PARENT_CHILD_INDEX = "hierarchical_model" # 父子分段
```

| 类型 | 中文名 | 适用 |
|---|---|---|
| `text_model` | 通用分段 | 政策正文、说明书 |
| `qa_model` | Q&A 分段 | 客服问答库 |
| `hierarchical_model` | 父子分段 | 长文档 + 精确召回 |

> ⚠️ **旧版 Dify 的 "Economy"（经济）模式在 1.5.0 已移除**。`processor/` 目录下只有 `paragraph` / `qa` / `parent_child` 三个文件，`economy_index_processor.py` 拉下来是 0 字节（404）。**说"四种分段"是照旧文档背的，会被源码打脸。**

### 9.2 默认分段参数：500 / 50

```python
# models/dataset.py :: DatasetProcessRule
MODES = ["automatic", "custom", "hierarchical"]
PRE_PROCESSING_RULES = ["remove_stopwords", "remove_extra_spaces", "remove_urls_emails"]
AUTOMATIC_RULES = {
    "pre_processing_rules": [
        {"id": "remove_extra_spaces", "enabled": True},    # 默认开
        {"id": "remove_urls_emails", "enabled": False},    # 默认关
    ],
    "segmentation": {"delimiter": "\n", "max_tokens": 500, "chunk_overlap": 50},
}
```

| 参数 | 默认 | 说明 |
|---|---|---|
| `max_tokens` | **500** | 单段上限 |
| `chunk_overlap` | **50** | 重叠 10% |
| `delimiter` | `"\n"` | 自动模式的分段符 |
| `remove_extra_spaces` | **开** | 清多余空白 |
| `remove_urls_emails` | 关 | — |

**分隔符优先级**（`index_processor_base.py`）：

```python
separators=["\n\n", "。", ". ", " ", ""]
```

> 💡 **中文句号 `。` 排第二**，这是 Dify 对中文文档的专门优化。但注意：**它排在全角句号，不是分号 `；`**——政策文件里大量分号并列句，会被切在 `。` 处，导致**一个长条款被切成多段**。这是"政策条款召回不完整"的一个结构性原因。

### 9.3 QA 分段会调 LLM（这条最容易被漏）

```python
# qa_index_processor.py:171
response = LLMGenerator.generate_qa_document(tenant_id, document_node.page_content, document_language)
```

```python
# llm_generator.py:328
model_instance = model_manager.get_default_model_instance(tenant_id=tenant_id, model_type=ModelType.LLM)
model_parameters={"temperature": 0.01, "max_tokens": 2000}
```

| 事实 | 后果 |
|---|---|
| 用**系统默认 LLM**，不是用户选的 | 默认模型换了，QA 质量跟着变 |
| `temperature=0.01` | 几乎确定性输出 |
| `max_tokens=2000` | 长文档单段可能截断 |
| **索引期就要调 LLM** | 建库慢、费 token，且**模型没配好会直接失败** |

> ⚠️ **"QA 模式不需要模型"是错的**。它是**索引期唯一会调 LLM 的分段方式**。面试讲"我们用 Q&A 分段"时，一定要补一句"它会调默认 LLM 改写"，否则显得没建过库。

### 9.4 Celery + 10 线程池

```python
# indexing_runner.py:545
max_workers = 10
with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
    group_index = int(hash, 16) % max_workers    # ← 按 hash 分组
```

| 参数 | 值 | 说明 |
|---|---|---|
| 外层 | Celery 任务 | 异步，不占请求线程 |
| 内层 | 10 线程 | 按 hash 分 10 组并行 |
| 批量上传上限 | `BATCH_UPLOAD_LIMIT = 20` | 一次最多 20 个文件 |
| 分段 token 上限 | `INDEXING_MAX_SEGMENTATION_TOKENS_LENGTH = 4000` | 超了报错 |

> 💡 **"索引慢"先看两处**：`max_workers=10` 是不是被 embedding 服务的并发上限卡住；`BATCH_UPLOAD_LIMIT=20` 是不是让用户分批传。

### 9.5 文档提取：pypdfium2，10 行

```python
# pdf_extractor.py
pdf_reader = pypdfium2.PdfDocument(file_path, autoclose=True)
for page_number, page in enumerate(pdf_reader):
    text_page = page.get_textpage()
    content = text_page.get_text_range()
    yield Document(page_content=content, metadata={"source": ..., "page": page_number})
```

| 依赖 | 版本 | 能力 |
|---|---|---|
| pypdfium2 | `==4.30.0` | **只抽文本层** |
| unstructured | `~=0.16.1` | docx / epub / ppt |
| pandas / openpyxl | `~=2.2.2` / `~=3.1.5` | Excel |

> 💡 **这就是必须外挂 MinerU 的源码级原因**：没有 OCR、没有版面、没有表格结构。**不是"选了个更好的工具"，是 Dify 的解析器根本没打算做版面理解**（16 篇 §3.5 展开）。

---

## 十、插件体系：1.5.0 最大的架构变化

### 10.1 核心目录只剩 `__base`

```
api/core/model_runtime/model_providers/
├── __base/
├── __init__.py
├── _position.yaml
└── model_provider_factory.py
```

**一个具体供应商都没有。** 对比 1.4 及之前，`openai/`、`azure_openai/`、`anthropic/` 这些目录全在核心代码里。

### 10.2 插件跑在独立进程 + 独立 venv

| 项 | 值 | 配置项 |
|---|---|---|
| 宿主 | `dify-plugin-daemon:0.1.2-local` | — |
| 通信 | HTTP（内部） | `PLUGIN_DAEMON_URL` |
| 鉴权 | 共享密钥 | `PLUGIN_DAEMON_KEY` |
| 远程调试 | 独立 host/port | `PLUGIN_REMOTE_INSTALL_HOST` / `PLUGIN_REMOTE_INSTALL_PORT` |

### 10.3 换模型的代价：从"改代码"变成"装插件"

| 时代 | 接一个新模型 | 代价 |
|---|---|---|
| 1.4 之前 | 写 provider 代码 + 提 PR + 等发版 | 周级 |
| **1.5.0** | 装插件 / 配 OpenAI 兼容端点 | **分钟级** |

> ⚠️ **但代价转移了**：插件崩了核心不知道（只是调用失败）；插件版本和核心版本有兼容矩阵；**GPUStack 插件从 0.0.8 升到 0.0.23 期间，接口就变过**。这是"插件化"的隐性成本。

---

## 十一、总表：七层技术栈一页报完

| 层 | 组件 | 版本 | 模型 | 关键默认值 |
|---|---|---|---|---|
| ① 入口 | nginx / Flask / gunicorn+gevent | latest / 3.1 / 23+24.11 | — | — |
| ② 装配 | PostgreSQL / SQLAlchemy | 15-alpine / 2.0.29 | — | pool 30 / overflow 10 |
| ③ 调度 | 纯 Python 线程池 | — | — | — |
| ④ 检索节点 | PG 子查询 / Redis 滑窗 | — | — | 4 个静默过滤条件 |
| ⑤ RAG | Weaviate / jieba / rerank 插件 | 1.19.0 / 0.42.1 / — | embedding + rerank | `top_k=2` / `topK=10` / `timeout=30` |
| ⑥ 生成 | Jinja2 / tiktoken / vLLM | — / 0.9.0 / 0.9.1 | **Qwen2.5-7B-Instruct AWQ** | memory 2000 |
| ⑦ 输出 | Flask 流式 | — | — | 无 Redis pub/sub |
| 离线 | Celery / pypdfium2 | 5.5.2 / 4.30.0 | QA 模式调默认 LLM | 500/50 / 4000 / 20 / 10 线程 |

---

## 十二、口径纪律：哪些能说、哪些不能说

| 说法 | 判定 | 原因 |
|---|---|---|
| "默认向量库是 Weaviate" | ⚠️ 半对 | 代码默认 `None`，是 docker-compose 给的 weaviate |
| "关键词检索是 BM25" | ❌ 错 | jieba 抽词 + TF-IDF 余弦，依赖里没有 `rank_bm25` |
| "四种分段模式" | ❌ 错 | 1.5.0 只有三种，Economy 已移除 |
| "QA 分段不用模型" | ❌ 错 | 索引期调默认 LLM，`temp=0.01` |
| "图执行跑在 Celery 上" | ❌ 错 | Celery 只做离线索引 |
| "我们 embedding 是 bge-m3" | ❌ 不能说 | 只钉死"1024 维、GPUStack 接入" |
| "默认 top_k 是 4" | ⚠️ 半对 | 代码兜底 2，UI 常配 4 |
| "会话变量轮末统一回写" | ❌ 错 | `VariableAssignerNode` 显式 `flush()` |
| "用了 FastAPI" | ❌ 错 | 主服务是 Flask，`starlette` 只零星用 |
| "1.5.0 有 Knowledge Pipeline" | ❌ 错 | 1.9 才有 |

---

## 十三、追问链：每一问都指向一个文件

| 追问 | 答 | 文件 |
|---|---|---|
| 一次请求经过几个容器？ | nginx → api → (pg/redis/plugin_daemon) → weaviate/推理服务 | `docker/docker-compose.yaml` |
| 为什么用 Flask 不用 FastAPI？ | 同步栈统一（ORM/Celery/蓝图），改造成本大于收益 | `api/pyproject.toml` |
| 图执行是 Celery 跑的吗？ | 不是，纯线程池；Celery 只做离线索引 | `graph_engine/graph_engine.py` / `ext_celery.py` |
| 检索三路怎么并发？ | `ThreadPoolExecutor` + `wait(timeout=30)`，单路异常不阻断 | `retrieval_service.py` |
| 默认 top_k 多少？ | 代码兜底 2，UI 常配 4 | `retrieval_service.py:27` |
| 关键词是 BM25 吗？ | 不是，jieba + TF-IDF 余弦，IDF 候选集内现算 | `jieba.py` / `weight_rerank.py` |
| 分段默认多少？ | 500 token / overlap 50，分隔符 `。` 第二优先 | `models/dataset.py` |
| QA 分段要模型吗？ | 要，调默认 LLM，`temp=0.01, max_tokens=2000` | `llm_generator.py:328` |
| 换 embedding 要重建吗？ | 要，库级绑定，向量空间不可比 | `vector_factory.py` |
| 会话变量谁写？ | `VariableAssignerNode` v2 显式 `flush()` | `variable_assigner/v2/node.py` |
| 多轮为什么忘事？ | memory 默认 2000 token，从最早开始丢 | `token_buffer_memory.py:29` |
| 1.5.0 和 1.4 最大差别？ | 模型供应商全插件化，核心只剩 `__base` | `model_runtime/model_providers/` |

---

## 十四、依据指针（可复核）

| 事实 | 文件（tag `1.5.0`） |
|---|---|
| 容器与镜像版本 | `docker/docker-compose.yaml` |
| Python 依赖与版本 | `api/pyproject.toml` |
| 向量库默认 `None` / 存储默认 opendal | `api/configs/middleware/__init__.py` |
| Weaviate 三个参数 | `api/configs/middleware/vdb/weaviate_config.py` |
| `top_k=2` 与默认检索模型 | `api/core/rag/datasource/retrieval_service.py:22-28` |
| 三路并发与 `timeout=30` | 同上 `retrieve()` |
| `score = 1 - distance` | `api/core/rag/datasource/vdb/weaviate/weaviate_vector.py:216` |
| 26 个向量库实现 | `api/core/rag/datasource/vdb/vector_factory.py` |
| jieba `max_keywords_per_chunk=10` | `api/core/rag/datasource/keyword/jieba/jieba.py:18` |
| 加权公式与阈值顺序 | `api/core/rag/rerank/weight_rerank.py` |
| rerank 按 `doc_id` 去重 | `api/core/rag/rerank/rerank_model.py` |
| 三种索引类型 | `api/core/rag/index_processor/constant/index_type.py` |
| 分段默认 500/50 | `api/models/dataset.py`（`DatasetProcessRule.AUTOMATIC_RULES`） |
| 分隔符优先级 | `api/core/rag/index_processor/index_processor_base.py` |
| QA 调默认 LLM | `api/core/rag/index_processor/processor/qa_index_processor.py:171` + `api/core/llm_generator/llm_generator.py:328` |
| memory 默认 2000 | `api/core/memory/token_buffer_memory.py:29` |
| LLM 节点 `completion_params` 无默认 | `api/core/workflow/nodes/llm/entities.py` |
| Celery `task_ignore_result` | `api/extensions/ext_celery.py` |
| 索引 10 线程 + 上限配置 | `api/core/indexing_runner.py:545` + `api/configs/feature/__init__.py` |
| 插件守护配置 | `api/configs/feature/__init__.py`（`PLUGIN_DAEMON_*`） |
| 核心只剩 `__base` | `api/core/model_runtime/model_providers/` 目录列表 |
| PDF 只抽文本层 | `api/core/rag/extractor/pdf_extractor.py` |

---

*创建：2026-12-06｜版本锚点：Dify 1.5.0（2025-06-25）｜源码实拉自 GitHub tag `1.5.0`，参数默认值与文件行号按源码原样记录｜与 15 篇分工：15 讲执行顺序，本篇讲每层的组件与默认值｜与 16 篇分工：16 横向盘点，本篇纵向挂载*
