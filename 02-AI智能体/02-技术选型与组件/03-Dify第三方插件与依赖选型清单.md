# 03 · Dify 第三方插件与依赖包选型清单（1.5.0 ↔ 1.20.0 源码实证）

> **定位**：承接 [`02-技术选型与组件/02-2025年06月技术栈版本基线.md`](./02-技术选型与组件/02-2025年06月技术栈版本基线.md)，把 **Dify 1.5.0（选型期基线，2025-06-25）** 与 **Dify 1.20.0（较新版本 / 学习环境，2026-11-18）** 两个版本的**第三方插件 + 依赖包**完整摊开——后端 Python 依赖、前端 Node 依赖、基础设施镜像、Marketplace 插件生态四张清单，并给出 1.5.0 → 1.20.0 的依赖管理架构变化。
> **数据来源**：GitHub tag 源码文件实拉（`api/pyproject.toml`、`web/package.json`、`docker/docker-compose.yaml`、Marketplace 插件页），采集时间 **2026-12-05**。所有版本号均为源码中**实际锁定的约束**，不是文档宣传值。
> **一句话先说结论**：Dify 的依赖管理在 1.5.0 → 1.20.0 之间经历了一次**结构性重排**——向量库客户端、Trace SDK、Agent 运行时全部从核心依赖里**外置成独立插件包**，核心 `pyproject.toml` 从 ~80 个直接依赖瘦身到 ~60 个，且分了三档（Legacy / Stable / Emerging）管理。**这对"插件化、不改核心"路线的意义是：官方自己也在做依赖隔离，我们照抄这个思路即可。** *（环境口径：生产 = 1.5.0，1.20.0 = 学习环境；下表两版对比是版本演进事实，不表示生产已升级。）*

---

## 一、三十秒速查

| 维度 | Dify 1.5.0（选型期） | Dify 1.20.0（2026-11） | 变化性质 |
|---|---|---|---|
| Python | `>=3.11,<3.13` | `~=3.13.0`（仅 3.13） | 🔴 破坏性：源码安装必须 3.13 |
| Node（前端） | `>=v22.11.0` | 工具链 catalog 指向 Node 24 | 构建链换代 |
| Web 框架 | Flask + **flask-restful** | Flask + **flask-restx**（且 pin 到 git fork） | 🔴 破坏性：REST 层换库 |
| 模型调用层 | `openai` SDK 直连（openai~=1.61.0） | **litellm** 统一层（override `>=1.100.4`）；openai SDK 移入 evaluation 组 | 🔴 架构级：模型调用统一走 litellm |
| 向量库客户端 | 主依赖 + `vdb` 可选组（23 个 SDK） | **29 个 workspace 插件包**（`providers/vdb/*`），核心零向量库依赖 | 🔴 插件化 |
| Trace/可观测 | langfuse / langsmith / opik / weave 直接依赖 | **9 个 workspace 插件包**（`providers/trace/*`）+ `dify-trace-sdk` | 🔴 插件化 |
| Agent 运行时 | 无（Code 节点沙箱） | **dify-agent**（pydantic-ai + E2B/openshell 沙箱）独立包 | 🆕 新增组件 |
| Plugin Daemon 镜像 | `0.1.2-local` | `0.6.15-local` | 5 倍版本演进 |
| Sandbox 镜像 | `0.2.12` | `0.2.15` + 新增 `local_sandbox`（Agent 专用） | Agent 沙箱分离 |
| OTel | `1.27.0` / instrumentation `0.48b0` | `>=1.44.0` / `0.65b0` | 跟踪链升级 |
| Redis 客户端 | `redis[hiredis]~=6.1.0` | `redis[hiredis]>=7.4.0` | 大版本 |
| 前端框架 | Next.js **15.2.3** + webpack | Next.js **16.4.6** + **Vite Plus（vinext）**，支持 Cloudflare 部署 | 🔴 构建链换代 |
| 前端状态管理 | zustand 4 + swr | zustand **5** + nuqs + jotai-tanstack-query（swr 移除） | 换代 |
| 前端图表 | echarts 5.5.1 | echarts **6.1.0** | 大版本 |
| 前端样式 | tailwindcss **3.4** | tailwindcss **4.3**（v4 引擎） | 大版本 |

---

## 二、Python 后端依赖（`api/pyproject.toml`）

> 管理方式：两个版本都用 **uv + pyproject.toml**（1.5.0 起弃 requirements.txt）。1.5.0 用 `default-groups` 控制可选组；1.20.0 升级为 **uv workspace**（向量库/Trace 拆成独立包）。

### 2.1 Dify 1.5.0 核心运行时（主 dependencies，选型期现场）

| 类别 | 包（版本约束） |
|---|---|
| **Web 框架** | flask~=3.1.0 · flask-compress~=1.17 · flask-cors~=6.0.0 · flask-login~=0.6.3 · flask-migrate~=4.0.7 · **flask-restful~=0.3.10** · flask-sqlalchemy~=3.1.1 · werkzeug（Flask 自带） |
| **WSGI / 并发** | gunicorn~=23.0.0 · gevent~=24.11.1 · starlette==0.41.0 |
| **任务队列** | celery~=5.5.2 |
| **ORM / 数据库** | sqlalchemy~=2.0.29 · psycopg2-binary~=2.9.6 · psycogreen~=1.0.2 |
| **数据校验** | pydantic~=2.11.4 · pydantic-extra-types~=2.10.3 · pydantic-settings~=2.9.1 |
| **LLM SDK** | **openai~=1.61.0**（直连，无 litellm） · tiktoken~=0.9.0 · transformers~=4.51.0 |
| **可观测性** | opentelemetry-*（api/sdk/exporter-otlp×3/instrumentation×4/propagator-b3，**全部 ==1.27.0 / 0.48b0**） · langfuse~=2.51.3 · langsmith~=0.1.77 · opik~=1.7.25 · weave~=0.51.0 · sentry-sdk[flask]~=2.28.0 |
| **文档处理** | unstructured[docx,epub,md,ppt,pptx]~=0.16.1 · python-docx~=1.1.0 · pypdfium2==4.30.0 · openpyxl~=3.1.5 · pandas~=2.2.2 · markdown~=3.5.1 · beautifulsoup4==4.12.2 · pandoc~=2.4 · readabilipy~=0.3.0 · chardet~=5.1.0 · pycryptodome==3.19.1 |
| **HTTP / 认证** | httpx[socks]~=0.27.0 · authlib==1.3.1 · pyjwt~=2.8.0 · python-dotenv==1.0.1 · pyyaml~=6.0.1 |
| **缓存 / 存储** | redis[hiredis]~=6.1.0 · cachetools~=5.3.0 · boto3==1.35.99 |
| **中文 / 文本** | jieba==0.42.1 · json-repair>=0.41.1 · yarl~=1.18.3 · gmpy2~=2.2.1 |
| **Google 生态** | google-api-core==2.18.0 · google-api-python-client==2.90.0 · google-auth==2.29.0 · google-auth-httplib2==0.2.0 · google-cloud-aiplatform==1.49.0 · googleapis-common-protos==1.63.0 |
| **邮件 / 杂项** | sendgrid~=6.12.3 · resend~=2.9.0 · mailchimp-transactional~=1.0.50 · webvtt-py~=0.5.1 · numpy~=1.26.4 · azure-identity==1.16.1 · bs4~=0.0.1 |

**1.5.0 可选组（`default-groups = ["storage", "tools", "vdb"]`，按需安装）**

| 组 | 内容 |
|---|---|
| **storage**（对象存储） | azure-storage-blob==12.13.0 · bce-python-sdk~=0.9.23 · cos-python-sdk-v5==1.9.30 · esdk-obs-python==3.24.6.1 · google-cloud-storage==2.16.0 · opendal~=0.45.16 · oss2==2.18.5 · supabase~=2.8.1 · tos~=2.7.1 |
| **tools** | cloudscraper~=1.2.71 · nltk~=3.9.1 |
| **vdb**（向量库客户端，**选型期核心扩展面**） | chromadb==0.5.20 · qdrant-client==1.9.0 · weaviate-client~=3.24.0 · pymilvus~=2.5.0 · elasticsearch==8.14.0 · opensearch-py==2.4.0 · pgvector==0.2.5 · pgvecto-rs[sqlalchemy]~=0.2.1 · clickhouse-connect~=0.7.16 · couchbase~=4.3.0 · oracledb==3.0.0 · tablestore==6.1.0 · tidb-vector==0.0.9 · upstash-vector==0.6.0 · tcvectordb~=1.6.4 · volcengine-compat~=1.0.0 · xinference-client~=1.2.2 · mo-vector~=0.1.13 · pymochow==1.3.1 · pyobvector~=0.1.6 · alibabacloud_gpdb20160503~=3.8.0 · alibabacloud_tea_openapi~=0.3.9 |

### 2.2 Dify 1.20.0 核心运行时（主 dependencies，官方已分三档管理）

> 源码注释原文分档：**Legacy**（成熟广泛部署）/ **Stable**（生产验证，cap 在次主版本下）/ **Emerging**（新且迭代快，用兼容 pin）。

| 档位 | 包（版本约束） |
|---|---|
| **Legacy** | bleach>=6.4.0,<7 · boto3>=1.43.107,<2 · celery>=5.6.3,<6 · croniter>=6.2.2,<7 · **dify-agent**（workspace） · **dify-trace-sdk**（workspace） · flask>=3.1.3,<4 · flask-cors>=6.0.5,<7 · gevent>=26.4.0,<26.5 · **gevent-websocket==0.10.1** · gmpy2>=2.3.0,<3 · google-api-python-client>=2.201.0,<3 · gunicorn>=26.2.0,<27 · psycogreen>=1.0.2,<2 · psycopg2-binary>=2.9.12,<3 · **python-socketio>=5.13.0,<6** · redis[hiredis]>=7.4.0,<8 · sendgrid>=6.12.5,<7 · **sseclient-py>=1.8.0,<2** |
| **Stable** | aliyun-log-python-sdk==0.9.44 · azure-identity>=1.26.0,<2 · email-validator>=2.3.0,<3 · flask-compress>=1.26,<2 · flask-login==0.6.3 · flask-migrate>=4.1.0,<5 · **flask-orjson>=2.0.0,<3** · **flask-restx>=1.3.2,<2** · google-cloud-aiplatform>=2.7.0,<3 · httpx[socks]==0.28.1 · markdown-it-py>=4.0.0,<5 · opentelemetry-distro==0.65b0 · opentelemetry-exporter-otlp-proto-grpc>=1.44.0,<2 · opentelemetry-exporter-otlp-proto-http>=1.44.0,<2 · opentelemetry-instrumentation-{celery,flask,httpx,redis,sqlalchemy}==0.65b0 · opentelemetry-propagator-b3>=1.45.2,<2 · pydantic-settings>=2.16.2,<3 · readabilipy==0.3.0 · resend>=2.27.0,<3 · sentry-sdk>=2.57.0,<3 · tzdata>=2025.2 · werkzeug>=3.1.7,<4 · **zstandard==0.25.0** |
| **Emerging** | alibabacloud-dingtalk>=2.2.54,<3 · botbuilder-schema>=4.17.0,<5 · botframework-connector>=4.17.0,<5 · **fastopenapi[flask]==0.7.0** · **graphon==0.8.0**（pin 到 langgenius/graphon git 提交） · httpx-sse==0.4.3 · json-repair==0.60.1 · **lark-oapi==1.7.2** · pyjwt>=2.10.1,<3 · **slack-sdk>=3.43.0,<4** · **wechatpy>=1.8.18,<2** · yarl>=1.25.1,<2 |

**1.20.0 值得专门记一笔的依赖管理细节**

| 项 | 说明 |
|---|---|
| **override-dependencies** | `litellm>=1.100.4,<2.0.0`（统一模型调用层）· `pyarrow>=23.0.1` · `cryptography>=50.0.0` · `setuptools>=84` · `wrapt>=2.1.1`（为解开 `tos` 对 unstructured 的死锁 pin） |
| **flask-restx pin 到 git fork** | `asukaminato0721/flask-restx` rev `e44a2861b854`——官方依赖了一个未发布的 fork，为的是 0.8.0 容器类型修复（graphon#344）。**这是"依赖上游未合入的修复"的活教材** |
| **新增 KMS 组** | `azure-keyvault-keys>=4.11.2`（凭证加密的密钥管理） |
| **新增 evaluation 组** | deepeval==4.2.0 · ragas==0.3.2 · langchain 全家桶（cap `<0.4`，因 RAGAS 0.3.2 还不兼容 LangChain 1.x）· **openai==2.24.0**（openai SDK 从主依赖移到这里） |
| **uv workspace 成员** | `providers/vdb/*`（29 个向量库插件包）+ `providers/trace/*`（9 个 Trace 插件包），每个都是"空壳包"：声明自己的第三方依赖 + 注册 `dify.vector_backends` / trace entry point |

### 2.3 1.5.0 → 1.20.0 关键增删对照

| 类别 | 1.5.0 | 1.20.0 | 解读 |
|---|---|---|---|
| REST 层 | flask-restful 0.3.10 | flask-restx 1.3.2+（git fork） | 🔴 换库，所有 REST 契约测试要跟 |
| 模型调用 | openai SDK 直连（主依赖） | litellm 统一层（override）+ openai 移入 evaluation 组 | 🔴 统一模型路由/重试/计费口径；对使用者是透明的 |
| 向量库 | 23 个 SDK 打可选组 | 核心**零**向量库依赖，全走 workspace 插件 | 🔴 装哪个向量库不再污染核心环境 |
| Trace | langfuse/langsmith/opik/weave 直连 | 9 个 trace 插件包 + dify-trace-sdk | 🔴 同上 |
| 文档解析 | unstructured/transformers/pypdfium2/python-docx/pandas 全在主依赖 | 主依赖只留 readabilipy；重型解析移到 **knowledge_fs worker 服务**（独立镜像） | 解析链路进程隔离 |
| 新增 | — | dify-agent · dify-trace-sdk · gevent-websocket · python-socketio · sseclient-py · flask-orjson · bleach · croniter · zstandard · fastopenapi · graphon · IM 三件套（lark-oapi / wechatpy / slack-sdk / alibabacloud-dingtalk / botframework-connector） | Agent 运行时 + IM 渠道 + 实时通道（SSE/socket.io） |
| 移除（主依赖） | — | flask-sqlalchemy · flask-restful · sqlalchemy · pydantic · numpy · pandas · openpyxl · markdown · beautifulsoup4 · tiktoken · transformers · unstructured · gmpy2 之外的科学计算类 · mailchimp · azure-identity 仍在 | 核心瘦身，重型/可替代项外移 |

---

## 三、前端依赖（`web/package.json`）

### 3.1 Dify 1.5.0（选型期现场，Next.js 15 + webpack）

| 类别 | 关键依赖（版本） |
|---|---|
| 框架 | next **15.2.3** · react **19.0.0** · react-dom 19.0.0 |
| 状态/数据 | zustand ^4.5.2 · swr ^2.3.0 · immer ^9.0.19 · zundo ^2.1.0 · use-context-selector |
| 表单 | react-hook-form ^7.53.1 · @hookform/resolvers · @tanstack/react-form ^1.3.3 |
| 富文本 | lexical **0.30.0**（全家桶：code/link/list/react/selection/text/utils） · react-markdown 9 · react-syntax-highlighter · katex 0.16.21 · rehype-katex/remark-gfm/remark-math |
| 图表/可视化 | echarts ^5.5.1 · echarts-for-react · mermaid **11.4.1**（精确 pin） · @svgdotjs/svg.js · reactflow ^11.11.3（工作流画布） · @dagrejs/dagre（布局） · elkjs |
| UI | @headlessui/react · @heroicons/react · @remixicon/react · class-variance-authority · tailwind-merge · @tailwindcss/typography |
| 网络 | ky ^1.7.2 · @octokit/core（插件市场集成） · qrcode.react |
| 国际化 | i18next ^23.16.4 · react-i18next ^15.1.0 · @formatjs/intl-localematcher · pinyin-pro |
| 监控 | @sentry/react ^8.54.0 |
| 其他 | dompurify ^3.2.4 · dayjs · decimal.js · js-cookie · jwt-decode · uuid · zod ^3.23.8 · js-audio-recorder/recordrtc/lamejs（语音） · react-papaparse · react-pdf-highlighter · html-to-image · mitt |
| 构建工具链（dev） | typescript **4.9.5** · tailwindcss ^3.4.14 · eslint ^9.20 · storybook 8.5.0 · jest ^29.7 · sass · postcss · husky + lint-staged |
| 运行时要求 | node >=v22.11.0；包管理器 **pnpm**（`preinstall: only-allow pnpm`）；浏览器基线 iOS>=15 / Chrome>=126 |

### 3.2 Dify 1.20.0（pnpm workspace + catalog 单源版本）

> 1.20.0 前端改为 **monorepo + pnpm catalog**（所有版本集中在根 `pnpm-workspace.yaml`，web 里写 `catalog:`），并新增 **Vite Plus（vinext）构建路径**与 **Cloudflare 部署**支持（`build:cloudflare` 脚本）。

| 类别 | 关键依赖（catalog 实际版本） |
|---|---|
| 框架 | next **16.4.6** · react **19.3.1** · react-dom 19.3.1 · react-server-dom-webpack 19.3.1 |
| 状态/数据 | zustand **5.1.0** · nuqs 2.10.3 · **jotai 3.0.2** + jotai-tanstack-query + jotai-scope · @tanstack/react-query 5.107.1 · @tanstack/react-virtual · immer **11.2.10** · zundo 2.3.0（swr 已移除） |
| 富文本 | lexical **0.53.0**（全家桶） · **streamdown 2.7.1**（新 Markdown 渲染引擎）+ @streamdown/math · remark-directive 4 · katex **0.19.1** |
| 图表/可视化 | echarts **6.1.0** · echarts-for-react 3.0.6 · reactflow 11.11.4 · @pierre/highlights 0.5.1 |
| UI | @base-ui/react 1.9.0（新 UI 基座） · @heroicons/react 2.2.0 · @remixicon/react 4.9.0 · embla-carousel 全家桶 · motion 14.12.0（动画） |
| 实时 | **socket.io-client 4.8.4**（Agent/协作实时通道） |
| 国际化 | i18next **27.1.1** · react-i18next 18.0.1 · date-fns 4.4.0 + @date-fns/tz · tldts 7.4.21 |
| 监控 | @sentry/react **10.78.0**（catalog 注释：v11 要求 Sentry server >=26.4.2，为自建 Sentry 兼容留在 v10） |
| 其他 | dompurify 3.4.17 · dayjs · decimal.js 10.6.0 · uuid **14.0.3** · zod **4.6.7** · js-yaml 5.5.0 · fuse.js 7.5.0（搜索） · loro-crdt 1.17.1（**协作编辑 CRDT**） · mediabunny 1.65.2 + @mediabunny/mp3-encoder（音频） · bowser · es-toolkit 1.53.2（lodash 替代） |
| 构建工具链（dev） | typescript **6.0.2**（走 `@typescript/typescript6` npm 别名） · tailwindcss **4.3.5**（v4 引擎，@tailwindcss/vite + postcss） · vite / **vinext 1.4.5 / vite-plus 1.7.0**（`@voidzero-dev/vite-plus-core 8.3.8000`） · vitest **5.1.0**（替换 jest，含 browser-playwright） · storybook **10.6.7** · eslint **10.14.0** · playwright 1.65.0 · @tsslint/cli 3.1.4（TypeScript 语义 lint） |
| 运行时要求 | catalog `@types/node 24.19.2`（工具链按 Node 24 构建）；浏览器基线 chrome 111 / firefox 128 / safari 16.4 |

### 3.3 前端关键变化解读

1. **构建链换代**：webpack/Next 传统构建 → Vite Plus（vinext），并支持打包成 Cloudflare Worker 部署——**私有化部署方无感，但自建前端二开的人要换构建心智**。
2. **状态管理去 swr 化**：swr → nuqs（URL 状态）+ jotai-tanstack-query，与 1.14 的协作编辑（loro-crdt）配套。
3. **版本纪律更狠**：catalog 模式 + `trustPolicy: no-downgrade` + `minimumReleaseAge`——**升级即锁死，不存在"悄悄漂"**。1.5.0 的 `^` 范围约束 vs 1.20.0 的精确 catalog，是依赖治理成熟度的直接对比。

---

## 四、基础设施镜像（`docker/docker-compose.yaml`）

### 4.1 核心服务对照

| 服务 | 1.5.0 | 1.20.0 | 变化 |
|---|---|---|---|
| api / worker / web | dify-api 1.5.0 / dify-web 1.5.0 | 同 1.20.0 | — |
| **agent_backend** | — | **langgenius/dify-agent-backend 1.20.0** | 🆕 Agent 运行时独立服务 |
| **local_sandbox** | — | **langgenius/dify-agent-local-sandbox 1.20.0** | 🆕 Agent 本地沙箱（与 Code 沙箱分离） |
| sandbox（Code 节点） | dify-sandbox **0.2.12** | dify-sandbox **0.2.15** | 仍独立，Agent 沙箱另立 |
| plugin_daemon | **0.1.2-local** | **0.6.15-local** | 🔴 插件体系 5 倍演进 |
| db | postgres **15-alpine** | postgres 15-alpine + **mysql 8.0**（db_mysql 可选） | MySQL 支持 |
| redis | redis **6-alpine** | redis 6-alpine | 不变 |
| ssrf_proxy | ubuntu/squid | ubuntu/squid + **agent_ssrf_proxy**（Agent 出网管控） | 🆕 |
| nginx / certbot | latest | latest | 官方也懒得锁，建议自锁 |

### 4.2 向量库镜像对照（选型期最该看的一张表）

| 向量库 | 1.5.0 镜像 | 1.20.0 镜像 | 选型期结论的印证 |
|---|---|---|---|
| Weaviate | semitechnologies/weaviate **1.19.0** | cr.weaviate.io/... **1.39.13** | 官方默认仍在，但版本演进快 |
| Qdrant | langgenius/qdrant **v1.7.3** | langgenius/qdrant **v1.8.3** | 官方维护的镜像 |
| Milvus | milvusdb/milvus **v2.5.0-beta**（+etcd v3.5.5 +minio） | milvusdb/milvus **v2.6.3** | beta → 正式版 |
| Chroma | chroma **0.5.20** | chroma **0.5.20** | 唯一两版都没动的 |
| PGVector | pgvector/pgvector pg16 | 同 | 不变 |
| Elasticsearch | 8.14.3（+kibana） | 8.14.3 | 不变 |
| OpenSearch / OpenGauss / MyScale / MatrixOne / OceanBase | 同 1.5.0 | 同（+seekdb、iris 2025.3 新增） | 长尾扩容 |

### 4.3 1.20.0 新增的 KnowledgeFS 服务群

> Knowledge Pipeline（1.9 引入）在 1.20.0 已成独立服务群：`knowledge_fs`（dify-knowledge-fs-api）+ 5 个 worker（document/source/research/maintenance/dispatch，复用 dify-api 镜像）+ unstructured-api（按 digest pin）。**解析链路从"API 进程内"变成"独立服务编排"**——这是文档解析依赖（unstructured 等）能被移出主依赖的技术前提。

---

## 五、插件生态（Dify Marketplace）

### 5.1 插件机制：依赖隔离是官方架构的一部分

- 每个插件自带 `pyproject.toml`，**Plugin Daemon 在安装时为每个插件建独立 venv**（GPUStack 插件页原文："Run the plugin contract tests from this directory after `uv sync --frozen`"）。
- 含义：**插件爱用什么依赖就用什么，不污染核心环境；插件升级/卸载 = venv 重建，核心零影响**。这正是本项目 §8.5"插件化、不改核心"路线的官方同款实现。
- 1.20.0 把这一机制从"插件层"下沉到"核心内部"：向量库/Trace 变成 workspace 插件包（`providers/*`），**核心和插件的边界进一步模糊化**。

### 5.2 模型供应商插件（官方 langgenius，Marketplace 装机量 Top）

| 插件 | 定位 | 与本项目的关系 |
|---|---|---|
| **GPUStack**（langgenius/gpustack） | GPU 集群管理器接入：LLM / embedding / rerank / STT / TTS；**当前 0.0.23**（2026-11 更新） | ✅ 本项目模型接入主通道（选型期 0.0.8 → 0.0.23，版本线见基线文档 §3.3） |
| Ollama | 本地单机模型 | 单机推理通道 |
| OpenAI-API-compatible | **OpenAI 兼容端点万能胶**（LM Studio / llama.cpp / vLLM / GPUStack 均可） | ✅ 模型中立路线的兜底通道 |
| OpenAI / Azure OpenAI / Anthropic / Gemini / Bedrock | 官方云模型 | — |
| DeepSeek（装机 2.6M，Top1）/ Tongyi（2.2M）/ Volcengine Ark（1.6M）/ Hunyuan（1.1M）/ SiliconFlow | 国产与聚合平台 | 国产模型接入参考 |
| xAI / Moonshot / Zhipu GLM / Baichuan / Ant Ling 等 | 长尾 | — |

### 5.3 工具插件（官方 langgenius 精选）

| 类别 | 插件（装机量） |
|---|---|
| **文档解析** | **MinerU**（235K，工具插件，当前 **0.7.0**：支持自托管 MinerU 1.x–4.x，自动探测版本走 Tasks API）· Markdown Exporter（194K）· PDF Process（76K）· Excel Tools（44K）· DOC（40K）· PaddleOCR（49K，官方） |
| **搜索/抓取** | Tavily（553K）· Jina AI（279K）· Firecrawl（219K）· Google（255K）· Wikipedia（186K）· Regex（233K）· JSON Process（518K）· Base64 · AgentQL |
| **数据库** | Database Query（169K）· Vanna.AI（42K，官方） |
| **图表/可视化** | ECharts Chart Generator（155K，官方）· AntV Visualization Chart（38K）· Mind Map Generator（23K） |
| **图像生成** | Stable Diffusion（59K，本地部署）· Azure DALL-E · Stability · SiliconFlow 图像 |
| **官方杂项** | GitHub（206K）· YahooFinance（181K）· Open weather query（144K）· Perplexity（46K）· YouTube（68K） |
| **Agent/MCP** | Dify Agent Strategies（官方策略集合，989K）· MCP SSE / StreamableHTTP · MCP Agent Strategy · Dialogue Agent |

### 5.4 扩展 / 渠道类插件

| 插件 | 说明 |
|---|---|
| OpenAI Compatible Dify App（51K，官方） | 把 Dify 应用 API 暴露成 OpenAI 兼容 API——**给上游 Agent/中台消费 Dify 的官方通道** |
| MCP server（53K） | 把 Dify 工作流反向暴露为 MCP server（双向 MCP，1.6.0 起） |
| IM 渠道（核心内置 + 插件） | 1.20.0 核心新增 lark-oapi / wechatpy / slack-sdk / alibabacloud-dingtalk / botframework-connector——**飞书/企微/钉钉/Slack 渠道从插件收编回核心**（Emerging 档） |

### 5.5 本项目相关插件版本线（选型期 → 现状）

| 插件 | 2025.06（选型期，生产 1.5.0） | 2026.12（学习环境，1.20.0） | 备注 |
|---|---|---|---|
| GPUStack Provider | **0.0.8** | **0.0.23** | 2025-01-09 上架（0.0.1）；0.0.18 起 embedding/rerank 支持视觉输入；0.0.19 起 LLM 超时可按模型配置 |
| MinerU 工具插件 | —（2.0.x 时代插件未成型） | **0.7.0** | 插件随 MinerU 4.x 适配：自动探测 `/v1` 版本，兼容 1.x–4.x 自托管；`FILES_URL` 配置是官方 FAQ 头号坑 |
| Plugin Daemon | 0.1.2-local | 0.6.15-local | 插件运行时大版本 |

---

## 六、选型结论（对项目的意义）

1. **必锁核心（1.5.0 选型期）**：Flask 栈（flask/flask-migrate/flask-sqlalchemy/flask-restful）+ Celery + SQLAlchemy + psycopg2 + Redis + gunicorn/gevent + OTel 1.27 + openai SDK。这层是运行时骨架，升级面 = 官方大版本，纪律是"跟 release note 走"。
2. **可选组按需装**：`storage`（对象存储 SDK，9 个云厂商 SDK 全打进一个组——**私有化项目实际只装 opendal/oss2/s3 需要的子集**）、`vdb`（23 个向量库 SDK——**实际只装选定的 1–2 个**，其余是包袱）、`tools`（cloudscraper/nltk，几乎可忽略）。
3. **插件依赖天然隔离**：模型供应商/工具插件全部跑在 Plugin Daemon 的独立 venv 里（1.5.0 的 daemon 0.1.2 已如此）——**本项目"模型接入走 GPUStack 插件、确定性规则走外部 HTTP"的路线，在依赖层面就是安全的**：插件崩了换插件，核心不动。
4. **1.20.0 的演进验证了选型期判断**：向量库客户端插件化（1.5.0 的 `vdb` 组 → 1.20.0 的 29 个 workspace 包）、Trace 插件化、文档解析外置成 KnowledgeFS 服务群——**官方把"核心瘦身、扩展外置"做成了架构主旋律**，与本项目 §8.5 的路线完全同构。
5. **升级面预警（1.5.0 → 1.20.0 之间）**：Python 3.11–3.12 → 仅 3.13（1.18 起破坏性）；flask-restful → flask-restx；openai SDK 直连 → litellm 统一层；前端 webpack → Vite Plus；Node 22 → 24。**任何"当时选型 → 现在演进"的讲述，这两处 breaking change 必须主动交代**——尤其是 Python 3.13：镜像、插件 venv、插件 daemon 三层都要跟。

---

## 七、DSL 版本体系（工作流 YAML 的"方言"演进）

> ⚠️ **先分清两套编号**：**Dify 应用版本**（1.5.0 / 1.20.0，产品发版号）与 **DSL 版本**（0.1.0 → 0.7.0，工作流 YAML 的格式版本号）是**两套独立体系**。DSL 版本跟 Dify 版本大体同步演进，但**不能互相推导**——必须看源码常量。
>
> ⚠️ **再分清一个概念**：DSL（Domain Specific Language，领域专用语言）是通用术语（SQL/正则/Terraform HCL 都算），但 **Dify 的工作流 DSL 是私有格式**——`kind: app` + 0.x 版本号 + graph nodes/edges 这套 schema 是 Dify 自定义的，与 Coze DSL、n8n JSON 工作流互不兼容。社区逆向工具（version-deltas.md 等）的存在说明格式开放可读，但**不是行业标准**。跨平台的标准是 MCP 与 OpenAPI。工作流 DSL 导出 = 事实上的平台锁定——这也是确定性规则外置中台的隐藏收益（迁平台时中台逻辑不陪葬）。

### 7.1 当前 DSL 版本（源码常量实证）

| Dify 版本 | DSL 版本 | 常量位置 |
|---|---|---|
| **1.5.0（选型期基线）** | **`CURRENT_DSL_VERSION = "0.3.0"`** | `api/services/app_dsl_service.py`（内联常量） |
| **1.20.0（学习环境版）** | **`CURRENT_APP_DSL_VERSION = "0.7.0"`** | `api/constants/dsl_version.py`（独立常量文件） |

### 7.2 DSL 版本全谱系（0.1.0 → 0.7.0）

| DSL 版本 | 对应 Dify 版本 | 新增节点 | 新增字段 / 结构变化 |
|---|---|---|---|
| **0.1.0**（初始版） | ~v0.12 时代 | start · end · answer · llm · code · if-else · http-request · template-transform · knowledge-retrieval · tool · parameter-extractor · question-classifier · variable-aggregator · document-extractor | 无 `dependencies` 字段；provider 非三段式 |
| **0.1.1~0.1.5** | v0.13.x~v0.14.x | — | **结构性变化**：`dependencies` 从 graph 中提出为独立字段；新增 `conversation_variables`（会话变量）、`environment_variables`（环境变量） |
| **0.2.0** 🔴 | **v1.0.0**（2025-02-28，插件化元年） | iteration · iteration-start（自动生成） | 顶层 `dependencies`（插件依赖清单）；LLM/HTTP/Code/Tool 节点新增 `retry_config` |
| **0.3.0** 🔴 | **v1.1.0~v1.2.x** ← **选型期（1.5.0）所在档** | **agent**（带工具调用能力的 Agent 节点） | **provider 格式改为三段式** `langgenius/<org>/<plugin>`（如 `langgenius/openai/openai`） |
| **0.4.0** | v1.3.0~v1.5.x | **loop** · loop-start · loop-end（带退出条件的循环） | 多节点通用：`error_strategy`（错误处理策略）、`default_value`（默认值） |
| **0.5.0** | v1.6.0~v1.9.x | knowledge-index（知识库索引）· datasource · datasource-empty | Knowledge Pipeline（1.9）落地的前置 |
| **0.6.0** | v1.10.0+ | **human-input**（HITL 暂停等人工输入）· trigger-schedule · trigger-webhook · trigger-plugin | iteration：`is_parallel` / `parallel_nums`；LLM：`reasoning_format` / `structured_output`；`features.file_upload` 扩展子字段（allowed_file_types 等） |
| **0.7.0** 🔴 | **v1.16 时代（2026-07，Agent 化）** ← **1.20.0（学习环境版）** | **agent 模式**（App mode 新增 `agent`）；前端 agent-v2 在运行 DSL 中写作 `data.type: agent, data.version: "2"` | assigner v2（新变量赋值节点，与旧 variable-assigner v1 **不是同一节点**）；Agent App 需要额外 package 结构 |

### 7.3 版本兼容性判断逻辑（源码实证，`api/services/dsl_version.py`）

导入时按 `packaging.version` 语义版本比较：

| 导入的 DSL 版本 vs 当前版本 | 返回状态 | 含义 |
|---|---|---|
| 导入版本 **>** 当前版本 | `PENDING` | 比当前系统新，需用户确认（不会自动导入） |
| 导入版本 **major <** 当前 major | `PENDING` | 老主版本，需用户确认（老 DSL 导入走确认流） |
| 导入版本 **minor <** 当前 minor | `COMPLETED_WITH_WARNINGS` | 老次版本，警告后直接导入 |
| 其余（micro 差异或相等） | `COMPLETED` | 直接导入 |
| 版本字符串非法 | `FAILED` | 解析失败 |

配套机制：
- YAML 缺 `version` 字段时默认按 **`0.1.0`** 处理；
- `PENDING` 状态把导入数据暂存 Redis（**10 分钟过期**），用户须调 `confirm_import()` 确认后才真正创建/更新应用——**无人值守脚本里遇到 PENDING 会被拒绝**；
- **版本 ≤ 0.1.5 的老 DSL**：依赖不从顶层 `dependencies` 读，而是自动从 workflow graph / model_config 里提取（老格式没有独立依赖清单）。

### 7.4 应用包 format v1 / v2（与 DSL 版本正交的另一层）

DSL 版本管 YAML 内容结构；**应用包（.ifpkg）format** 管打包传输格式，1.19.0 起两套规则并存：

| 项 | format v1 | format v2（1.19.0 起全部导出统一使用） |
|---|---|---|
| Workflow Tool 依赖 | 不携带 | **携带**：被调用 Workflow Tool 背后的工作流按绑定版本打包，含传递依赖（默认上限 20 个，`APP_PACKAGE_MAX_WORKFLOW_TOOLS` 可配） |
| 导入行为 | 仍受支持 | 目标工作区已有工具则复用；缺失工具自动重建、发布、注册并重映射引用；导入失败清理半成品应用 |
| 显式 YAML 导出 | — | 保留，但**不携带工具依赖**——完整迁移带工具的应用必须用 .ifpkg 包 |
| 兼容性 | 旧导入器可读 | **目标端 importer 必须先升级**，早期"严格 v2 规则"的构建会拒收新包 |
| roster-Agent | — | 用独立包格式，不受 v2 规则影响 |

### 7.5 对本项目的意义

1. **选型期（2025.06）的 DSL 是 0.3.0**：当时工作流里能用 agent 节点、iteration、三段式 provider，但**没有 loop（0.4.0）、没有 HITL（0.6.0）、没有 trigger（0.6.0）**——18 步 Chatflow 里"人工复核闸门"当时只能靠外部 HTTP 服务实现，1.13 的 HITL 节点（DSL 0.6.0 时代）是后来才有的原生选项。
2. **DSL 版本与 Dify 版本同步演进但不同步编号**：讲"当时"用 0.3.0，讲"现在"用 0.7.0，别拿 Dify 版本号去推 DSL 版本。
3. **Git 化 DSL 的版本纪律**：导出 DSL 落 Git 时**必须保留 `version:` 字段**——它是导入兼容性判断的唯一依据；跨实例迁移前先比对双方 `CURRENT_*_DSL_VERSION` 常量。
4. **PENDING 确认流是运维坑**：跨大版本导入老 DSL 会进 PENDING（Redis 10 分钟过期），批处理/CI 脚本里遇到要有人工确认环节，不能假设"导入即成功"。

---

## 八、依据指针（可复核）

| 结论 | 核验入口 |
|---|---|
| 1.5.0 Python 依赖 | `https://raw.githubusercontent.com/langgenius/dify/1.5.0/api/pyproject.toml`（[project].dependencies + storage/tools/vdb 组） |
| 1.20.0 Python 依赖 | `https://raw.githubusercontent.com/langgenius/dify/1.20.0/api/pyproject.toml`（三档 + override-dependencies + uv workspace members） |
| dify-agent 依赖 | `https://raw.githubusercontent.com/langgenius/dify/1.20.0/dify-agent/pyproject.toml`（pydantic-ai-slim 2.53.0 / e2b / openshell / fastapi） |
| 前端依赖（1.5.0） | `https://raw.githubusercontent.com/langgenius/dify/1.5.0/web/package.json` |
| 前端依赖（1.20.0） | `https://raw.githubusercontent.com/langgenius/dify/1.20.0/web/package.json` + 根 `pnpm-workspace.yaml`（catalog 实际版本） |
| 基础设施镜像（1.5.0） | `https://raw.githubusercontent.com/langgenius/dify/1.5.0/docker/docker-compose.yaml` |
| 基础设施镜像（1.20.0） | `https://raw.githubusercontent.com/langgenius/dify/1.20.0/docker/docker-compose.yaml` |
| GPUStack 插件 | `https://marketplace.dify.ai/plugin/langgenius/gpustack`（0.0.23，0.0.18/0.0.19 变更说明） |
| MinerU 插件 | `https://marketplace.dify.ai/plugin/langgenius/mineru`（0.7.0，MinerU 4.x Tasks API 适配） |
| Marketplace 全量 | `https://marketplace.dify.ai/`（分类：Models / Tools / Data Source / Agent Strategy / Triggers / Extensions） |
| **DSL 版本常量（1.5.0）** | `https://raw.githubusercontent.com/langgenius/dify/1.5.0/api/services/app_dsl_service.py`（`CURRENT_DSL_VERSION = "0.3.0"` 内联常量 + `_check_version_compatibility` 逻辑） |
| **DSL 版本常量（1.20.0）** | `https://raw.githubusercontent.com/langgenius/dify/1.20.0/api/constants/dsl_version.py`（`CURRENT_APP_DSL_VERSION = "0.7.0"`）+ `api/services/dsl_version.py`（`check_version_compatibility`） |
| DSL 版本增量日志（0.1.0→0.6.0 节点/字段级差异） | `https://github.com/jspi-fu/Aeson-skills/blob/master/Skills/dify-workflow/references/version-deltas.md`（社区维护，与源码常量互证） |
| DSL 0.7.0 基线（1.16.1 实证） | `https://github.com/God391/Dify-MCP/blob/main/skills/dify-workflow-dsl/references/dsl-0.7-baseline.md`（顶层结构 / 容器节点 / 校验边界） |
| 应用包 format v2（1.19.0） | Dify 1.19.0 release notes（#44592 / #45353）：`.ifpkg` 携带 Workflow Tool 依赖、v1 导入仍支持、显式 YAML 不带工具依赖 |

---

*最后更新：2026-12-05。采集自 Dify GitHub tag 源码（1.5.0 / 1.20.0）与 Marketplace 实拉；版本号均为源码锁定值，未采用文档宣传值。与 `02-技术选型与组件/02-2025年06月技术栈版本基线.md` 配套：那份记"版本时间线"，这份记"依赖全景与选型结论"。*
