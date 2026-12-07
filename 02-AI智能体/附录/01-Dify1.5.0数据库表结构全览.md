# Dify 1.5.0 数据库表结构全览

> 来源：`api/models/` 目录源码（account.py / model.py / dataset.py / provider.py / workflow.py / tools.py / task.py / web.py / api_based_extension.py / source.py）
> 数据库：PostgreSQL，分 `dify`（主库）和 `dify_plugin`（插件库）两个库
> `dify` 主库约 77 张表，`dify_plugin` 库约 10 张表

---

## 一、用户与租户模块（account.py）

### 1. `accounts` — 用户账号

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 用户唯一标识 |
| name | String(255) | 用户名 |
| email | String(255) | 邮箱（唯一索引） |
| password | String(255) | 密码（哈希） |
| password_salt | String(255) | 密码盐 |
| avatar | String(255) | 头像 URL |
| interface_language | String(255) | 界面语言 |
| interface_theme | String(255) | 界面主题 |
| timezone | String(255) | 时区 |
| last_login_at | DateTime | 最后登录时间 |
| last_login_ip | String(255) | 最后登录 IP |
| last_active_at | DateTime | 最后活跃时间 |
| status | String(16) | 状态：pending/uninitialized/active/banned/closed |
| initialized_at | DateTime | 初始化时间 |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### 2. `tenants` — 租户（工作室）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 租户唯一标识 |
| name | String(255) | 租户名称 |
| encrypt_public_key | Text | 加密公钥 |
| plan | String(255) | 套餐：basic 等 |
| status | String(255) | 状态：normal/archive |
| custom_config | Text | 自定义配置（JSON） |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### 3. `tenant_account_joins` — 租户-用户关联

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 关联 ID |
| tenant_id | UUID | 租户 ID |
| account_id | UUID | 用户 ID |
| current | Boolean | 是否为当前租户 |
| role | String(16) | 角色：owner/admin/editor/normal/dataset_operator |
| invited_by | UUID | 邀请人 ID |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

> 唯一约束：(tenant_id, account_id)

### 4. `account_integrates` — 第三方登录集成

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 关联 ID |
| account_id | UUID | 用户 ID |
| provider | String(16) | 提供商：github/google 等 |
| open_id | String(255) | 第三方 open_id |
| encrypted_token | String(255) | 加密 token |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

> 唯一约束：(account_id, provider) 和 (provider, open_id)

### 5. `invitation_codes` — 邀请码

| 字段 | 类型 | 说明 |
|------|------|------|
| id | Integer, PK | 自增 ID |
| batch | String(255) | 批次 |
| code | String(32) | 邀请码 |
| status | String(16) | 状态：unused/used/deprecated |
| used_at | DateTime | 使用时间 |
| used_by_tenant_id | UUID | 使用租户 |
| used_by_account_id | UUID | 使用用户 |
| deprecated_at | DateTime | 废弃时间 |
| created_at | DateTime | 创建时间 |

### 6. `account_plugin_permissions` — 插件权限

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 权限 ID |
| tenant_id | UUID | 租户 ID（唯一） |
| install_permission | String(16) | 安装权限：everyone/admins/noone |
| debug_permission | String(16) | 调试权限：everyone/admins/noone |

---

## 二、应用核心模块（model.py）

### 7. `dify_setups` — Dify 安装配置

| 字段 | 类型 | 说明 |
|------|------|------|
| version | String(255), PK | 版本号 |
| setup_at | DateTime | 安装时间 |

### 8. `apps` — 应用主表

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 应用 ID |
| tenant_id | UUID | 租户 ID |
| name | String(255) | 应用名称 |
| description | Text | 应用描述 |
| mode | String(255) | 模式：completion/chat/advanced-chat/agent-chat/workflow/channel |
| icon_type | String(255) | 图标类型：image/emoji |
| icon | String(255) | 图标 |
| icon_background | String(255) | 图标背景色 |
| app_model_config_id | UUID | 关联的模型配置 ID |
| workflow_id | UUID | 关联的工作流 ID |
| status | String(255) | 状态：normal 等 |
| enable_site | Boolean | 是否启用站点 |
| enable_api | Boolean | 是否启用 API |
| api_rpm | Integer | API 每分钟限流 |
| api_rph | Integer | API 每小时限流 |
| is_demo | Boolean | 是否演示应用 |
| is_public | Boolean | 是否公开 |
| is_universal | Boolean | 是否通用 |
| tracing | Text | Tracing 配置 |
| max_active_requests | Integer | 最大并发请求数 |
| created_by | UUID | 创建人 |
| created_at | DateTime | 创建时间 |
| updated_by | UUID | 更新人 |
| updated_at | DateTime | 更新时间 |
| use_icon_as_answer_icon | Boolean | 是否用应用图标作为回复图标 |

### 9. `app_model_configs` — 应用模型配置

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 配置 ID |
| app_id | UUID | 应用 ID |
| provider | String(255) | 模型提供商 |
| model_id | String(255) | 模型 ID |
| configs | JSON | 配置信息 |
| opening_statement | Text | 开场白 |
| suggested_questions | Text | 建议问题 |
| suggested_questions_after_answer | Text | 回复后建议问题 |
| speech_to_text | Text | 语音转文字配置 |
| text_to_speech | Text | 文字转语音配置 |
| more_like_this | Text | 相似问题配置 |
| model | Text | 模型配置 |
| user_input_form | Text | 用户输入表单 |
| dataset_query_variable | String(255) | 知识库查询变量 |
| pre_prompt | Text | 前置提示词 |
| agent_mode | Text | Agent 模式配置 |
| sensitive_word_avoidance | Text | 敏感词规避 |
| retriever_resource | Text | 检索资源配置 |
| prompt_type | String(255) | 提示词类型：simple/advanced |
| chat_prompt_config | Text | 对话提示词配置 |
| completion_prompt_config | Text | 补全提示词配置 |
| dataset_configs | Text | 知识库配置 |
| external_data_tools | Text | 外部数据工具 |
| file_upload | Text | 文件上传配置 |
| created_by | UUID | 创建人 |
| created_at | DateTime | 创建时间 |
| updated_by | UUID | 更新人 |
| updated_at | DateTime | 更新时间 |

### 10. `recommended_apps` — 推荐应用

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 推荐 ID |
| app_id | UUID | 应用 ID |
| description | JSON | 描述（多语言） |
| copyright | String(255) | 版权信息 |
| privacy_policy | String(255) | 隐私政策 |
| custom_disclaimer | Text | 自定义声明 |
| category | String(255) | 分类 |
| position | Integer | 排序位置 |
| is_listed | Boolean | 是否上架 |
| install_count | Integer | 安装次数 |
| language | String(255) | 语言 |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### 11. `installed_apps` — 已安装应用

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 安装记录 ID |
| tenant_id | UUID | 租户 ID |
| app_id | UUID | 应用 ID |
| app_owner_tenant_id | UUID | 应用所属租户 |
| position | Integer | 排序位置 |
| is_pinned | Boolean | 是否置顶 |
| last_used_at | DateTime | 最后使用时间 |
| created_at | DateTime | 创建时间 |

### 12. `conversations` — 对话会话

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 对话 ID |
| app_id | UUID | 应用 ID |
| app_model_config_id | UUID | 模型配置 ID |
| model_provider | String(255) | 模型提供商 |
| override_model_configs | Text | 覆盖的模型配置 |
| model_id | String(255) | 模型 ID |
| mode | String(255) | 对话模式 |
| name | String(255) | 对话名称 |
| summary | Text | 对话摘要 |
| inputs | JSON | 输入变量 |
| introduction | Text | 介绍 |
| system_instruction | Text | 系统指令 |
| system_instruction_tokens | Integer | 系统指令 token 数 |
| status | String(255) | 状态 |
| invoke_from | String(255) | 调用来源 |
| from_source | String(255) | 来源：console/api |
| from_end_user_id | UUID | 终端用户 ID |
| from_account_id | UUID | 管理员 ID |
| read_at | DateTime | 已读时间 |
| read_account_id | UUID | 已读管理员 ID |
| dialogue_count | Integer | 对话消息数 |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |
| is_deleted | Boolean | 是否删除 |

### 13. `messages` — 消息（对话核心）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 消息 ID |
| app_id | UUID | 应用 ID |
| model_provider | String(255) | 模型提供商 |
| model_id | String(255) | 模型 ID |
| override_model_configs | Text | 覆盖配置 |
| conversation_id | UUID | 对话 ID（FK → conversations） |
| inputs | JSON | 输入变量 |
| query | Text | 用户提问 |
| message | JSON | 消息体 |
| message_tokens | Integer | 问题 token 数 |
| message_unit_price | Numeric(10,4) | 问题单价 |
| message_price_unit | Numeric(10,7) | 问题价格单位 |
| answer | Text | AI 回复 |
| answer_tokens | Integer | 回复 token 数 |
| answer_unit_price | Numeric(10,4) | 回复单价 |
| answer_price_unit | Numeric(10,7) | 回复价格单位 |
| parent_message_id | UUID | 父消息 ID（多轮对话） |
| provider_response_latency | Float | 模型响应延迟 |
| total_price | Numeric(10,7) | 总费用 |
| currency | String(255) | 货币 |
| status | String(255) | 状态：normal/error |
| error | Text | 错误信息 |
| message_metadata | Text | 消息元数据 |
| invoke_from | String(255) | 调用来源 |
| from_source | String(255) | 来源 |
| from_end_user_id | UUID | 终端用户 ID |
| from_account_id | UUID | 管理员 ID |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |
| agent_based | Boolean | 是否 Agent 驱动 |
| workflow_run_id | UUID | 工作流运行 ID |

### 14. `message_feedbacks` — 消息反馈

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 反馈 ID |
| app_id | UUID | 应用 ID |
| conversation_id | UUID | 对话 ID |
| message_id | UUID | 消息 ID（FK → messages） |
| rating | String(255) | 评级：like/dislike |
| content | Text | 反馈内容 |
| from_source | String(255) | 来源 |
| from_end_user_id | UUID | 终端用户 ID |
| from_account_id | UUID | 管理员 ID |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### 15. `message_files` — 消息文件

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 文件 ID |
| message_id | UUID | 消息 ID |
| type | String(255) | 文件类型 |
| transfer_method | String(255) | 传输方式 |
| url | Text | 文件 URL |
| belongs_to | String(255) | 归属：user/assistant |
| upload_file_id | UUID | 上传文件 ID |
| created_by_role | String(255) | 创建者角色 |
| created_by | UUID | 创建者 ID |
| created_at | DateTime | 创建时间 |

### 16. `message_annotations` — 消息标注

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 标注 ID |
| app_id | UUID | 应用 ID |
| conversation_id | UUID | 对话 ID |
| message_id | UUID | 消息 ID |
| question | Text | 标注问题 |
| content | Text | 标注内容 |
| hit_count | Integer | 命中次数 |
| account_id | UUID | 创建者 ID |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### 17. `app_annotation_hit_histories` — 标注命中历史

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 记录 ID |
| app_id | UUID | 应用 ID |
| annotation_id | UUID | 标注 ID |
| source | Text | 来源 |
| question | Text | 命中问题 |
| account_id | UUID | 管理员 ID |
| created_at | DateTime | 创建时间 |
| score | Float | 匹配分数 |
| message_id | UUID | 消息 ID |
| annotation_question | Text | 标注问题 |
| annotation_content | Text | 标注内容 |

### 18. `app_annotation_settings` — 标注设置

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 设置 ID |
| app_id | UUID | 应用 ID |
| score_threshold | Float | 分数阈值 |
| collection_binding_id | UUID | 集合绑定 ID |
| created_user_id | UUID | 创建人 ID |
| created_at | DateTime | 创建时间 |
| updated_user_id | UUID | 更新人 ID |
| updated_at | DateTime | 更新时间 |

### 19. `operation_logs` — 操作日志

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 日志 ID |
| tenant_id | UUID | 租户 ID |
| account_id | UUID | 操作人 ID |
| action | String(255) | 操作动作 |
| content | JSON | 操作内容 |
| created_at | DateTime | 创建时间 |
| created_ip | String(255) | 创建 IP |
| updated_at | DateTime | 更新时间 |

### 20. `end_users` — 终端用户

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 用户 ID |
| tenant_id | UUID | 租户 ID |
| app_id | UUID | 应用 ID |
| type | String(255) | 用户类型 |
| external_user_id | String(255) | 外部用户 ID |
| name | String(255) | 用户名 |
| is_anonymous | Boolean | 是否匿名 |
| session_id | String | 会话 ID |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### 21. `sites` — 站点（网页应用）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 站点 ID |
| app_id | UUID | 应用 ID |
| title | String(255) | 标题 |
| icon_type | String(255) | 图标类型 |
| icon | String(255) | 图标 |
| icon_background | String(255) | 图标背景 |
| description | Text | 描述 |
| default_language | String(255) | 默认语言 |
| chat_color_theme | String(255) | 对话主题色 |
| chat_color_theme_inverted | Boolean | 是否反色 |
| copyright | String(255) | 版权 |
| privacy_policy | String(255) | 隐私政策 |
| show_workflow_steps | Boolean | 是否显示工作流步骤 |
| use_icon_as_answer_icon | Boolean | 是否用图标作回复图标 |
| custom_disclaimer | Text | 自定义声明 |
| customize_domain | String(255) | 自定义域名 |
| customize_token_strategy | String(255) | Token 策略 |
| prompt_public | Boolean | 是否公开提示词 |
| status | String(255) | 状态 |
| created_by | UUID | 创建人 |
| created_at | DateTime | 创建时间 |
| updated_by | UUID | 更新人 |
| updated_at | DateTime | 更新时间 |
| code | String(255) | 站点代码 |

### 22. `api_tokens` — API 令牌

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 令牌 ID |
| app_id | UUID | 应用 ID |
| tenant_id | UUID | 租户 ID |
| type | String(16) | 类型：app/end_user |
| token | String(255) | 令牌值 |
| last_used_at | DateTime | 最后使用时间 |
| created_at | DateTime | 创建时间 |

### 23. `upload_files` — 上传文件

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 文件 ID |
| tenant_id | UUID | 租户 ID |
| storage_type | String(255) | 存储类型：local/s3/azure-blob 等 |
| key | String(255) | 存储键 |
| name | String(255) | 文件名 |
| size | Integer | 文件大小 |
| extension | String(255) | 扩展名 |
| mime_type | String(255) | MIME 类型 |
| created_by_role | String(255) | 创建者角色 |
| created_by | UUID | 创建者 ID |
| created_at | DateTime | 创建时间 |
| used | Boolean | 是否已使用 |
| used_by | UUID | 使用者 ID |
| used_at | DateTime | 使用时间 |
| hash | String(255) | 文件哈希 |
| source_url | Text | 来源 URL |

### 24. `api_requests` — API 请求记录

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 请求 ID |
| tenant_id | UUID | 租户 ID |
| api_token_id | UUID | API 令牌 ID |
| path | String(255) | 请求路径 |
| request | Text | 请求内容 |
| response | Text | 响应内容 |
| ip | String(255) | 请求 IP |
| created_at | DateTime | 创建时间 |

### 25. `message_chains` — 消息链（Agent 执行链）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 链 ID |
| message_id | UUID | 消息 ID |
| type | String(255) | 链类型 |
| input | Text | 输入 |
| output | Text | 输出 |
| created_at | DateTime | 创建时间 |

### 26. `message_agent_thoughts` — Agent 思考记录

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 记录 ID |
| message_id | UUID | 消息 ID |
| message_chain_id | UUID | 消息链 ID |
| position | Integer | 思考步骤序号 |
| thought | Text | 思考内容 |
| tool | Text | 使用的工具（分号分隔） |
| tool_labels_str | Text | 工具标签（JSON） |
| tool_meta_str | Text | 工具元数据（JSON） |
| tool_input | Text | 工具输入 |
| observation | Text | 工具观察结果 |
| tool_process_data | Text | 工具处理数据 |
| message | Text | 消息 |
| message_token | Integer | 消息 token |
| message_unit_price | Numeric | 消息单价 |
| message_price_unit | Numeric(10,7) | 消息价格单位 |
| message_files | Text | 消息文件（JSON） |
| answer | Text | 回复 |
| answer_token | Integer | 回复 token |
| answer_unit_price | Numeric | 回复单价 |
| answer_price_unit | Numeric(10,7) | 回复价格单位 |
| tokens | Integer | 总 token |
| total_price | Numeric | 总费用 |
| currency | String | 货币 |
| latency | Float | 延迟 |
| created_by_role | String | 创建者角色 |
| created_by | UUID | 创建者 ID |
| created_at | DateTime | 创建时间 |

### 27. `dataset_retriever_resources` — 检索资源（命中的知识库内容）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 资源 ID |
| message_id | UUID | 消息 ID |
| position | Integer | 位置序号 |
| dataset_id | UUID | 知识库 ID |
| dataset_name | Text | 知识库名称 |
| document_id | UUID | 文档 ID |
| document_name | Text | 文档名称 |
| data_source_type | Text | 数据源类型 |
| segment_id | UUID | 分段 ID |
| score | Float | 匹配分数 |
| content | Text | 命中内容 |
| hit_count | Integer | 命中次数 |
| word_count | Integer | 词数 |
| segment_position | Integer | 分段位置 |
| index_node_hash | Text | 索引哈希 |
| retriever_from | Text | 检索来源 |
| created_by | UUID | 创建者 ID |
| created_at | DateTime | 创建时间 |

### 28. `tags` — 标签

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 标签 ID |
| tenant_id | UUID | 租户 ID |
| type | String(16) | 标签类型 |
| name | String(255) | 标签名 |
| created_by | UUID | 创建者 ID |
| created_at | DateTime | 创建时间 |

### 29. `tag_bindings` — 标签绑定

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 绑定 ID |
| tenant_id | UUID | 租户 ID |
| tag_id | UUID | 标签 ID |
| target_id | UUID | 目标 ID（app/dataset） |
| created_by | UUID | 创建者 ID |
| created_at | DateTime | 创建时间 |

### 30. `trace_app_config` — Tracing 配置

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 配置 ID |
| app_id | UUID | 应用 ID |
| tracing_provider | String(255) | Tracing 提供商（langfuse 等） |
| tracing_config | JSON | Tracing 配置 |
| is_active | Boolean | 是否启用 |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

---

## 三、知识库模块（dataset.py）

### 31. `datasets` — 知识库

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 知识库 ID |
| tenant_id | UUID | 租户 ID |
| name | String(255) | 名称 |
| description | Text | 描述 |
| provider | String(255) | 向量库提供商 |
| permission | String(255) | 权限 |
| data_source_type | String(255) | 数据源类型 |
| indexing_technique | String(255) | 索引技术：economy/high_quality |
| index_struct | Text | 索引结构（记录向量库 class 信息） |
| created_by | UUID | 创建者 ID |
| created_at | DateTime | 创建时间 |
| updated_by | UUID | 更新者 ID |
| updated_at | DateTime | 更新时间 |
| embedding_model | String(255) | 嵌入模型 |
| embedding_model_provider | String(255) | 嵌入模型提供商 |
| collection_binding_id | UUID | 集合绑定 ID |
| retrieval_model | JSONB | 检索模型配置 |
| built_in_field_enabled | Boolean | 是否启用内置字段 |

### 32. `dataset_process_rules` — 处理规则

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 规则 ID |
| dataset_id | UUID | 知识库 ID |
| mode | String(255) | 处理模式：automatic/custom |
| rules | Text | 规则配置（JSON） |
| created_by | UUID | 创建者 ID |
| created_at | DateTime | 创建时间 |

### 33. `documents` — 文档

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 文档 ID |
| tenant_id | UUID | 租户 ID |
| dataset_id | UUID | 知识库 ID |
| position | Integer | 文档序号 |
| data_source_type | String(255) | 数据源类型：upload_file/notion_import/web |
| data_source_info | Text | 数据源信息 |
| dataset_process_rule_id | UUID | 处理规则 ID |
| batch | String(255) | 批次 |
| name | String(255) | 文档名 |
| created_from | String(255) | 创建来源 |
| created_by | UUID | 创建者 ID |
| created_api_request_id | UUID | API 请求 ID |
| created_at | DateTime | 创建时间 |
| processing_started_at | DateTime | 处理开始时间 |
| file_id | Text | 文件 ID |
| word_count | Integer | 词数 |
| parsing_completed_at | DateTime | 解析完成时间 |
| cleaning_completed_at | DateTime | 清洗完成时间 |
| splitting_completed_at | DateTime | 分段完成时间 |
| tokens | Integer | token 数 |
| indexing_latency | Float | 索引延迟 |
| completed_at | DateTime | 完成时间 |
| is_paused | Boolean | 是否暂停 |
| paused_by | UUID | 暂停人 ID |
| paused_at | DateTime | 暂停时间 |
| error | Text | 错误信息 |
| stopped_at | DateTime | 停止时间 |
| indexing_status | String(255) | 索引状态：waiting/parsing/cleaning/splitting/indexing/completed/error |
| enabled | Boolean | 是否启用 |
| disabled_at | DateTime | 禁用时间 |
| disabled_by | UUID | 禁用人 ID |
| archived | Boolean | 是否归档 |
| archived_reason | String(255) | 归档原因 |
| archived_by | UUID | 归档人 ID |
| archived_at | DateTime | 归档时间 |
| updated_at | DateTime | 更新时间 |
| doc_type | String(40) | 文档类型 |
| doc_metadata | JSONB | 文档元数据 |
| doc_form | String(255) | 文档格式 |
| doc_language | String(255) | 文档语言 |

### 34. `document_segments` — 文档分段

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 分段 ID |
| tenant_id | UUID | 租户 ID |
| dataset_id | UUID | 知识库 ID |
| document_id | UUID | 文档 ID |
| position | Integer | 分段序号 |
| content | Text | 分段内容 |
| answer | Text | 分段答案（Q&A 模式） |
| word_count | Integer | 词数 |
| tokens | Integer | token 数 |
| keywords | JSON | 关键词 |
| index_node_id | String(255) | 向量库节点 ID |
| index_node_hash | String(255) | 索引哈希 |
| hit_count | Integer | 命中次数 |
| enabled | Boolean | 是否启用 |
| disabled_at | DateTime | 禁用时间 |
| disabled_by | UUID | 禁用人 ID |
| status | String(255) | 状态 |
| created_by | UUID | 创建者 ID |
| created_at | DateTime | 创建时间 |
| updated_by | UUID | 更新者 ID |
| updated_at | DateTime | 更新时间 |
| indexing_at | DateTime | 索引时间 |
| completed_at | DateTime | 完成时间 |
| error | Text | 错误信息 |
| stopped_at | DateTime | 停止时间 |

### 35. `child_chunks` — 子分段（父子分段模式）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 子分段 ID |
| tenant_id | UUID | 租户 ID |
| dataset_id | UUID | 知识库 ID |
| document_id | UUID | 文档 ID |
| segment_id | UUID | 父分段 ID |
| position | Integer | 子分段序号 |
| content | Text | 内容 |
| word_count | Integer | 词数 |
| index_node_id | String(255) | 向量库节点 ID |
| index_node_hash | String(255) | 索引哈希 |
| type | String(255) | 类型 |
| created_by | UUID | 创建者 ID |
| created_at | DateTime | 创建时间 |
| updated_by | UUID | 更新者 ID |
| updated_at | DateTime | 更新时间 |
| indexing_at | DateTime | 索引时间 |
| completed_at | DateTime | 完成时间 |
| error | Text | 错误信息 |

### 36. `app_dataset_joins` — 应用-知识库关联

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 关联 ID |
| app_id | UUID | 应用 ID |
| dataset_id | UUID | 知识库 ID |
| created_at | DateTime | 创建时间 |

### 37. `dataset_queries` — 知识库查询记录

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 查询 ID |
| dataset_id | UUID | 知识库 ID |
| content | Text | 查询内容 |
| source | String(255) | 来源 |
| source_app_id | UUID | 来源应用 ID |
| created_by_role | String | 创建者角色 |
| created_by | UUID | 创建者 ID |
| created_at | DateTime | 创建时间 |

### 38. `dataset_keyword_tables` — 关键词表

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 表 ID |
| dataset_id | UUID | 知识库 ID |
| keyword_table | Text | 关键词表（JSON） |
| data_source_type | String(255) | 数据源类型 |

### 39. `embeddings` — 向量嵌入缓存

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 嵌入 ID |
| model_name | String(255) | 模型名 |
| hash | String(64) | 哈希值 |
| embedding | LargeBinary | 向量数据（二进制） |
| created_at | DateTime | 创建时间 |
| provider_name | String(255) | 提供商名 |

> 唯一约束：(model_name, hash, provider_name)

### 40. `dataset_collection_bindings` — 集合绑定

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 绑定 ID |
| provider_name | String(255) | 提供商名 |
| model_name | String(255) | 模型名 |
| type | String(40) | 类型 |
| collection_name | String(64) | 集合名 |
| created_at | DateTime | 创建时间 |

### 41. `tidb_auth_bindings` — TiDB 认证绑定

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 绑定 ID |
| tenant_id | UUID | 租户 ID |
| cluster_id | String(255) | TiDB 集群 ID |
| cluster_name | String(255) | 集群名 |
| active | Boolean | 是否活跃 |
| status | String(255) | 状态 |
| account | String(255) | 账号 |
| password | String(255) | 密码 |
| created_at | DateTime | 创建时间 |

### 42. `whitelists` — 白名单

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 白名单 ID |
| tenant_id | UUID | 租户 ID |
| category | String(255) | 分类 |
| created_at | DateTime | 创建时间 |

### 43. `dataset_permissions` — 知识库权限

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 权限 ID |
| dataset_id | UUID | 知识库 ID |
| account_id | UUID | 用户 ID |
| tenant_id | UUID | 租户 ID |
| has_permission | Boolean | 是否有权限 |
| created_at | DateTime | 创建时间 |

### 44. `external_knowledge_apis` — 外部知识库 API

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | API ID |
| name | String(255) | 名称 |
| description | String(255) | 描述 |
| tenant_id | UUID | 租户 ID |
| settings | Text | 设置（JSON） |
| created_by | UUID | 创建者 ID |
| created_at | DateTime | 创建时间 |
| updated_by | UUID | 更新者 ID |
| updated_at | DateTime | 更新时间 |

### 45. `external_knowledge_bindings` — 外部知识库绑定

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 绑定 ID |
| tenant_id | UUID | 租户 ID |
| external_knowledge_api_id | UUID | 外部 API ID |
| dataset_id | UUID | 知识库 ID |
| external_knowledge_id | Text | 外部知识库 ID |
| created_by | UUID | 创建者 ID |
| created_at | DateTime | 创建时间 |
| updated_by | UUID | 更新者 ID |
| updated_at | DateTime | 更新时间 |

### 46. `dataset_auto_disable_logs` — 自动禁用日志

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 日志 ID |
| tenant_id | UUID | 租户 ID |
| dataset_id | UUID | 知识库 ID |
| document_id | UUID | 文档 ID |
| notified | Boolean | 是否已通知 |
| created_at | DateTime | 创建时间 |

### 47. `rate_limit_logs` — 限流日志

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 日志 ID |
| tenant_id | UUID | 租户 ID |
| subscription_plan | String(255) | 订阅套餐 |
| operation | String(255) | 操作 |
| created_at | DateTime | 创建时间 |

### 48. `dataset_metadatas` — 元数据定义

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 元数据 ID |
| tenant_id | UUID | 租户 ID |
| dataset_id | UUID | 知识库 ID |
| type | String(255) | 类型：string/number |
| name | String(255) | 名称 |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |
| created_by | UUID | 创建者 ID |
| updated_by | UUID | 更新者 ID |

### 49. `dataset_metadata_bindings` — 元数据绑定

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 绑定 ID |
| tenant_id | UUID | 租户 ID |
| dataset_id | UUID | 知识库 ID |
| metadata_id | UUID | 元数据 ID |
| document_id | UUID | 文档 ID |
| created_at | DateTime | 创建时间 |
| created_by | UUID | 创建者 ID |

---

## 四、模型提供商模块（provider.py）

### 50. `providers` — 模型提供商

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 提供商 ID |
| tenant_id | UUID | 租户 ID |
| provider_name | String(255) | 提供商名（如 openai） |
| provider_type | String(40) | 类型：custom/system |
| encrypted_config | Text | 加密配置（API Key 等） |
| is_valid | Boolean | 是否有效 |
| last_used | DateTime | 最后使用时间 |
| quota_type | String(40) | 配额类型：paid/free/trial |
| quota_limit | BigInteger | 配额上限 |
| quota_used | BigInteger | 已用配额 |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### 51. `provider_models` — 提供商模型

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 模型 ID |
| tenant_id | UUID | 租户 ID |
| provider_name | String(255) | 提供商名 |
| model_name | String(255) | 模型名 |
| model_type | String(40) | 模型类型：llm/text-embedding/rerank 等 |
| encrypted_config | Text | 加密配置 |
| is_valid | Boolean | 是否有效 |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### 52. `tenant_default_models` — 租户默认模型

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 记录 ID |
| tenant_id | UUID | 租户 ID |
| provider_name | String(255) | 提供商名 |
| model_name | String(255) | 模型名 |
| model_type | String(40) | 模型类型 |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### 53. `tenant_preferred_model_providers` — 租户首选模型提供商

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 记录 ID |
| tenant_id | UUID | 租户 ID |
| provider_name | String(255) | 提供商名 |
| preferred_provider_type | String(40) | 首选类型：custom/system |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### 54. `provider_orders` — 提供商订单

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 订单 ID |
| tenant_id | UUID | 租户 ID |
| provider_name | String(255) | 提供商名 |
| account_id | UUID | 用户 ID |
| payment_product_id | String(191) | 支付产品 ID |
| payment_id | String(191) | 支付 ID |
| transaction_id | String(191) | 交易 ID |
| quantity | Integer | 数量 |
| currency | String(40) | 货币 |
| total_amount | Integer | 总金额 |
| payment_status | String(40) | 支付状态：wait_pay 等 |
| paid_at | DateTime | 支付时间 |
| pay_failed_at | DateTime | 支付失败时间 |
| refunded_at | DateTime | 退款时间 |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### 55. `provider_model_settings` — 模型设置

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 设置 ID |
| tenant_id | UUID | 租户 ID |
| provider_name | String(255) | 提供商名 |
| model_name | String(255) | 模型名 |
| model_type | String(40) | 模型类型 |
| enabled | Boolean | 是否启用 |
| load_balancing_enabled | Boolean | 是否启用负载均衡 |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### 56. `load_balancing_model_configs` — 负载均衡配置

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 配置 ID |
| tenant_id | UUID | 租户 ID |
| provider_name | String(255) | 提供商名 |
| model_name | String(255) | 模型名 |
| model_type | String(40) | 模型类型 |
| name | String(255) | 配置名 |
| encrypted_config | Text | 加密配置 |
| enabled | Boolean | 是否启用 |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

---

## 五、工作流模块（workflow.py）

### 57. `workflows` — 工作流定义

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 工作流 ID |
| tenant_id | UUID | 租户 ID |
| app_id | UUID | 应用 ID |
| type | String | 类型：workflow/advanced-chat |
| version | String | 版本号（如 draft） |
| marked_name | String | 标记名 |
| marked_comment | String | 标记注释 |
| graph | Text | 工作流图（JSON，含节点和边） |
| features | Text | 功能特性配置 |
| created_by | UUID | 创建者 ID |
| created_at | DateTime | 创建时间 |
| updated_by | UUID | 更新者 ID |
| updated_at | DateTime | 更新时间 |
| environment_variables | Text | 环境变量（JSON） |
| conversation_variables | Text | 对话变量（JSON） |

### 58. `workflow_runs` — 工作流运行记录

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 运行 ID |
| tenant_id | UUID | 租户 ID |
| app_id | UUID | 应用 ID |
| workflow_id | UUID | 工作流 ID |
| type | String | 类型 |
| triggered_from | String | 触发来源：app_run/api_debug |
| version | String | 运行版本 |
| graph | Text | 运行时的图（快照） |
| inputs | Text | 输入（JSON） |
| status | String | 状态：running/succeeded/failed/stopped |
| outputs | Text | 输出（JSON） |
| error | Text | 错误信息 |
| elapsed_time | Float | 执行耗时（秒） |
| total_tokens | Integer | 总 token 数 |
| total_steps | Integer | 总步骤数 |
| created_by_role | String | 创建者角色 |
| created_by | UUID | 创建者 ID |
| created_at | DateTime | 创建时间 |
| finished_at | DateTime | 完成时间 |
| exceptions_count | Integer | 异常次数 |

### 59. `workflow_node_executions` — 工作流节点执行记录

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 执行 ID |
| tenant_id | UUID | 租户 ID |
| app_id | UUID | 应用 ID |
| workflow_id | UUID | 工作流 ID |
| triggered_from | String | 触发来源 |
| workflow_run_id | UUID | 工作流运行 ID |
| index | Integer | 执行序号 |
| predecessor_node_id | String | 前驱节点 ID |
| node_execution_id | String | 节点执行 ID |
| node_id | String | 节点 ID |
| node_type | String | 节点类型：start/llm/http-request/code 等 |
| title | String | 节点标题 |
| inputs | Text | 节点输入（JSON） |
| process_data | Text | 处理数据 |
| outputs | Text | 节点输出（JSON） |
| status | String | 状态：running/succeeded/failed/stopped |
| error | Text | 错误信息 |
| elapsed_time | Float | 节点耗时 |
| execution_metadata | Text | 执行元数据 |
| created_at | DateTime | 创建时间 |
| created_by_role | String | 创建者角色 |
| created_by | UUID | 创建者 ID |
| finished_at | DateTime | 完成时间 |

### 60. `workflow_app_logs` — 工作流应用日志

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 日志 ID |
| tenant_id | UUID | 租户 ID |
| app_id | UUID | 应用 ID |
| workflow_id | UUID | 工作流 ID |
| workflow_run_id | UUID | 工作流运行 ID |
| created_from | String | 创建来源 |
| created_by_role | String | 创建者角色 |
| created_by | UUID | 创建者 ID |
| created_at | DateTime | 创建时间 |

### 61. `workflow_conversation_variables` — 工作流对话变量

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 变量 ID |
| conversation_id | UUID | 对话 ID |
| app_id | UUID | 应用 ID |
| data | Text | 变量数据（JSON） |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### 62. `workflow_draft_variables` — 工作流草稿变量

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 变量 ID |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |
| app_id | UUID | 应用 ID |
| last_edited_at | DateTime | 最后编辑时间 |
| node_id | String | 节点 ID |
| name | String | 变量名 |
| description | String | 变量描述 |
| selector | String | 选择器路径 |
| value_type | String | 值类型 |
| value | String | 变量值 |
| visible | Boolean | 是否可见 |
| editable | Boolean | 是否可编辑 |
| node_execution_id | String | 节点执行 ID |

---

## 六、工具模块（tools.py）

### 63. `tool_builtin_providers` — 内置工具提供商

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 提供商 ID |
| tenant_id | UUID | 租户 ID |
| user_id | UUID | 用户 ID |
| provider | String(256) | 提供商名 |
| encrypted_credentials | Text | 加密凭证 |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### 64. `tool_api_providers` — API 工具提供商

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 提供商 ID |
| name | String(255) | 名称 |
| icon | String(255) | 图标 |
| schema | Text | OpenAPI schema |
| schema_type_str | String(40) | Schema 类型 |
| user_id | UUID | 用户 ID |
| tenant_id | UUID | 租户 ID |
| description | Text | 描述 |
| tools_str | Text | 工具列表（JSON） |
| credentials_str | Text | 凭证（JSON） |
| privacy_policy | String(255) | 隐私政策 |
| custom_disclaimer | Text | 自定义声明 |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### 65. `tool_label_bindings` — 工具标签绑定

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 绑定 ID |
| tool_id | String(64) | 工具 ID |
| tool_type | String(40) | 工具类型 |
| label_name | String(40) | 标签名 |

### 66. `tool_workflow_providers` — 工作流工具提供商

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 提供商 ID |
| name | String(255) | 名称 |
| label | String(255) | 标签 |
| icon | String(255) | 图标 |
| app_id | UUID | 应用 ID |
| version | String(255) | 版本 |
| user_id | UUID | 用户 ID |
| tenant_id | UUID | 租户 ID |
| description | Text | 描述 |
| parameter_configuration | Text | 参数配置（JSON） |
| privacy_policy | String(255) | 隐私政策 |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### 67. `tool_model_invokes` — 工具模型调用记录

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 记录 ID |
| user_id | UUID | 用户 ID |
| tenant_id | UUID | 租户 ID |
| provider | String(255) | 提供商 |
| tool_type | String(40) | 工具类型 |
| tool_name | String(40) | 工具名 |
| model_parameters | Text | 模型参数 |
| prompt_messages | Text | 提示消息 |
| model_response | Text | 模型响应 |
| prompt_tokens | Integer | 问题 token |
| answer_tokens | Integer | 回复 token |
| answer_unit_price | Numeric(10,4) | 回复单价 |
| answer_price_unit | Numeric(10,7) | 价格单位 |
| provider_response_latency | Float | 响应延迟 |
| total_price | Numeric(10,7) | 总费用 |
| currency | String(255) | 货币 |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### 68. `tool_conversation_variables` — 工具对话变量（已废弃）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 变量 ID |
| user_id | UUID | 用户 ID |
| tenant_id | UUID | 租户 ID |
| conversation_id | UUID | 对话 ID |
| variables_str | Text | 变量池（JSON） |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### 69. `tool_files` — 工具生成文件

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 文件 ID |
| user_id | UUID | 用户 ID |
| tenant_id | UUID | 租户 ID |
| conversation_id | UUID | 对话 ID |
| file_key | String(255) | 文件存储键 |
| mimetype | String(255) | MIME 类型 |
| original_url | String(2048) | 原始 URL |
| name | String | 文件名 |
| size | Integer | 文件大小 |

### 70. `tool_published_apps` — 已发布应用工具（已废弃）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 记录 ID |
| app_id | UUID | 应用 ID（FK → apps） |
| user_id | UUID | 用户 ID |
| description | Text | 描述 |
| llm_description | Text | LLM 描述 |
| query_description | Text | 查询描述 |
| query_name | String(40) | 查询参数名 |
| tool_name | String(40) | 工具名 |
| author | String(40) | 作者 |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

---

## 七、其他模块

### 71. `celery_taskmeta` — Celery 任务元数据（task.py）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | Integer, PK | 自增 ID |
| task_id | String(155) | Celery 任务 ID |
| status | String(50) | 任务状态 |
| result | PickleType | 任务结果 |
| date_done | DateTime | 完成时间 |
| traceback | Text | 异常堆栈 |
| name | String(155) | 任务名 |
| args | LargeBinary | 位置参数 |
| kwargs | LargeBinary | 关键字参数 |
| worker | String(155) | Worker 名 |
| retries | Integer | 重试次数 |
| queue | String(155) | 队列名 |

### 72. `celery_tasksetmeta` — Celery 任务集（task.py）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | Integer, PK | 自增 ID |
| taskset_id | String(155) | 任务集 ID |
| result | PickleType | 任务集结果 |
| date_done | DateTime | 完成时间 |

### 73. `saved_messages` — 保存的消息（web.py）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 保存 ID |
| app_id | UUID | 应用 ID |
| message_id | UUID | 消息 ID（FK → messages） |
| created_by_role | String(255) | 创建者角色 |
| created_by | UUID | 创建者 ID |
| created_at | DateTime | 创建时间 |

### 74. `pinned_conversations` — 置顶对话（web.py）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 置顶 ID |
| app_id | UUID | 应用 ID |
| conversation_id | UUID | 对话 ID |
| created_by_role | String(255) | 创建者角色 |
| created_by | UUID | 创建者 ID |
| created_at | DateTime | 创建时间 |

### 75. `api_based_extensions` — API 扩展（api_based_extension.py）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 扩展 ID |
| tenant_id | UUID | 租户 ID |
| name | String(255) | 名称 |
| api_endpoint | String(255) | API 端点 |
| api_key | Text | API Key |
| created_at | DateTime | 创建时间 |

### 76. `data_source_oauth_bindings` — 数据源 OAuth 绑定（source.py）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 绑定 ID |
| tenant_id | UUID | 租户 ID |
| access_token | String(255) | 访问令牌 |
| provider | String(255) | 提供商（notion 等） |
| source_info | JSONB | 数据源信息 |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |
| disabled | Boolean | 是否禁用 |

### 77. `data_source_api_key_auth_bindings` — 数据源 API Key 认证绑定（source.py）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID, PK | 绑定 ID |
| tenant_id | UUID | 租户 ID |
| category | String(255) | 分类 |
| provider | String(255) | 提供商 |
| credentials | Text | 凭证（JSON） |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |
| disabled | Boolean | 是否禁用 |

---

## 八、dify_plugin 插件库

插件库相对独立，表结构如下（源码在 `api/core/plugin/` 下）：

| 表名 | 说明 |
|------|------|
| `plugins` | 插件信息（名称、版本、作者、描述） |
| `plugin_declarations` | 插件声明（查询名、版本、提供商、描述等） |
| `ai_model_installations` | 模型插件安装记录 |
| `plugin_installations` | 插件安装记录 |
| `plugin_runtime_records` | 插件运行时记录 |
| `tool_declarations` | 工具声明 |
| `endpoint_declarations` | 端点声明 |
| `auth_declarations` | 认证声明 |
| `plugin_dependencies` | 插件依赖关系 |
| `plugin_permissions` | 插件权限 |

---

## 九、核心表关联关系

```
tenants (租户)
  └─ tenant_account_joins (租户-用户关联)
       └─ accounts (用户)

apps (应用)
  ├─ app_model_configs (模型配置)
  ├─ workflows (工作流定义)
  ├─ app_dataset_joins (知识库关联)
  ├─ api_tokens (API 令牌)
  ├─ sites (站点)
  └─ installed_apps (已安装)

conversations (对话)
  └─ messages (消息) [一对多]
       ├─ message_feedbacks (反馈)
       ├─ message_files (文件)
       ├─ message_annotations (标注)
       ├─ message_chains (Agent 执行链)
       ├─ message_agent_thoughts (Agent 思考)
       └─ dataset_retriever_resources (检索资源)

datasets (知识库)
  ├─ documents (文档)
  │    └─ document_segments (分段)
  │         └─ child_chunks (子分段)
  ├─ dataset_process_rules (处理规则)
  ├─ dataset_queries (查询记录)
  ├─ dataset_metadatas (元数据)
  └─ dataset_collection_bindings (集合绑定)

workflows (工作流)
  └─ workflow_runs (运行记录)
       └─ workflow_node_executions (节点执行)

providers (模型提供商)
  ├─ provider_models (提供商模型)
  ├─ provider_model_settings (模型设置)
  └─ load_balancing_model_configs (负载均衡配置)
```

---

## 十、连接方式

```bash
# Docker 环境进入 PostgreSQL
docker exec -it [容器ID] /bin/bash
psql -U postgres -d dify

# 默认连接信息
DB_USERNAME=postgres
DB_PASSWORD=difyai123456
DB_HOST=db
DB_PORT=5432
DB_DATABASE=dify
```

> `dify` 主库约 77 张表，`dify_plugin` 插件库约 10 张表，合计约 87 张表。
