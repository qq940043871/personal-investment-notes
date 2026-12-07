# 15 · Dify 1.5.0 源码级 ChatFlow 执行链路与完整 RAG

> **定位**：回答"**一次对话请求进来，Dify 1.5.0 在代码里怎么从 HTTP 走到 SSE 分片，RAG 在中间哪一步被触发、用什么公式排序**"。
> 与 [`02-技术选型与组件/02-2025年06月技术栈版本基线.md`](./02-技术选型与组件/02-2025年06月技术栈版本基线.md) §八 分工：那篇讲**能力边界**（能做什么 / 不能做什么），本篇讲**执行机制**（代码怎么跑）。边界是结论，本篇是证据。
> 与 [`03-完整业务流程/01-政策解读Agent-RAG完整设计.md`](./03-完整业务流程/01-政策解读Agent-RAG完整设计.md) 分工：那篇是我们**要建的系统**（18 步 + 两道闸门），本篇是 **Dify 原生能覆盖哪几步**的源码依据。
>
> **版本锚点**：Dify **1.5.0**（2025-06-25），tag `1.5.0`。本项目生产环境基线。
> **源码来源**：GitHub `langgenius/dify` 该 tag 实拉。函数名 / 文件名 / 事件名 / 字段名均按源码原样记录。
>
> ⚠️ **一个必须提前划清的界**：1.5.0 **没有** Knowledge Pipeline（1.9 才有）、**没有** Trigger 节点（1.10）、**没有** HITL（1.13）、**没有** Agent 沙箱（1.16）。讲"我们当时用 ChatFlow"时，**上面这些一个都不能提**。

---

## 〇、30 秒答辩口径

> "Dify 的 ChatFlow 本质是**一张有向图 + 一个变量池**。一次请求进来，`AdvancedChatAppGenerator` 建会话、建消息、起线程；`AdvancedChatAppRunner` 把会话变量从库里捞出来，和 8 个系统变量一起塞进 `VariablePool`，然后把图交给 `GraphEngine`。
>
> `GraphEngine._run()` 是一个**单线程主循环**：按边推进、遇到条件边就问 `ConditionManager`、遇到多出边就丢线程池并行。每个节点执行完把结果写回变量池，下一个节点从变量池取。
>
> RAG 就是图里的一个节点——`KnowledgeRetrievalNode`。它往下调 `DatasetRetrieval`，再往下 `RetrievalService` 用线程池并发跑关键词 / 向量 / 全文三路，混合检索再交给 `DataPostProcessor` 做加权或 Rerank。**加权公式就一行：`vector_weight * cosine + keyword_weight * tfidf_cosine`，阈值在这之后才截断。**
>
> ChatFlow 和 Workflow 的差别只有一个词：**conversation**。有会话就有 `dialogue_count`、有历史消息注入 memory、有会话变量可跨轮持久化——**这才是多轮能成立的原因**。"

---

## 一、七层时序总览

```
POST /v1/chat-messages  (或 webapp /api/chat-messages)
 │
 ├─① 入口层   AdvancedChatAppGenerator.generate()
 │     校验 query → 取会话 → 解析文件 → 建 trace → _init_generate_records() → 起线程
 │
 ├─② 装配层   AdvancedChatAppRunner.run()
 │     moderation → annotation → 会话变量 → VariablePool → Graph.init → WorkflowEntry
 │
 ├─③ 调度层   GraphEngine.run() → _run()
 │     单节点推进 / 条件边 / 并行分支 / 重试 / 超时 / 步数上限
 │
 ├─④ 节点层   各 Node.run()
 │     Start / LLM / KnowledgeRetrieval / IF-ELSE / Answer / VariableAssigner / ...
 │
 ├─⑤ 检索层   DatasetRetrieval → RetrievalService → Vector / Keyword → DataPostProcessor
 │
 ├─⑥ 生成层   LLMNode._fetch_context → 模板渲染 → memory 注入 → invoke_llm(stream=True)
 │
 └─⑦ 输出层   AdvancedChatAppGenerateTaskPipeline._process_stream_response()
       队列事件 → answer 累加 → message_to_stream_response → SSE
```

**一句话记法**：**Generator 管"这次请求怎么开始"，Runner 管"这一轮上下文怎么备齐"，Engine 管"图怎么走"，Node 管"这一步做什么"，Pipeline 管"怎么吐给前端"。**

---

## 二、第①层：入口（`advanced_chat/app_generator.py`）

`AdvancedChatAppGenerator(MessageBasedAppGenerator)`。三个公开入口，都汇聚到私有 `_generate()`：

| 方法 | 场景 |
|---|---|
| `generate(...)` | 正常对话 |
| `single_iteration_generate(...)` | 调试：单步跑迭代节点 |
| `single_loop_generate(...)` | 调试：单步跑循环节点 |

### 2.1 `generate()` 的十一件事

```python
# 1) 校验
if not args.get("query"): raise ValueError("query is required")
query = query.replace("\x00", "")                      # 去 NUL

# 2) extras
extras = {"auto_generate_conversation_name": args.get("auto_generate_name", False)}

# 3) 取会话（多轮的关键入口）
conversation = ConversationService.get_conversation(app_model=..., conversation_id=..., user=...)

# 4) 文件
file_extra_config = FileUploadConfigManager.convert(workflow.features_dict, is_vision=False)
file_objs = file_factory.build_from_mappings(...) if file_extra_config else []

# 5) 应用配置
app_config = AdvancedChatAppConfigManager.get_app_config(app_model=app_model, workflow=workflow)

# 6) 追踪
trace_manager = TraceQueueManager(app_id=..., user_id=...)

# 7) 调试模式强制显示召回来源
if invoke_from == InvokeFrom.DEBUGGER:
    app_config.additional_features.show_retrieve_source = True
    workflow_run_id = str(uuid.uuid4())

# 8) 构造 AdvancedChatAppGenerateEntity
#    inputs / query / files / user_id / stream / invoke_from / extras / trace_manager / workflow_run_id
#    parent_message_id：非 SERVICE_API 才传，否则 UUID_NIL

# 9) contextvars 初始化
contexts.plugin_tool_providers.set({})
contexts.plugin_tool_providers_lock.set(threading.Lock())

# 10) 仓库
SQLAlchemyWorkflowExecutionRepository(triggered_from=DEBUGGING | APP_RUN)
SQLAlchemyWorkflowNodeExecutionRepository(triggered_from=WORKFLOW_RUN)

# 11) 进 _generate
```

### 2.2 `_generate()`：会话初始化 + 起线程

```python
is_first_conversation = conversation is None
(conversation, message) = self._init_generate_records(application_generate_entity, conversation)

if is_first_conversation:
    conversation.override_model_configs = workflow.features
    db.session.commit(); db.session.refresh(conversation)

self._dialogue_count = get_thread_messages_length(conversation.id)   # ← 多轮的轮数来源

queue_manager = MessageBasedAppQueueManager(task_id=..., conversation_id=..., message_id=...)
context = contextvars.copy_context()
worker_thread = threading.Thread(target=self._generate_worker, kwargs={...})
worker_thread.start()
return self._handle_advanced_chat_response(...)
```

> ⚠️ **`_dialogue_count` 就是 `sys.dialogue_count`**。它是"这个会话线程里已经有多少条消息"，不是"当前是第几轮对话"。变量赋值节点、条件分支用它做轮次判断时，**第一轮的值是 0**——这个 off-by-one 坑过很多人。

### 2.3 `_generate_worker()`：真正执行

```python
with preserve_flask_contexts(flask_app, context_vars=context):
    conversation = self._get_conversation(conversation_id)
    message = self._get_message(message_id)
    if message is None: raise MessageNotExistsError
    runner = AdvancedChatAppRunner(
        application_generate_entity=..., queue_manager=..., conversation=...,
        message=..., dialogue_count=self._dialogue_count, variable_loader=...,
    )
    runner.run()
```

**为什么要单起线程**：因为 `_handle_advanced_chat_response` 要同步返回一个生成器给控制器做 SSE，而图执行是阻塞的。**生产者（线程）写队列，消费者（主线程）读队列**——这是整个流式架构的地基。

---

## 三、第②层：装配（`advanced_chat/app_runner.py`）

`AdvancedChatAppRunner(WorkflowBasedAppRunner)`。`run()` 是整条链路里**信息密度最高的一段**，顺序不能乱：

```python
def run(self) -> None:
    app_config = cast(AdvancedChatAppConfig, self.application_generate_entity.app_config)
    app_record = db.session.query(App).filter(App.id == app_config.app_id).first()
    workflow = self.get_workflow(app_model=app_record, workflow_id=app_config.workflow_id)

    # ① 输入审核（命中即短路，不进图）
    if self.handle_input_moderation(...): return

    # ② 标注回复（命中即短路，0 token）
    if self.handle_annotation_reply(...): return

    # ③ 会话变量：查库，没有就按 workflow.conversation_variables 建
    stmt = select(ConversationVariable).where(
        ConversationVariable.app_id == self.conversation.app_id,
        ConversationVariable.conversation_id == self.conversation.id,
    )
    db_conversation_variables = session.scalars(stmt).all()
    if not db_conversation_variables:
        db_conversation_variables = [
            ConversationVariable.from_variable(app_id=..., conversation_id=..., variable=variable)
            for variable in workflow.conversation_variables
        ]
        session.add_all(db_conversation_variables)
    conversation_variables = [item.to_variable() for item in db_conversation_variables]

    # ④ 八个系统变量
    system_inputs = {
        SystemVariableKey.QUERY: query,
        SystemVariableKey.FILES: files,
        SystemVariableKey.CONVERSATION_ID: self.conversation.id,
        SystemVariableKey.USER_ID: user_id,
        SystemVariableKey.DIALOGUE_COUNT: self._dialogue_count,
        SystemVariableKey.APP_ID: app_config.app_id,
        SystemVariableKey.WORKFLOW_ID: app_config.workflow_id,
        SystemVariableKey.WORKFLOW_EXECUTION_ID: self.application_generate_entity.workflow_run_id,
    }

    # ⑤ 变量池：四类变量合一
    variable_pool = VariablePool(
        system_variables=system_inputs,
        user_inputs=inputs,
        environment_variables=workflow.environment_variables,
        conversation_variables=conversation_variables,
    )

    # ⑥ 建图
    graph = self._init_graph(graph_config=workflow.graph_dict)

    # ⑦ 交给引擎
    workflow_entry = WorkflowEntry(
        tenant_id=..., app_id=..., workflow_id=..., workflow_type=WorkflowType.value_of(workflow.type),
        graph=graph, graph_config=workflow.graph_dict, user_id=..., user_from=..., invoke_from=...,
        call_depth=..., variable_pool=variable_pool,
    )
    for event in workflow_entry.run(callbacks=workflow_callbacks):
        self._handle_event(workflow_entry, event)
```

### 3.1 两个"短路"值得单独记

| 短路 | 触发 | 效果 |
|---|---|---|
| `handle_input_moderation` | 输入命中敏感词 | 直接 `QueueTextChunkEvent` + `QueueStopEvent(stopped_by=INPUT_MODERATION)`，**图根本不执行** |
| `handle_annotation_reply` | 问题命中标注 | 直接吐标注答案 + `QueueStopEvent(stopped_by=ANNOTATION_REPLY)`，**0 token** |

**这就是"高频问题用 Annotation 拦截"的源码依据**——不是省了检索，是**连图都没进**。

### 3.2 `VariablePool` 的四类变量（ChatFlow 的全部上下文）

| 类型 | 来源 | 生命周期 |
|---|---|---|
| `system_variables` | 8 个 `SystemVariableKey` | 单次请求 |
| `user_inputs` | Start 节点定义的输入 | 单次请求 |
| `environment_variables` | 应用级环境变量 | 跨请求，只读 |
| `conversation_variables` | `ConversationVariable` 表 | **跨轮次** |

**ChatFlow 与 Workflow 的分水岭就在第四行**。Workflow 应用没有 `conversation` 对象，`VariablePool` 只有前三类。

---

## 四、第③层：调度（`graph_engine/graph_engine.py`）

`GraphEngine` 是整条链路最"硬"的一段代码。三个类：

| 类 | 作用 |
|---|---|
| `GraphEngineThreadPool` | 带 `submit_count` / `max_submit_count` 上限的线程池 |
| `GraphEngine` | 图执行器 |
| `GraphRunFailedError` | 携带 error 的异常 |

### 4.1 `run()`：事件流的顶层

```python
def run(self) -> Generator[GraphEngineEvent, None, None]:
    yield GraphRunStartedEvent()
    # workflow_type == CHAT → AnswerStreamProcessor；否则 EndStreamProcessor
    stream_processor = AnswerStreamProcessor(...) if workflow_type == WorkflowType.CHAT else EndStreamProcessor(...)
    for event in stream_processor.process(self._run(start_node_id=...)):
        if isinstance(event, NodeRunFailedEvent):
            yield GraphRunFailedEvent(...); return
        elif isinstance(event, NodeRunSucceededEvent):
            if event.node_type == NodeType.END:
                graph_runtime_state.outputs.update(event.node_run_result.outputs)
            elif event.node_type == NodeType.ANSWER:
                graph_runtime_state.outputs["answer"] += event.node_run_result.outputs["answer"]
        yield event
    # 结束：handle_exceptions 非空 → PartialSucceeded，否则 Succeeded
```

> 💡 **`AnswerStreamProcessor` 是 ChatFlow 的专属件**。它的作用是把 `Answer` 节点的 `RunStreamChunkEvent` 立刻透传出去——**这就是"对话回复节点能边生成边吐"的实现**。Workflow 应用没有它，答案要等 END 节点一次性给。

### 4.2 `_run()`：单线程主循环（核心中的核心）

```python
def _run(self, start_node_id, ...):
    while next_node_id:
        # ① 两道硬闸
        if node_run_steps > max_execution_steps: raise GraphRunFailedError("Max steps exceeded")
        if self._is_timed_out(start_at, max_execution_time): raise GraphRunFailedError("Timeout")

        # ② 取节点类：按 NodeType + version 从 NODE_TYPE_CLASSES_MAPPING 拿
        node_instance = node_cls(...)

        # ③ 执行单节点
        for event in self._run_node(node_instance, ...):
            yield event

        # ④ 走边
        if node_type in (NodeType.END,): break
        edges = graph.node_id_config_mapping[next_node_id].edges
        if not edges: break

        if len(edges) == 1:
            edge = edges[0]
            if edge.run_condition:
                handler = ConditionManager.get_condition_handler(edge.run_condition)
                if not handler.check(variable_pool): break      # ← 条件边不通过就断
            next_node_id = edge.target_node_id
        else:
            # 多出边：按 run_condition.hash 分组
            condition_edge_mappings = defaultdict(list)
            for edge in edges: condition_edge_mappings[edge.run_condition.hash].append(edge)
            for condition_hash, edges_in_group in condition_edge_mappings.items():
                handler = ConditionManager.get_condition_handler(edges_in_group[0].run_condition)
                if handler.check(variable_pool):
                    if len(edges_in_group) == 1:
                        final_node_id = edges_in_group[0].target_node_id
                    else:
                        yield from self._run_parallel_branches(...)   # ← 并行
                    break
```

**三个必须记住的数字**：
- `max_execution_steps` ← `dify_config.WORKFLOW_MAX_EXECUTION_STEPS`
- `max_execution_time` ← `dify_config.WORKFLOW_MAX_EXECUTION_TIME`
- 线程池 `max_workers=10`，提交上限 `dify_config.MAX_SUBMIT_COUNT`

**这是"Agent 死循环怎么停"在平台侧的第一道闸**——超步数、超时间直接抛 `GraphRunFailedError`。

### 4.3 `_run_node()`：单节点执行 + 重试

```python
def _run_node(self, node_instance, route_node_state, ...):
    yield NodeRunStartedEvent(...)          # Agent 节点额外带 AgentNodeStrategyInit
    retry_config = node_instance.node_data.retry_config
    retry_times = 0
    while retry_times <= retry_config.max_retries:
        try:
            for event in node_instance.run():
                if isinstance(event, RunCompletedEvent):
                    if event.run_result.status == FAILED:
                        if retry_times < max_retries:
                            yield NodeRunRetryEvent(...)
                            time.sleep(retry_config.retry_interval_seconds)
                            retry_times += 1; continue
                        else:
                            # continue_on_error 策略：DEFAULT_VALUE / FAIL_BRANCH
                            ...
                            yield NodeRunFailedEvent(...); return
                    elif SUCCEEDED:
                        # 写变量池 + 累加 token
                        self._append_variables_recursively(...)
                        graph_runtime_state.llm_usage += event.run_result.llm_usage
                        yield NodeRunSucceededEvent(...); return
                elif isinstance(event, RunStreamChunkEvent):
                    yield NodeRunStreamChunkEvent(...)     # ← 流式透传
                elif isinstance(event, RunRetrieverResourceEvent):
                    yield NodeRunRetrieverResourceEvent(...)  # ← 召回来源透传
        except GenerateTaskStoppedError:
            yield NodeRunFailedEvent(error="Workflow stopped."); return
```

**`RunRetrieverResourceEvent` 是"召回来源"的唯一通道**——知识检索节点产生它，引擎转成 `NodeRunRetrieverResourceEvent`，Runner 转成 `QueueRetrieverResourcesEvent`，Pipeline 写进 `message.message_metadata`。**这就是前端能显示"引用了哪几段"的完整链路**。

### 4.4 并行分支：线程池 + 队列

```python
def _run_parallel_branches(self, edge_mappings, ...):
    q = queue.Queue()
    futures = []
    for edge in edge_mappings:
        future = self.thread_pool.submit(self._run_parallel_node, **{
            "flask_app": current_app._get_current_object(),
            "context": contextvars.copy_context(),      # ← 上下文必须显式拷
            "q": q, "parallel_id": parallel_id, ...
        })
        futures.append(future)
    while True:
        try:
            event = q.get(timeout=1)
        except queue.Empty:
            continue
        if event is None: break
        elif isinstance(event, ParallelBranchRunSucceededEvent):
            succeeded_count += 1
            if succeeded_count == len(futures): q.put(None)
        elif isinstance(event, ParallelBranchRunFailedEvent):
            raise GraphRunFailedError(...)
        yield event
    wait(futures)
    yield parallel.end_to_node_id
```

**两个坑**：
1. `contextvars.copy_context()` 必须显式拷，否则 Flask 的 `current_app` 在子线程里是空的。
2. 并行分支**共享同一个 `variable_pool`**——所以并行写同一个变量会互相覆盖。这是"并行任务状态隔离"在 Dify 里做不到的根因。

---

## 五、第④层：知识检索节点（`nodes/knowledge_retrieval/knowledge_retrieval_node.py`）

### 5.1 为什么它继承 `LLMNode`

```python
class KnowledgeRetrievalNode(LLMNode):
    _node_data_cls = KnowledgeRetrievalNodeData
    _node_type = NodeType.KNOWLEDGE_RETRIEVAL
```

**不是为了复用执行逻辑，是为了复用 LLM 调用能力**——因为元数据过滤的 `automatic` 模式要用 LLM 从问题里抽过滤条件（`_automatic_metadata_filter_func`）。这个设计选择很能说明问题：**Dify 把"用 LLM 做结构化抽取"当成基础设施，嵌进了检索节点。**

### 5.2 `_run()` 四步

```python
def _run(self):
    node_data = cast(KnowledgeRetrievalNodeData, self.node_data)

    # ① 取 query，类型必须 StringSegment
    variable = self.graph_runtime_state.variable_pool.get(node_data.query_variable_selector)
    if not isinstance(variable, StringSegment):
        return FAILED("Query variable is not string type.")
    query = variable.value
    if not query: return FAILED("Query is required.")

    # ② 限流：redis zset 60 秒滑窗
    knowledge_rate_limit = FeatureService.get_knowledge_rate_limit(self.tenant_id)
    if knowledge_rate_limit.enabled:
        redis_client.zadd(f"rate_limit_{self.tenant_id}", {str(uuid4()): current_time})
        redis_client.zremrangebyscore(f"rate_limit_{self.tenant_id}", 0, current_time - 60000)
        if redis_client.zcard(...) > knowledge_rate_limit.limit:
            RateLimitLog(...); return FAILED(error_type="RateLimitExceeded")

    # ③ 检索
    results = self._fetch_dataset_retriever(node_data=node_data, query=query)

    # ④ 输出
    return SUCCEEDED(outputs={"result": ArrayObjectSegment(value=results)}, inputs={"query": query})
```

> ⚠️ **输出变量叫 `result`，类型是 `ArrayObjectSegment`**。这就是 UI 上"知识检索 → result"那个变量。LLM 节点的"上下文"变量选它，才能拿到召回内容。

### 5.3 `_fetch_dataset_retriever()`：可用库筛选是 SQL 子查询

```python
subquery = (
    db.session.query(Document.dataset_id, func.count(Document.id).label("available_document_count"))
    .filter(
        Document.indexing_status == "completed",
        Document.enabled == True,
        Document.archived == False,
        Document.dataset_id.in_(dataset_ids),
    )
    .group_by(Document.dataset_id)
    .having(func.count(Document.id) > 0)
    .subquery()
)
available_datasets = (
    db.session.query(Dataset)
    .outerjoin(subquery, Dataset.id == subquery.c.dataset_id)
    .filter(Dataset.tenant_id == self.tenant_id, Dataset.id.in_(dataset_ids))
    .filter((subquery.c.available_document_count > 0) | (Dataset.provider == "external"))
    .all()
)
```

**三个条件缺一不可**：`indexing_status == "completed"`、`enabled == True`、`archived == False`。

> 💡 **"为什么我的文档在库里但检索不到"的第一排查点就在这**：文档 `indexing_status` 不是 `completed`（索引失败/中断），或者被 `archived` 了，**节点直接跳过这个库，不报错**。静默跳过，是这类问题最难查的原因。

### 5.4 元数据过滤：三档，`disabled` 直接返回空

```python
def _get_metadata_filter_condition(self, dataset_ids, query, node_data):
    mode = node_data.metadata_filtering_mode
    if mode == "disabled":  return None, None          # ← 完全跳过
    elif mode == "automatic": ...                       # LLM 抽条件
    elif mode == "manual": ...                          # 遍历 conditions
    else: raise ValueError("Invalid metadata filtering mode")
```

`manual` 模式支持的运算符（`_process_metadata_filter_func`）：`contains` / `not contains` / `start with` / `end with` / `=` `is` / `is not` `≠` / `empty` / `not empty` / `before` `<` / `after` `>` / `≤` `<=` / `≥` `>=`，最后按 `logical_operator == "and"` 用 `and_(*filters)` 否则 `or_(*filters)`。

> ⚠️ **"一个节点挂多个库时元数据过滤失效"的源码级解释**：过滤结果按 `dataset_id` 聚合成 `defaultdict(list)`，但下游 `single_retrieve` / `multiple_retrieve` 的 `metadata_filter_document_ids` 只按**单库**维度消费。多库场景下过滤条件无法同时约束多个库的文档集合，于是**要么被忽略、要么只对第一个库生效**。这不是配置问题，是数据结构决定的。

### 5.5 单路 vs 多路

```python
if node_data.retrieval_mode == DatasetRetrieveConfigEntity.RetrieveStrategy.SINGLE:
    model_instance, model_config = self.get_model_config(node_data.single_retrieval_config.model)
    planning_strategy = PlanningStrategy.ROUTER if TOOL_CALL in model_schema.features else PlanningStrategy.REACT_ROUTER
    dataset_retrieval.single_retrieve(available_datasets, tenant_id, user_id, app_id, user_from,
                                      query, model_config, model_instance, planning_strategy,
                                      metadata_filter_document_ids, metadata_condition)
else:
    dataset_retrieval.multiple_retrieve(app_id, tenant_id, user_id, user_from, available_datasets,
                                        query, top_k, score_threshold, reranking_mode,
                                        reranking_model, weights, reranking_enable,
                                        metadata_filter_document_ids, metadata_condition)
```

**注意 `single_retrieve` 要传 `model_instance`**——因为它内部可能走 `PlanningStrategy`（让 LLM 决定查哪个库 / 改写 query）。`multiple_retrieve` 不用，因为它就是并行查 + 融合。

---

## 六、第⑤层：RAG 检索内核

这一层是三个文件的接力：`DatasetRetrieval` → `RetrievalService` → `DataPostProcessor`。

### 6.1 `DatasetRetrieval.retrieve()` 主流程

```python
def retrieve(self, app_id, user_id, tenant_id, model_config, config, query,
             invoke_from, show_retrieve_source, hit_callback, message_id, memory=None, inputs=None):
    dataset_ids = config.dataset_ids
    # ① 过滤不可用库
    available_datasets = [d for d in datasets if d.available_document_count > 0 or d.provider == "external"]
    # ② 元数据过滤
    metadata_filter_document_ids, metadata_condition = self.get_metadata_filter_condition(...)
    # ③ 分派
    if strategy == RetrieveStrategy.SINGLE:  documents = self.single_retrieve(...)
    else:                                    documents = self.multiple_retrieve(...)
    # ④ 拆分内部/外部
    dify_documents     = [d for d in documents if d.provider == "dify"]
    external_documents = [d for d in documents if d.provider != "dify"]
    # ⑤ 构建上下文
    context = "\n\n".join([d.page_content for d in documents])
    # ⑥ 回调 + trace
    hit_callback.return_retriever_resource_info(...)
    self._on_retrieval_end(documents, message_id, timer)   # hit_count + DATASET_RETRIEVAL_TRACE
    return context
```

**多库并行**（`multiple_retrieve`）用的是**原生 `threading.Thread`**，不是线程池：

```python
threads = []
for dataset in available_datasets:
    t = threading.Thread(target=self._retriever, args=(flask_app, dataset, query, ..., all_documents, exceptions))
    t.start(); threads.append(t)
for t in threads: t.join()
```

并且**校验一致性**：各库的 `indexing_technique`、`embedding_model`、`embedding_model_provider` 必须一致，否则要求必须配 rerank。**为什么**：不同 embedding 模型的向量空间不同，分数不可比，只能靠 rerank 统一到"相关性"这一个尺度。

### 6.2 `RetrievalService.retrieve()`：三路并发

```python
with ThreadPoolExecutor(max_workers=dify_config.RETRIEVAL_SERVICE_EXECUTORS) as executor:
    futures = []
    if retrieval_method == "keyword_search":
        futures.append(executor.submit(cls.keyword_search, ...))
    if RetrievalMethod.is_support_semantic_search(retrieval_method):
        futures.append(executor.submit(cls.embedding_search, ...))
    if RetrievalMethod.is_support_fulltext_search(retrieval_method):
        futures.append(executor.submit(cls.full_text_index_search, ...))
    concurrent.futures.wait(futures, timeout=30, return_when=concurrent.futures.ALL_COMPLETED)

if retrieval_method == RetrievalMethod.HYBRID_SEARCH.value:
    data_post_processor = DataPostProcessor(str(dataset.tenant_id), reranking_mode, reranking_model, weights, False)
    all_documents = data_post_processor.invoke(query=query, documents=all_documents,
                                               score_threshold=score_threshold, top_n=top_k)
```

**三路各自怎么查**：

```python
# 关键词：走 Keyword 抽象（jieba 倒排）
keyword = Keyword(dataset=dataset)
documents = keyword.search(cls.escape_query_for_search(query), top_k=top_k, document_ids_filter=...)

# 向量：走 Vector 抽象
vector = Vector(dataset=dataset)
documents = vector.search_by_vector(
    query, search_type="similarity_score_threshold", top_k=top_k,
    score_threshold=score_threshold, filter={"group_id": [dataset.id]},
    document_ids_filter=document_ids_filter,
)

# 全文：走 Vector 抽象的另一方法
documents = vector_processor.search_by_full_text(cls.escape_query_for_search(query),
                                                 top_k=top_k, document_ids_filter=...)
```

> ⚠️ **`timeout=30` 是硬编码的**。`wait(..., timeout=30)` 超时后**不会取消已在跑的任务**，只是不再等——所以慢查询的线程还在跑，可能拖住连接池。这是"检索偶发超时但日志里没报错"的一个来源。

**单路检索时也会 rerank**：

```python
if (reranking_model and reranking_model.get("reranking_model_name")
        and reranking_model.get("reranking_provider_name")
        and retrieval_method == RetrievalMethod.SEMANTIC_SEARCH.value):
    data_post_processor = DataPostProcessor(str(dataset.tenant_id), str(RerankMode.RERANKING_MODEL.value),
                                            reranking_model, None, False)
    all_documents.extend(data_post_processor.invoke(query=query, documents=documents,
                                                    score_threshold=score_threshold, top_n=len(documents)))
```

**注意 `top_n=len(documents)`**——单路 rerank 只重排不截断，截断交给上层。这跟"阈值只在 rerank 后生效"是配套的。

### 6.3 `DataPostProcessor`：三种模式的工厂

```python
def _get_rerank_runner(self, reranking_mode, tenant_id, reranking_model=None, weights=None):
    if reranking_mode == RerankMode.WEIGHTED_SCORE.value and weights:
        runner = RerankRunnerFactory.create_rerank_runner(
            runner_type=reranking_mode, tenant_id=tenant_id,
            weights=Weights(
                vector_setting=VectorSetting(
                    vector_weight=weights["vector_setting"]["vector_weight"],
                    embedding_provider_name=...,
                    embedding_model_name=...,
                ),
                keyword_setting=KeywordSetting(keyword_weight=weights["keyword_setting"]["keyword_weight"]),
            ),
        )
        return runner
    elif reranking_mode == RerankMode.RERANKING_MODEL.value:
        rerank_model_instance = self._get_rerank_model_instance(tenant_id, reranking_model)
        if rerank_model_instance is None: return None
        return RerankRunnerFactory.create_rerank_runner(runner_type=reranking_mode,
                                                        rerank_model_instance=rerank_model_instance)
    return None
```

| 模式 | Runner | 是否需要外部模型 |
|---|---|---|
| `weighted_score` | `WeightRerankRunner` | ❌ 纯本地计算 |
| `reranking_model` | `RerankModelRunner` | ✅ 要 Cross-Encoder |
| 都不给 | `None`（不重排） | ❌ |

**还有一个 `reorder_enabled`**：`ReorderRunner` 会在重排后做位置调整。默认 `False`（`DataPostProcessor(..., False)`）。

### 6.4 加权融合的精确公式（`weight_rerank.py`）

这是全文最值得背的一段源码：

```python
def run(self, query, documents, score_threshold=None, top_n=None, user=None):
    # ① 按 doc_id 去重（同一段被两路召回只留一条）
    unique_documents, doc_ids = [], set()
    for document in documents:
        if document.metadata is not None and document.metadata["doc_id"] not in doc_ids:
            doc_ids.add(document.metadata["doc_id"])
            unique_documents.append(document)
    documents = unique_documents

    # ② 两路分数
    query_scores        = self._calculate_keyword_score(query, documents)          # TF-IDF 余弦
    query_vector_scores = self._calculate_cosine(self.tenant_id, query, documents, self.weights.vector_setting)

    # ③ 加权求和 + 阈值截断
    for document, query_score, query_vector_score in zip(documents, query_scores, query_vector_scores):
        score = (self.weights.vector_setting.vector_weight  * query_vector_score
               + self.weights.keyword_setting.keyword_weight * query_score)
        if score_threshold and score < score_threshold:
            continue                                  # ← 阈值在这里，加权之后
        document.metadata["score"] = score
        rerank_documents.append(document)

    # ④ 排序 + top_n
    rerank_documents.sort(key=lambda x: x.metadata["score"] if x.metadata else 0, reverse=True)
    return rerank_documents[:top_n] if top_n else rerank_documents
```

**关键词分的算法（`_calculate_keyword_score`）**：

```python
# jieba 分词 → TF-IDF → 余弦
keyword_idf[k] = math.log((1 + total_documents) / (1 + doc_count_containing_keyword)) + 1
query_tfidf[k] = tf * idf
# 余弦
numerator   = sum(vec1[x] * vec2[x] for x in intersection)
denominator = sqrt(sum(vec1[x]**2 for x in vec1)) * sqrt(sum(vec2[x]**2 for x in vec2))
```

> ⚠️ **注意 IDF 里 `+1` 平滑**：`log((1+N)/(1+df)) + 1`。加 1 是为了避免"某词在所有文档都出现"时 IDF 变成 0 或负数。**这是标准的 BM25 家族做法，但这里用的是 TF-IDF 余弦，不是 BM25**——注释写 `Calculate BM25 scores` 是历史遗留，别被注释骗了。

**向量分的算法（`_calculate_cosine`）**：

```python
if document.metadata and "score" in document.metadata:
    query_vector_scores.append(document.metadata["score"])   # ← 已有分数直接用
else:
    cosine_sim = np.dot(vec1, vec2) / (np.linalg.norm(vec1) * np.linalg.norm(vec2))
```

**这里有个隐蔽行为**：如果文档 `metadata` 里已经有 `score`（比如向量库返回的相似度），就**不重算**，直接用。所以混合检索时，向量分可能来自向量库、也可能来自本地重算——**两个来源的分数尺度不一定一致**。

### 6.5 父子分段怎么回填父块（`format_retrieval_documents`）

```python
if dataset_document.doc_form == IndexType.PARENT_CHILD_INDEX:
    child_chunk = db.session.query(ChildChunk).filter(
        ChildChunk.index_node_id == document.metadata.get("doc_id")).first()
    segment = db.session.query(DocumentSegment).filter(
        DocumentSegment.dataset_id == dataset_document.dataset_id,
        DocumentSegment.enabled == True,
        DocumentSegment.status == "completed",
        DocumentSegment.id == child_chunk.segment_id,
    ).first()
    # 记 child_chunks + max_score
    segment_child_map[segment.id] = {"max_score": ..., "child_chunks": [child_chunk_detail]}
else:
    segment = db.session.query(DocumentSegment).filter(
        DocumentSegment.index_node_id == index_node_id, ...).first()
```

**这就是 Small-to-Big 的实现**：索引和检索都命中 child chunk，返回时把父 segment 一起带出来。

> ⚠️ **注意 `DocumentSegment.status == "completed"` 这个条件**。索引中断时 segment 状态是 `indexing`，即使向量库里有这条记录，**这里也会查不到，然后被静默丢弃**。这是"向量库有数据但检索结果为空"的经典原因。

---

## 七、第⑥层：LLM 节点怎么把召回内容喂进去（`nodes/llm/node.py`）

### 7.1 `_run()` 的十一行主干

```python
def _run(self):
    variable_pool = self.graph_runtime_state.variable_pool
    inputs = self._fetch_inputs(node_data=self.node_data)              # ① 模板变量
    jinja_inputs = self._fetch_jinja_inputs(node_data=self.node_data)   # ② jinja 变量
    inputs.update(jinja_inputs)
    context = yield from self._fetch_context(...)                      # ③ 上下文
    model_instance, model_config = self._fetch_model_config(self.node_data.model)  # ④ 模型
    memory = llm_utils.fetch_memory(variable_pool, app_id, ...)         # ⑤ 记忆
    prompt_messages, stop = self._fetch_prompt_messages(                # ⑥ 组装 prompt
        sys_query=..., sys_files=..., context=context, memory=memory,
        model_config=model_config, prompt_template=..., memory_config=...,
        vision_enabled=..., vision_detail=..., variable_pool=..., jinja2_variables=...,
    )
    for event in self._invoke_llm(...): ...                            # ⑦ 调用
    yield RunCompletedEvent(run_result=NodeRunResult(status=SUCCEEDED, outputs=outputs, ...))
```

### 7.2 `_fetch_context()`：数组怎么变成字符串

```python
def _fetch_context(self, node_data):
    if not node_data.context.enabled or not node_data.context.variable_selector: return
    context_value_variable = self.graph_runtime_state.variable_pool.get(node_data.context.variable_selector)

    if isinstance(context_value_variable, StringSegment):
        yield RunRetrieverResourceEvent(retriever_resources=[], context=context_value_variable.value)
    elif isinstance(context_value_variable, ArraySegment):
        context_str = ""
        original_retriever_resource = []
        for item in context_value_variable.value:
            if isinstance(item, str):
                context_str += item + "\n"
            else:
                if "content" not in item:
                    raise InvalidContextStructureError(f"Invalid context structure: {item}")
                context_str += item["content"] + "\n"
                original_retriever_resource.append(self._convert_to_original_retriever_resource(item))
        yield RunRetrieverResourceEvent(retriever_resources=original_retriever_resource,
                                        context=context_str.strip())
```

**三个关键点**：
1. 只认 `content` 字段，**缺了直接抛 `InvalidContextStructureError`**——所以你把一个普通数组接到"上下文"上会炸。
2. 拼接符是 `"\n"`，**不是 `"\n\n"`**。段落之间没有空行，模型容易把两段当一段。这是"上下文串味"的一个来源。
3. 只有 `metadata["_source"] == "knowledge"` 的项才生成 `RetrievalSourceMetadata`——所以**外部知识库的召回也能显示来源，但字段结构不同**。

### 7.3 `{#context#}` 替换

```python
# _handle_list_messages
template = message.text.replace("{#context#}", context) if context else message.text
segment_group = variable_pool.convert_template(template)
```

**`{#context#}` 是 Dify 的硬编码占位符**，不是 jinja 变量。所以你看到的 prompt 里那个"上下文"位置，替换的就是这串字符。

### 7.4 memory 注入与 token 预算

```python
def _handle_memory_chat_mode(*, memory, memory_config, model_config):
    rest_tokens = _calculate_rest_token(prompt_messages=[], model_config=model_config)
    memory_messages = memory.get_history_prompt_messages(
        max_token_limit=rest_tokens,
        message_limit=memory_config.window.size if memory_config.window.enabled else None,
    )
    return memory_messages

def _calculate_rest_token(*, prompt_messages, model_config):
    rest_tokens = 2000                                                    # 默认兜底
    model_context_tokens = model_config.model_schema.model_properties.get(ModelPropertyKey.CONTEXT_SIZE)
    if model_context_tokens:
        curr_message_tokens = model_instance.get_llm_num_tokens(prompt_messages)
        max_tokens = ...  # 从 parameter_rules 取 name == "max_tokens"
        rest_tokens = max(model_context_tokens - max_tokens - curr_message_tokens, 0)
    return rest_tokens
```

**公式**：`历史可用 token = 模型上下文窗口 - max_tokens（输出预留） - 当前 prompt 已用 token`。

> ⚠️ **这就是"超长会话要自己在工作流层面处理"的源码依据**。`rest_tokens` 算出来是给**历史消息**的预算，一旦历史挤爆，`get_history_prompt_messages` 会按 token 上限**从最早的消息开始丢**——丢得悄无声息，用户只会觉得"它忘了前面说的"。

### 7.5 调用与输出

```python
model_instance.invoke_llm(
    prompt_messages=list(prompt_messages),
    model_parameters=node_data_model.completion_params,
    stop=list(stop or []),
    stream=True,
    user=self.user_id,
)
```

输出变量（`_run` 组装）：

| 键 | 内容 |
|---|---|
| `text` | 完整回答文本 |
| `usage` | `LLMUsage`（prompt/completion/total tokens + 价格） |
| `finish_reason` | 结束原因 |
| `structured_output` | 仅开启结构化输出且解析成功 |
| `files` | 仅有多模态输出 |

流式分片的选择器是 `from_variable_selector=[self.node_id, "text"]`。

---

## 八、第⑦层：从队列到 SSE（`advanced_chat/generate_task_pipeline.py`）

### 8.1 `_process_stream_response()` 的事件分派表

```python
for queue_message in self._base_task_pipeline._queue_manager.listen():
    event = queue_message.event
    if isinstance(event, QueuePingEvent):                 yield self._ping_stream_response()
    elif isinstance(event, QueueErrorEvent):              yield self._error_to_stream_response(event.error); break
    elif isinstance(event, QueueWorkflowStartedEvent):
        graph_runtime_state = event.graph_runtime_state   # ← 关键：运行态从这里拿到
        workflow_execution = self._workflow_cycle_manager.handle_workflow_run_start()
    elif isinstance(event, QueueNodeStartedEvent):        handle_node_execution_start(...)
    elif isinstance(event, QueueNodeSucceededEvent):      handle_workflow_node_execution_success(...)
    elif isinstance(event, QueueNodeFailedEvent):         handle_workflow_node_execution_failed(...)
    elif isinstance(event, QueueRetrieverResourcesEvent): handle_retriever_resources(event)   # 写 metadata
    elif isinstance(event, QueueTextChunkEvent):
        delta_text = event.text
        if self._handle_output_moderation_chunk(delta_text): continue
        if tts_publisher: tts_publisher.publish(queue_message)
        self._task_state.answer += delta_text
        yield self._message_cycle_manager.message_to_stream_response(
            answer=delta_text, message_id=self._message_id,
            from_variable_selector=event.from_variable_selector)
    elif isinstance(event, QueueWorkflowSucceededEvent):
        self._workflow_cycle_manager.handle_workflow_run_success(...)
        yield self.workflow_finish_to_stream_response(...)
        self._base_task_pipeline._queue_manager.publish(QueueAdvancedChatMessageEndEvent())
    elif isinstance(event, QueueAdvancedChatMessageEndEvent):
        output_moderation_answer = self._handle_output_moderation_chunk(TASK_END_MARK)
        self._save_message(session=session, graph_runtime_state=graph_runtime_state)
        yield self._message_end_to_stream_response()
```

**`QueueTextChunkEvent` 那五行就是"打字机效果"的全部实现**：分片 → 审核 → 累加 → 立即 yield。

### 8.2 `_save_message()`：token 一次性回填

```python
if graph_runtime_state and graph_runtime_state.llm_usage:
    usage = graph_runtime_state.llm_usage
    message.message_tokens     = usage.prompt_tokens
    message.answer_tokens      = usage.completion_tokens
    message.total_price        = usage.total_price
    message.currency           = usage.currency
    self._task_state.metadata.usage = usage
else:
    self._task_state.metadata.usage = LLMUsage.empty_usage()
```

**不是逐片累加，是图运行态聚合后一次性回填**。因为 `_run_node` 里每个节点成功时都会 `graph_runtime_state.llm_usage += run_result.llm_usage`——**聚合发生在引擎层，不在 pipeline 层**。

> 💡 **这解释了"为什么多节点工作流的 token 统计是准的"**：每个 LLM 节点的 usage 都被引擎累加进 `graph_runtime_state`，最后统一落库。**也解释了"为什么自定义模型价格对不上"**——价格来自 `usage.total_price`，模型 provider 没配价格就是 0。

---

## 九、会话变量到底怎么改（`variable_assigner/v2/node.py`）

这是 ChatFlow 最容易被问倒的地方：**会话变量是"每轮结束统一回写"还是"节点执行时直接写"？**

答案是后者，而且是**显式写库**：

```python
def _run(self) -> NodeRunResult:
    for item in self.node_data.items:
        variable = self.graph_runtime_state.variable_pool.get(item.variable_selector)
        # ... 校验类型 / 运算符 / 输入值 ...
        updated_value = self._handle_item(variable=variable, operation=item.operation, value=item.value)
        variable = variable.model_copy(update={"value": updated_value})
        self.graph_runtime_state.variable_pool.add(variable.selector, variable)   # ① 先改变量池
        updated_variable_selectors.append(variable.selector)

    conv_var_updater = self._conv_var_updater_factory()
    for selector in updated_variable_selectors:
        variable = self.graph_runtime_state.variable_pool.get(selector)
        process_data[variable.name] = variable.value
        if variable.selector[0] == CONVERSATION_VARIABLE_NODE_ID:                # ② 会话变量才写库
            conversation_id = self.graph_runtime_state.variable_pool.get(["sys", "conversation_id"])
            if not conversation_id:
                if self.invoke_from != InvokeFrom.DEBUGGER:
                    raise ConversationIDNotFoundError
            else:
                conversation_id = conversation_id.value
            conv_var_updater.update(conversation_id=cast(str, conversation_id), variable=variable)
    conv_var_updater.flush()                                                      # ③ 统一 flush
```

`ConversationVariableUpdater` 由 `conversation_variable_updater_factory()` 产出，`update(...)` 逐条改、`flush()` 统一提交。

支持的运算（`_handle_item`）：

| 运算 | 语义 |
|---|---|
| `OVER_WRITE` | 覆盖 |
| `CLEAR` | 清空（按类型给空值） |
| `SET` | 设值 |
| `APPEND` | 数组追加**单个**元素 |
| `EXTEND` | 数组追加**整个**数组 |
| `ADD` / `SUBTRACT` / `MULTIPLY` / `DIVIDE` | 数值运算 |
| `REMOVE_FIRST` / `REMOVE_LAST` | 数组头尾删除 |

**结论**：会话变量**只有变量赋值节点能改**。LLM 节点输出、知识检索结果都不会自动落进会话变量——**想持久化必须显式接一个赋值节点**。这是 ChatFlow 状态管理最重要的一条纪律。

---

## 十、离线侧：文档怎么进库（`indexing_runner.py`）

在线链路讲完，必须补离线，否则"RAG 为什么答错"永远查不到根。

### 10.1 `IndexingRunner.run()` 四步

```python
def run(self, dataset_documents):
    for dataset_document in dataset_documents:
        # ① 抽取
        index_processor.extract(extract_setting, process_rule_mode=process_rule["mode"])
        # 状态 → splitting，写 word_count / parsing_completed_at

        # ② 清洗 + 分段
        embedding_model_instance = ... if dataset.indexing_technique == "high_quality" else None
        documents = index_processor.transform(text_docs,
                                              embedding_model_instance=embedding_model_instance,
                                              process_rule=process_rule, tenant_id=..., doc_language=...)
        # 状态 → indexing，写 cleaning_completed_at / splitting_completed_at

        # ③ 落库为 Segment
        doc_store = DatasetDocumentStore(dataset, user_id, document_id)
        doc_store.add_documents(docs=documents, save_child=(doc_form == PARENT_CHILD_INDEX))

        # ④ 建索引
        self._load(dataset, dataset_document, embedding_model_instance)
```

### 10.2 `_load()`：两条索引线程

```python
def _load(self, dataset, dataset_document, embedding_model_instance):
    if dataset_document.doc_form != IndexType.PARENT_CHILD_INDEX:
        # 关键词索引：单独线程
        keyword_thread = threading.Thread(target=self._process_keyword_index, args=(...))
        keyword_thread.start()

    if dataset.indexing_technique == "high_quality":
        with ThreadPoolExecutor(max_workers=10) as executor:
            # 按 page_content 哈希分组，避免同文档并发冲突
            for chunk_documents in chunk_document_list:
                hash_val = int(hashlib.md5(chunk_documents[0].page_content.encode()).hexdigest(), 16)
                executor.submit(self._process_chunk, chunk_documents, ...)

    keyword_thread.join()
    # 文档状态 → completed，写 tokens / completed_at / indexing_latency
```

**三个设计点值得记**：

1. **父子模式不走关键词索引**（`if doc_form != PARENT_CHILD_INDEX`）——因为 child chunk 本身已经很小，关键词倒排意义不大。**这也是"父子模式只能高质量"的原因**：没有关键词通道，经济型索引就完全没得查。
2. **按 `md5(page_content) % 10` 分组**，同文档的块落同一线程——避免两个线程同时改同一个 document 的 `tokens` 字段。
3. **`_process_chunk` 里会检查暂停状态**（`_check_document_paused_status`）——这是"索引跑到一半点暂停能停住"的实现。

### 10.3 三种分段的分派

| `doc_form` | 预览结构 | 关键词索引 | 特殊处理 |
|---|---|---|---|
| `text_model`（通用） | `PreviewDetail(content=...)` | ✅ | — |
| `hierarchical_model`（父子） | 带 `child_chunks` | ❌ | `save_child=True`，落 `ChildChunk` |
| `qa_model`（Q&A） | `QAPreviewDetail(question, answer)` | ✅ | 估算段数 ×20 |

---

## 十一、ChatFlow 做完整 RAG：源码层面的边界

把 [`02-技术选型与组件/02-2025年06月技术栈版本基线.md`](./02-技术选型与组件/02-2025年06月技术栈版本基线.md) §8.4 的 18 步和本篇的源码对上：

| 步骤 | 由谁实现 | 源码位置 |
|---|---|---|
| 01 请求接入 | `AdvancedChatAppGenerator.generate` | `app_generator.py` |
| 02 身份鉴权 | **HTTP 节点调中台**（社区版无 RBAC） | — |
| 03 输入规范化 | Code 节点 | `nodes/code/` |
| 04 意图识别 | LLM 节点 / Question Classifier | `nodes/llm/`、`nodes/question_classifier/` |
| 05 槽位抽取 | LLM + Parameter Extractor | `nodes/parameter_extractor/` |
| 06 越权拦截 | IF/ELSE | `nodes/if_else/` |
| **07 闸门 A** | **中台规则服务**（元数据过滤不够细） | `knowledge_retrieval_node._get_metadata_filter_condition` |
| 08 混合检索 | `RetrievalService.retrieve` | `retrieval_service.py` |
| 09 Rerank | `DataPostProcessor` | `data_post_processor.py` |
| **10 规则校验** | **中台规则服务**（Code 节点不该塞） | — |
| 11 上下文组装 | `LLMNode._fetch_context` | `llm/node.py` |
| 12 LLM 生成 | `LLMNode._invoke_llm` | `llm/node.py` |
| **13 引用核验** | **中台规则服务** | — |
| **14 越权复核** | **中台规则服务** | — |
| 15 门控降级 | IF/ELSE | `nodes/if_else/` |
| 16 输出组装 | Answer / Template 节点 | `nodes/answer/`、`nodes/template_transform/` |
| **17 审计回流** | **中台审计**（Dify trace 不联通业务） | — |
| 18 会话关联 | 中台 `session_id ↔ 业务对象` | — |

**结论**：Dify 原生覆盖 **10 步**（01、03–06、08–09、11–12、15–16），**4 步必须外置**（02、07、10、13-14、17）。这不是"能力不足"，是**架构定位**——确定性规则放 Code 节点不可单测、不可复用、升级最先崩。

---

## 十二、七个必须知道的坑（都有源码依据）

| # | 坑 | 源码依据 | 后果 |
|---|---|---|---|
| 1 | `_dialogue_count` 第一轮是 0 | `get_thread_messages_length(conversation.id)` | 用 `sys.dialogue_count == 1` 判首轮永远不成立 |
| 2 | 元数据过滤多库失效 | `metadata_filter_document_ids` 按单库维度消费 | 越权文件静默漏进上下文 |
| 3 | 文档 `indexing_status != completed` 静默跳过 | 可用库子查询 + `DocumentSegment.status == "completed"` | "库里有文档但检索为空"，无报错 |
| 4 | `context` 拼接用 `"\n"` 不是 `"\n\n"` | `context_str += item["content"] + "\n"` | 两段证据粘连，模型当一段读 |
| 5 | 加权模式里向量分可能是"向量库给的" | `if "score" in document.metadata: 直接用` | 分数尺度不一致，权重调不准 |
| 6 | `wait(futures, timeout=30)` 不取消任务 | `concurrent.futures.wait` | 慢检索线程继续跑，拖连接池 |
| 7 | 并行分支共享同一 `variable_pool` | `_run_parallel_branches` 传同一个 pool | 并行写同一变量互相覆盖 |

---

## 十三、面试追问接力

**Q1：ChatFlow 和 Workflow 的本质差别？**
A：一个词，conversation。ChatFlow 有 `ConversationVariable` 表、有 `sys.dialogue_count`、有历史消息注入 memory；Workflow 的 `VariablePool` 只有 system / user_inputs / environment 三类。**多轮能成立，靠的是会话变量 + dialogue_count + memory 三件套。**

**Q2：一次对话请求的完整链路？**
A：Generator 建会话建消息起线程 → Runner 备齐变量池（8 个系统变量 + 会话变量）→ GraphEngine 单线程主循环推图 → 节点从变量池取数、把结果写回变量池 → TaskPipeline 消费队列事件转 SSE。**生产者写队列、消费者读队列，这是流式的地基。**

**Q3：混合检索的分数怎么融合？**
A：`score = vector_weight * cosine + keyword_weight * tfidf_cosine`。关键词分是 jieba 分词后 TF-IDF 再算余弦，IDF 带 `+1` 平滑；向量分如果 metadata 里已有 score 就直接用，否则本地算余弦。**score_threshold 在加权之后截断，top_n 在排序之后截断。**

**Q4：为什么说阈值只在 Rerank 后生效？**
A：因为 `WeightRerankRunner.run` 里阈值判断在加权之后、排序之前。不启用 rerank 时 `DataPostProcessor` 返回 `None`，阈值压根没地方生效。**1.4.3 修的那个 bug（reranker 关闭时返回全部文档）就是这个链条断了。**

**Q5：知识检索节点为什么继承 LLM 节点？**
A：为了元数据过滤的 `automatic` 模式——要用 LLM 从问题里抽过滤条件（`_automatic_metadata_filter_func`）。**Dify 把"用 LLM 做结构化抽取"当基础设施用。**

**Q6：会话变量什么时候写库？**
A：变量赋值节点执行时直接写。`ConversationVariableUpdater.update(...)` 逐条改，`flush()` 统一提交。**LLM 输出不会自动落进会话变量，想持久化必须显式接赋值节点。**

**Q7：父子分段怎么做到"小块检索、大块回答"？**
A：索引和检索都命中 `ChildChunk`，`format_retrieval_documents` 里按 `child_chunk.segment_id` 回查父 `DocumentSegment`，把 `child_chunks` 和 `max_score` 一起带出来。**注意它要求 `DocumentSegment.status == "completed"`，索引中断的段会被静默丢掉。**

**Q8：Dify 原生 RAG 覆盖 18 步里的几步？**
A：10 步。接入、理解、检索、Rerank、生成、降级、输出。**4 步必须调中台**：闸门 A、规则校验、闸门 B、审计回流。不是做不了，是架构定位上不该做。

---

## 十四、依据指针（可复核）

| 结论 | 核验入口（tag `1.5.0`） |
|---|---|
| ChatFlow 入口编排 | `api/core/app/apps/advanced_chat/app_generator.py` |
| 变量池装配 + 系统变量 | `api/core/app/apps/advanced_chat/app_runner.py` |
| 图调度 / 并行 / 重试 | `api/core/workflow/graph_engine/graph_engine.py` |
| 知识检索节点 | `api/core/workflow/nodes/knowledge_retrieval/knowledge_retrieval_node.py` |
| 检索主流程 | `api/core/rag/retrieval/dataset_retrieval.py` |
| 三路并发检索 | `api/core/rag/datasource/retrieval_service.py` |
| 加权融合公式 | `api/core/rag/rerank/weight_rerank.py` |
| 重排工厂 | `api/core/rag/data_post_processor/data_post_processor.py` |
| LLM 节点上下文注入 | `api/core/workflow/nodes/llm/node.py` |
| 会话变量写入 | `api/core/workflow/nodes/variable_assigner/v2/node.py` |
| SSE 事件分派 | `api/core/app/apps/advanced_chat/generate_task_pipeline.py` |
| 离线索引四步 | `api/core/indexing_runner.py` |
| 工作流执行记录 | `api/core/workflow/workflow_cycle_manager.py` |

---

*创建：2026-12-06｜版本锚点：Dify 1.5.0（2025-06-25）｜源码实拉自 GitHub tag `1.5.0`，函数名与事件名未做改写｜与 02 篇分工：02 讲能力边界，本篇讲执行机制*
