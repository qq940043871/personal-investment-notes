# Spring Cloud 组件 ⇄ 本系统架构 · 映射对照

> **用途**：Spring Cloud 是牧原岗位的明确缺口（JD 写"非常了解"）。本文不教你从零搭框架，而是把**你已经做过的事翻译成 Spring Cloud 的术语**——你已经实现了 70% 的能力，缺的是名字、机制细节和框架边界。
>
> **口径纪律**：只做概念对照，不新增项目事实。事实来源：`01-个人简历/00-完整简历-招聘精修版.md`（网关层 / 架构段）、`02-现货贸易/02-技术/01-总览/04-技术选型决策手册.md` §1、`02-现货贸易/02-技术/03-网关/01-midservice网关职责与治理设计.md`、`00-面试计划/00-AI面试复盘/01-网关十道关·性能损耗与系统安全的平衡.md`、`02-现货贸易/01-业务/06-微服务清单与九大业务域.md`。
>
> **等价度标记**：✅ 有等价能力（自研或换实现）｜🔶 能力有但机制不同 / 覆盖窄｜❌ 无对应｜「设计态」= 文档里的目标方案，未落地。

---

## 0. 先建立一张地图：Spring Cloud 到底在解决什么

Spring Cloud 不是"一个框架"，它是**一组分布式系统标准问题的参考答案集合**。所有组件都在回答同一个问题的不同侧面：**服务拆成多个进程后，怎么找到彼此、怎么调用、怎么不被打死、怎么改配置、怎么排障。**

七件套（你现有 `03-技术真题/01-八股文与深度整理/02-Java深度八股文.md` Q73 的口诀）：

```
注册 → 配置 → 网关 → 负载 → 熔断 → 链路 → 调用
```

**版本脉络（面试常问"你用的哪个版本"）**：

| 阶段 | 特征 | 现状 |
|---|---|---|
| Netflix 时代（2015–2019） | Eureka + Ribbon + Hystrix + Zuul 1 | Ribbon / Hystrix / Zuul 1 在 2020 版起**已移出** Spring Cloud |
| Alibaba 时代（2019–） | Nacos + Sentinel + Dubbo/OpenFeign | 国内主流，一套解决注册+配置+熔断 |
| 当前（2022–） | Sleuth 停更 → **Micrometer Tracing**；Gateway 仍是 WebFlux | 官方推荐 LoadBalancer / Resilience4j / Micrometer |

> 一句话记法：**老的别背（Ribbon/Hystrix/Zuul），新的记三个（Nacos、Sentinel、Micrometer Tracing）。**

---

## 1. 总览映射表（核心表，背这张）

| # | Spring Cloud 能力 | 代表组件 | 它解决的痛点 | 本系统对应物 | 等价度 |
|:--:|---|---|---|---|:--:|
| 1 | 服务注册与发现 | Nacos Discovery / Eureka / Consul | 实例 IP 变了，调用方怎么知道 | **无注册中心**：Hessian 目标地址静态配置，按后端维护连接池 | ❌ |
| 2 | 客户端负载均衡 | Spring Cloud LoadBalancer（原 Ribbon） | 多实例选哪个、挂了一个怎么办 | 无：连接池直连固定地址，扩容靠改配置 | ❌ |
| 3 | 声明式服务调用 | OpenFeign | 手写 HTTP 客户端、拼 URL、解包 | **Hessian over HTTP**（二进制序列化 RPC）+ **DS 命令号路由** | 🔶 |
| 4 | API 网关 | Spring Cloud Gateway | 统一入口、路由、过滤、鉴权 | **midservice 十道关** + 统一开放网关 + 外联网关 + 视频网关 | ✅ 更强 |
| 5 | 配置中心 | Nacos Config / Spring Cloud Config | 改个开关要发版重启 | `api.json` 外置目录**启动加载**；DB 配置化（客户→套餐→能力集→参数） | 🔶 |
| 6 | 限流 | Sentinel / Gateway `RequestRateLimiter` | 保护后端不被打穿 | 网关**分级限流**（租户三档配额）+ 慢接口限流 | ✅ 简化版 |
| 7 | 熔断降级 | Sentinel / Resilience4j（原 Hystrix） | 下游挂了别把上游拖死 | 简化/人工版：熔断转运营 + 人工重试 | 🔶 弱 |
| 8 | 隔离（舱壁） | 线程池隔离 / 信号量隔离 | 慢接口占满线程池 | 现状 Tomcat 共享线程池；慢协议独立线程池是**设计态** | ❌ |
| 9 | 消息驱动 | Spring Cloud Stream（Binder） | 换 MQ 不改业务代码 | **Kafka 原生 API** + outbox + 消费幂等 | 🔶 能力更强，无抽象层 |
| 10 | 配置总线 | Spring Cloud Bus | 一次广播刷新所有实例 | 无（配合 5 的短板） | ❌ |
| 11 | 链路追踪 | Sleuth + Zipkin / Micrometer Tracing | 一次请求跨了 5 个服务，慢在哪 | **traceId 跨 C/Java 透传** + midmon 多实例看板 | 🔶 无标准调用链 |
| 12 | 分布式事务 | Seata（AT / TCC / Saga） | 跨服务写一致 | **Saga + 状态机 + 事件溯源 + outbox + 对账兜底** | ✅ 不同路线 |
| 13 | 安全认证 | Spring Security / OAuth2 | 认证、授权、令牌 | 自研鉴权 + AppKey 签名 + 时间戳防重放 + 等保拦截 + 功能授权码 | ✅ 自研 |
| 14 | 契约测试 | Spring Cloud Contract | 服务端改了接口，消费方崩了 | **契约注册表一处定义、四处生效** + OpenAPI + 沙箱 | ✅ 治理更强，测试弱 |
| 15 | 灰度发布 | Nacos 权重 / Gateway 路由 | 新版本小流量验证 | 规则配置中心灰度与版本（**设计态**）+ 套餐/能力集分流 | 🔶 |
| 16 | Sidecar / 服务网格 | （非 Spring Cloud，Istio/Envoy） | 异构语言、协议转换 | **DS 数据中心**：命令号路由、协议转换、连接池管理 | 类比 |

**一句话结论**：你的架构在**网关、契约、事务、安全**四项上比标准 Spring Cloud 更重；在**注册发现、负载均衡、配置热更新、熔断隔离**四项上是缺口。这正是"为什么不上全家桶"的完整答案。

---

## 2. 逐组件对照（每组：框架怎么做 → 你怎么做 → 差异点）

### 2.1 注册与发现

**Spring Cloud 怎么做**
- 服务启动向注册中心注册 `{服务名: [ip:port, ...]}`，定期心跳续约；调用方按**服务名**拉实例列表，本地缓存。
- **Nacos**：临时实例走 Distro（AP），持久实例走 Raft（CP）；心跳 5s，15s 标不健康，30s 剔除；有保护阈值（健康实例比例过低时不摘除，防止雪崩）。
- **Eureka**：纯 AP；30s 续约、90s 剔除；15 分钟内续约率 <85% 触发**自我保护**（不剔除任何实例，宁可调用到挂的也不清空注册表）。

**你怎么做**
- **没有注册中心**。midservice 直连 **21 个后端业务系统**，目标地址静态配置，每个后端一个连接池（`maxCon` 50~200）。
- DS 数据中心确实有"服务发现与路由"，但那是**按命令号路由到处理单元**，不是按服务名 + 实例列表做负载均衡——**同名不同物，别说混**。

**差异与话术**
> "我们没上注册中心，是静态地址 + 连接池直连。代价是扩容要改配置、实例挂了没有自动摘除；收益是链路短、没有注册中心这个单点，而且 C 侧根本接不了 Nacos 客户端。如果纯 Java 且实例频繁伸缩，Nacos 是必须补的一课。"

### 2.2 服务调用与负载均衡

**Spring Cloud 怎么做**
- **OpenFeign**：`@FeignClient(name="fund-service")` 声明接口 → 启动时生成动态代理 → 调 `http://fund-service/xxx` → LoadBalancer 把服务名解析成实例 → 走 HTTP 客户端。
- **LoadBalancer**：客户端负载均衡，默认轮询，可换随机/权重；实例列表有本地缓存（默认 35s），不每次调用都问注册中心。
- 关键点：**服务名寻址 + 客户端选实例 + 失败可重试**，这套组合叫"软负载"。

**你怎么做**
- **Hessian over HTTP**：二进制序列化 RPC，接口以 Java 接口形式暴露，调用方拿代理直接调方法——**形态上最像 OpenFeign**。
- 但走的是**固定地址 + 连接池**，没有服务名寻址，没有客户端选实例；同步阻塞，`http.maxConnections` 默认只有 5（你们踩过，调到 200）。
- 另一条通道是**私有 TCP 帧**（32B 定长头 + TLV），对 C 侧——这条 OpenFeign 完全覆盖不了。

**差异与话术**
> "我们用的是 Hessian，声明式调用这一点跟 Feign 同源，但 Feign 底下有 LoadBalancer 做服务名寻址，我们是直连。选 Hessian 是因为 C 侧只认二进制协议，Feign 的 JSON 文本协议在撮合链路上不合适。"

### 2.3 网关（你们最强的一块）

**Spring Cloud 怎么做**
- **Spring Cloud Gateway**：基于 **WebFlux + Reactor Netty**（不是 Servlet），核心模型 `Route = Predicate（断言）+ Filter（过滤器）`。
- 常见能力：`Path/Header/Method` 断言、`StripPrefix`、`RequestRateLimiter`（Redis 令牌桶）、`CircuitBreaker`、全局过滤器做鉴权。
- **重要边界**：Gateway 是响应式栈，**不能和 Spring MVC 应用混在同一个进程**，必须独立部署；且它是"框架级网关"，不懂业务语义。

**你怎么做**
- **midservice 十道关**，按"拒绝要早、要便宜"排序：协议号校验 → 鉴权 → 入参白名单 → 压力参数强制校验（分页默认 100、跨度 31 天、批量 200）→ 分级限流 → 输出白名单两级脱敏，另设等保拦截。
- **契约注册表一处定义、四处生效**：校验 / 文档 / 监控 / 限流脱敏同一数据源（`api.json`）。
- 三个外围网关分工：统一开放网关（应用注册制、签名、时间戳防重放、OpenAPI、沙箱）、外联网关（报文模板、编解码、适配器、超时重试幂等）、视频网关（RTSP/RTMP 一路拉流多路分发）。

**差异与话术**
> "Gateway 是框架级网关，我们做的是业务级接入层——压力参数红线、协议号契约、等保拦截，这些通用网关没有语义，只能自研。但我清楚 Gateway 的 Route/Filter 模型，如果只是路由 + 鉴权 + 限流，它比自研划算得多。"

### 2.4 配置中心

**Spring Cloud 怎么做**
- **Nacos Config**：配置放 Nacos，客户端启动拉取一份**本地快照**；之后靠**长轮询**（请求挂起约 30s，服务端有变更立即返回）感知变化；`@RefreshScope` 的 Bean 下次访问时重建，实现不重启生效。
- **Spring Cloud Config**：Server 接 Git，客户端启动拉取；刷新靠 `/actuator/refresh`，批量靠 **Bus**（MQ 广播）通知所有实例。
- 核心价值不是"配置外置"，是**变更不需要发版 + 多环境/多租户覆盖 + 灰度**。

**你怎么做**
- `api.json` 走外置目录覆盖，**启动加载，不热更新**，改配置要重启——这是文档里明确写的短板。
- 业务配置化做得很重（客户→套餐→能力集→参数、交收模板、付款/保证金规则），但那是**业务规则配置**，不是**运行时配置中心**。

**差异与话术**
> "我们有配置化，但没有配置中心。业务规则能配是因为建模时抽出来了，运行时参数还是启动加载。这块要补就是 Nacos Config + Watcher。另外别把契约注册表当配置中心——契约是接口语义的单一事实源，配置中心管的是运行时参数和开关，混为一谈是概念错误。"

### 2.5 限流、熔断、降级、隔离（四件套别混）

**Spring Cloud 怎么做**
- **限流**：控制**入口速率**。Sentinel 支持直接/关联/链路三种流控，滑动窗口统计（LeapArray）；Gateway 的 `RequestRateLimiter` 是 Redis 令牌桶。
- **熔断**：下游持续失败时**快速失败**。三态：`CLOSED`（正常）→ 失败率/慢调用比例超阈值 → `OPEN`（直接拒绝）→ 熔断时长到 → `HALF_OPEN`（放一个探测请求）→ 成功回 `CLOSED`，失败回 `OPEN`。
- **降级**：熔断/限流触发后返回**兜底结果**（默认值、缓存、友好提示）。
- **隔离**：给不同依赖分配独立线程池/信号量，一个慢依赖不占满全部资源——**这是"舱壁模式"**。

**你怎么做**
- 限流：网关分级限流（三类租户配额差异极大）+ 慢接口限流，✅ 有。
- 熔断：简化/人工版，熔断后转运营 + 人工重试，🔶 弱，没有标准三态机。
- 隔离：Tomcat 共享线程池，**慢协议独立线程池是设计态**，❌。

**差异与话术**
> "限流我们做得很实，按租户分级；熔断是弱项，只有简化版，靠运营兜底；隔离受限于 Servlet 模型，慢接口会占共享线程池——这三块是自研网关的已知代价。"

### 2.6 消息驱动

**Spring Cloud 怎么做**
- **Spring Cloud Stream**：用 Binder 抽象屏蔽 MQ 差异（Kafka Binder / Rabbit Binder），业务只写 `Function`/`Supplier`/`Consumer`，换 MQ 不改代码。
- **Spring Cloud Bus**：基于 Stream，把配置变更事件广播到所有实例——它是"配置中心的配套件"。

**你怎么做**
- 直接用 **Kafka 原生 API**，可靠性靠自己那套：**outbox 本地消息表 + 批次号一条 UPDATE 原子认领 + 阶梯重试 1s/2s/4s + 消费幂等 + 定时对账**。
- 这套比 Stream 更底层，也更可控——Stream 只解决编程模型，不解决"发出去一定不丢"。

**差异与话术**
> "Stream 是编程模型抽象，我们没这层，但可靠性做得更深：本地消息表保证事务与消息同源，批次认领防重复派发，消费端幂等 + 对账兜底。换 MQ 的话我们要改代码，但我们的 MQ 也不会换。"

### 2.7 链路追踪与可观测

**Spring Cloud 怎么做**
- **Sleuth**：给每次请求生成 `traceId`（全链路唯一）和 `spanId`（单段），注入日志 MDC 和 HTTP Header 往下传；**已停更**，现在用 **Micrometer Tracing + OpenTelemetry**。
- 采集端 Zipkin / SkyWalking，看调用链火焰图、每跳耗时、异常点。
- 前提是**所有跨进程调用都埋点**，包括 MQ、DB、HTTP 客户端。

**你怎么做**
- **traceId 跨 C/Java 异构透传**（32B 定长头里带），这个是硬活，很多团队做不到。
- **midmon** 多实例可观测 + 自研看板（撮合链路、连接池、慢查询）。
- 但没有标准调用链采样与火焰图，🔶。

**差异与话术**
> "traceId 我们打通了 C 和 Java，这是异构系统里最难的一段；缺的是标准链路采集，现在靠 midmon 看板拼。补的话上 SkyWalking agent，traceId 现成的能直接接。"

### 2.8 分布式事务

**Spring Cloud 怎么做**
- **Seata**：TC（协调者）/ TM（发起方）/ RM（参与方）。**AT 模式**最省事——自动生成 `undo_log` 反向 SQL + 全局锁，业务无侵入；**TCC** 要手写 Try/Confirm/Cancel，侵入大但可控；**Saga** 适合长事务，正向 + 反向补偿。
- 边界：Seata AT 对**长事务不友好**（全局锁持有时间长），跨天/跨月的业务不能用它。

**你怎么做**
- **Saga + 状态机 + 事件溯源 + outbox + 定时对账**，支撑跨 1–3 个月的交易长事务。
- 这个选择是对的：1–3 个月的履约周期，任何"全局锁"方案都会死。

**差异与话术**
> "Seata 适合秒级短事务，我们是月级长事务，只能用 Saga + 状态机 + 对账兜底。这不是没学会 Seata，是场景不允许。"

### 2.9 安全与契约

**Spring Cloud**：Spring Security + OAuth2 做认证授权；Spring Cloud Contract 做**消费者驱动契约**（消费方定义期望，生产方跑测试验证，同时生成 stub 给消费方联调）。

**你怎么做**
- 认证：自研鉴权 + AppKey 签名 + 时间戳防重放 + 等保拦截 + 功能授权码，比 OAuth2 更贴 B2B 多租户场景。
- 契约：契约注册表一处定义、四处生效，**治理强度高于 Contract**；但 Contract 的"自动化契约测试"这一环你们没有。

> 话术："我们的契约是治理级（校验/文档/监控/限流同源），Contract 是测试级（保证提供方不违约）。前者防错在入口，后者防错在发布前，理想是两者都有。"

---

## 3. 实现原理拆解（每个组件"为什么能 work"）

> 这一节回答"它内部到底做了什么"，不是"它能做什么"。每个组件只留一条数据流 + 几个关键类名，够你在白板上画出来、在面试里讲 30 秒。

### 3.1 注册中心：一张分布式 Map + 心跳保鲜

**本质**：`服务名 → 实例列表` 的分布式 Map，靠心跳判断实例死活，靠客户端本地缓存扛读。

**数据流**
```
启动注册 → 心跳续约 → 服务端更新 healthy / lastBeat
  → 变更通知订阅方（Nacos UDP 推送 + 客户端定时兜底拉取 / Eureka 增量拉取）
  → 客户端写本地缓存 + 磁盘快照 → 调用方按服务名取列表
```
- 剔除：Nacos 临时实例 **5s 心跳、15s 标不健康、30s 删除**；Eureka **30s 续约、90s 剔除**。
- 一致性：Nacos 临时实例走 **Distro**（每节点负责一部分服务，写转发 + 异步复制，AP）；持久实例走 **Raft**（多数派，CP）。Eureka 节点间纯异步复制，根本没有一致性协议。
- 保护：Nacos 保护阈值、Eureka 自我保护——本质都是"**注册表可能是错的，但宁可给错也不给空**"。

**关键类**：`NamingService`、`ServiceInfo`、`Instance`；客户端 `ServiceInfoUpdateService`。
**对应你系统**：静态地址表 + 连接池，缺的正是"心跳 + 自动摘除"这一层。

### 3.2 OpenFeign：接口 → 动态代理 → HTTP 报文

**本质**：没有魔法，就是**把方法调用翻译成 HTTP 请求**。

**数据流**
```
@EnableFeignClients 扫描 @FeignClient（FeignClientsRegistrar）
  → 为每个接口注册 FeignClientFactoryBean
  → 注入时 getObject() 用 JDK 动态代理生成实现类（ReflectiveFeign）
  → 方法调用 → MethodHandler 按注解拼 RequestTemplate（URL/Header/Body）
  → Encoder 序列化 → Client 发请求 → Decoder 反序列化 → 返回
```
- 拼装与执行入口：`SynchronousMethodHandler.executeAndDecode()`；模板：`RequestTemplate.Factory`。
- 默认 `Client.Default` 用 `HttpURLConnection`，可换 OkHttp / Apache HttpClient 5。
- **服务名怎么变 IP**：写 `name="fund-service"` 时 URL 先保留 `http://fund-service`，真正发送前由 `FeignBlockingLoadBalancerClient` 把 host 换成选出的 `ip:port`——这就是 Feign 与 LoadBalancer 的接缝。
- 超时/重试：`Request.Options`（connect/read）、`Retryer`（默认不重试）。

**关键类**：`FeignClientsRegistrar`、`ReflectiveFeign`、`MethodHandler`、`Encoder/Decoder`。
**对应你系统**：Hessian 的接口代理 + 二进制序列化，少了"服务名寻址"这一段。

### 3.3 负载均衡：本地选一个，不是转发

**本质**：**客户端**拿到实例列表，自己选一个直接连。没有中间转发（对比 Nginx 是服务端负载均衡，多一跳）。

**数据流**
```
@LoadBalanced / Feign → 拦截器拿到 host（服务名）
  → ServiceInstanceListSupplier 取实例列表（Caching 包装，默认缓存 35s）
  → RoundRobinLoadBalancer：AtomicInteger 自增取模
  → 重写 URL 为 ip:port → 真正发请求
```
- 35s 缓存是关键权衡：不缓存则每次调用都问注册中心；缓存则实例上下线最长延迟 35s。
- 算法可换：随机、权重（Nacos 权重）、同集群优先、灰度（自定义 `ServiceInstanceListSupplier` 按 header 过滤）。

**关键类**：`LoadBalancerInterceptor`、`ReactiveLoadBalancer`、`ServiceInstanceListSupplier`、`RoundRobinLoadBalancer`。
**对应你系统**：没有这一层——固定地址，等于"永远选第 0 个实例"。

### 3.4 Gateway：匹配器 + 责任链，跑在 Reactor Netty 上

**本质**：**一组 Route（断言 + 过滤器）按顺序匹配，命中后走一条 Filter 链**——思路和 Servlet Filter 完全一样，区别是全链路非阻塞。

**数据流**
```
启动：RouteDefinition → RouteLocator 转成 Route（id / uri / predicates / filters）
请求：RoutePredicateHandlerMapping 遍历断言，第一个命中
  → FilteringWebHandler 合并 GlobalFilter + RouteFilter，按 Order 排序
  → DefaultGatewayFilterChain 逐级 filter(exchange, chain)
  → NettyRoutingFilter 用 Reactor Netty 转发 → NettyWriteResponseFilter 写回
```
- `lb://fund-service` 由 `ReactiveLoadBalancerClientFilter` 解析成真实地址。
- 为什么不能和 MVC 同进程：Gateway 依赖 WebFlux 的 `DispatcherHandler` + Reactor Netty，Servlet 容器里跑不起来。
- 响应式为什么扛并发：一个 EventLoop 线程用 `Mono` 挂起等待，不占线程；Servlet 是"一请求一线程"。

**关键类**：`RoutePredicateHandlerMapping`、`FilteringWebHandler`、`NettyRoutingFilter`。
**对应你系统**：midservice 的十道关就是这条链，只是 Handler 顺序和"拦截成本排序"是你自己定的。

### 3.5 Nacos Config：长轮询 + 本地快照 + Bean 重建

**本质**：**长轮询**（不是推送，也不是纯轮询）+ 本地快照兜底 + `@RefreshScope` 重建 Bean。

**数据流**
```
启动：NacosPropertySourceLocator 拉 dataId → 塞进 Environment（优先级高于本地 yml）
监听：ClientWorker 发长轮询请求 → 服务端 AsyncContext 挂起约 30s
  → 有变更立即返回 dataId；无变更 30s 超时返回空 → 客户端立刻发起下一轮
变更：拉最新内容 → 写本地快照 → 发 RefreshEvent
  → RefreshScope.refreshAll() 销毁 @RefreshScope Bean → 下次 getBean 重建（@Value 重新注入）
```
- 为什么长轮询：纯推送服务端要维护百万长连接；纯轮询实时性差还空转。挂起 30s 是折中——**有变更秒级感知，没变更只花一个空请求**。
- 本地快照解决"配置中心挂了服务起不来"。

**关键类**：`NacosPropertySourceLocator`、`ClientWorker`、`LongPollingService`、`RefreshScope`。
**对应你系统**：`api.json` 启动加载，缺的就是"监听 + 重建"这两段。

### 3.6 Sentinel：责任链 + 滑动窗口 + 三态状态机

**本质**：**数一下过去 1 秒过了几个请求**（限流）、**数一下失败率**（熔断），超阈值就抛 `BlockException`。

**数据流**
```
SphU.entry("res") → 取/建 ProcessorSlotChain
  NodeSelectorSlot（建调用树）→ ClusterBuilderSlot（集群维度）
  → StatisticSlot（先让后续 Slot 裁决，再记账 pass/block/rt）
  → AuthoritySlot → SystemSlot → FlowSlot → DegradeSlot
```
- 统计：`LeapArray` 环形数组，默认 1s 分 2 个 500ms 桶，每桶用 `LongAdder` 累加；"滑动窗口"= 时间推移时复用旧桶。
- 限流：`FlowSlot` 拿规则（QPS / 并发线程数）和当前窗口比，超了抛 `BlockException`，走 `blockHandler`。
- 熔断：`DegradeSlot` 的 `CircuitBreaker` 三态机；OPEN 期间直接抛 `DegradeException`，到时转 HALF_OPEN 放一个探测请求。
- 规则从哪来：内存（代码写死）或 Dashboard 经 `CommandCenter`（客户端内嵌 Netty，默认 8719 端口）推送——**规则不落客户端磁盘，重启就丢**，这点常被追问。

**关键类**：`SphU`、`ProcessorSlotChain`、`LeapArray`、`CircuitBreaker`。
**对应你系统**：分级限流是"计数器/固定窗口"级别，没有滑动窗口和三态机。

### 3.7 链路追踪：一个 ID + 一把 ThreadLocal + 边界注入

**本质**：给一次请求发一个全局 `traceId`，每经过一个服务生成一个 `spanId`，**在跨进程边界把 ID 塞进 header**。

**数据流**
```
入口（Servlet Filter / MQ Consumer）：有 traceId 就继承，没有就生成
  → 放进 ThreadLocal（CurrentTraceContext）→ 日志 MDC 带上
  → 出口（HTTP Client / MQ Producer）注入 X-B3-TraceId / X-B3-SpanId
  → 下游重复上述过程 → 采集端按 traceId 把 span 拼成一条链
```
- 异步线程：普通 ThreadLocal 传不过去，要 `TraceableExecutorService` 包装线程池，提交任务时复制上下文。
- 采样：`Sampler` 按比例（默认 10%）决定是否上报，否则全量链路会压垮存储。
- Sleuth 已停更：Spring Boot 3 用 `Observation` API + Micrometer Tracing，底层接 Brave 或 OpenTelemetry。

**关键类**：`Tracer`、`Span`、`CurrentTraceContext`、`Propagator`（注入/提取 header）。
**对应你系统**：traceId 放 32B 定长头跨 C/Java 传，是同一件事的手工版；缺 span 采集。

### 3.8 Seata AT：用 undo_log 把"回滚"变成"补偿 SQL"

**本质**：**一阶段就提交本地事务**，但先把"怎么撤销"记下来；二阶段要么删日志，要么照日志反向执行。

**数据流**
```
TM 向 TC 申请 XID → XID 随 RPC 上下文传播
RM 执行 SQL 前：DataSourceProxy 拦截 → 查前镜像
  → 执行业务 SQL → 查后镜像 → undo_log 写入同库同事务
一阶段：本地事务提交 + 向 TC 注册分支 + 申请全局锁（表名 + 主键）
二阶段提交：TC 通知各 RM 异步删除 undo_log
二阶段回滚：RM 用前后镜像生成反向 SQL → 校验后镜像未被改（防脏写）→ 执行回滚
```
- 全局锁是性能命门：同一行数据在全局事务结束前不能被别人改，所以**长事务一定不行**。
- 脏写检测：回滚前比对当前值和 undo_log 中的后镜像，不一致说明被人改过，拒绝回滚并告警。

**关键类**：`DataSourceProxy`、`ConnectionProxy`、`UndoLogManager`、`lock_table`。
**对应你系统**：Saga 是"业务层反向操作"，AT 是"数据层自动反向 SQL"——前者灵活，后者省事。

### 3.9 Stream / Contract（了解即可）

- **Stream**：`BinderFactory` 按配置选 Binder → `Bindable` 描述 destination/group → `StreamFunctionProcessor` 把 `Function/Consumer/Supplier` 绑到 binder 的 input/output。本质是**适配器 + 声明式绑定**；它不提升可靠性，ack/副本还是 MQ 自己的事。
- **Contract**：消费方写契约 → 插件生成测试用例和 stub jar → 生产方跑测试验证、消费方用 stub 联调。本质是**把"接口约定"变成"可执行的测试"**。

### 3.10 三个最小骨架（看代码比看概念快）

**最小注册中心**（Nacos 的核心就这几十行）
```java
class Registry {
    Map<String, Map<String, Instance>> services = new ConcurrentHashMap<>();

    void register(String service, Instance ins) {
        services.computeIfAbsent(service, k -> new ConcurrentHashMap<>()).put(ins.id, ins);
    }
    // 心跳只更新 lastBeat，不重建对象
    void heartbeat(String service, String id) {
        services.get(service).get(id).lastBeat = System.currentTimeMillis();
    }
    // 定时任务：超过 30s 没心跳就摘掉
    @Scheduled(fixedDelay = 5000)
    void evict() {
        long now = System.currentTimeMillis();
        services.values().forEach(m -> m.values().removeIf(i -> now - i.lastBeat > 30_000));
    }
}
```

**最小客户端负载均衡**
```java
Instance choose(List<Instance> list) {
    if (list.isEmpty()) throw new IllegalStateException("no instance");
    int idx = Math.abs(counter.getAndIncrement() % list.size());
    return list.get(idx);   // 轮询，就这一行
}
```

**最小网关责任链**
```java
interface Filter { Mono<Void> filter(Exchange ex, Chain next); }

class Chain {
    List<Filter> filters;
    int pos = 0;
    Mono<Void> proceed(Exchange ex) {
        return pos < filters.size()
            ? filters.get(pos++).filter(ex, this)   // 逐个放行
            : route(ex);                            // 链尾真正转发
    }
}
```

> 看完这三段你会发现：**Spring Cloud 的组件没有黑科技，都是"Map + 定时任务 + 动态代理 + 责任链 + 滑动窗口"的组合**。你自研的那套，原理上是同一批积木，只是拼法不同。

---

## 4. 五个"看起来像、其实不是"的坑（面试官最爱抓）

| 容易混的 | 正确的区分 |
|---|---|
| 契约注册表 = 配置中心？ | **不是**。契约是接口语义的单一事实源（字段/类型/谁能调/限多少）；配置中心管运行时参数与开关。你现有文档已经写死了这条，别答反。 |
| midservice = Spring Cloud Gateway？ | **不是同一层**。midservice 是业务接入层（协议号、压力红线、等保），Gateway 是框架级路由过滤器。前者可以没有，后者可以替代前者的一部分。 |
| DS = 注册中心？ | **不是**。DS 的"路由"是按**命令号**分派到处理单元，不是按服务名 + 实例列表做负载均衡。DS 更像集中式 Sidecar / 协议总线。 |
| Kafka = Spring Cloud Stream？ | **不是**。Kafka 是 MQ；Stream 是编程模型抽象（Binder），底下才接 Kafka。你说"我们用 Kafka"没问题，说"我们用 Stream"就是虚构。 |
| midmon = 链路追踪？ | **不是**。监控看板是聚合指标；链路追踪是单请求的全链路 span。你有 traceId，但没有 span 采集。 |

---

## 5. 如果要把本系统"Spring Cloud 化"，替换清单

| 层 | 建议 | 理由 |
|---|---|---|
| 网关 | **不替换** | 业务治理粒度（契约同源、租户分级配额、压力红线）是刚需，Gateway 覆盖不了 |
| 注册发现 | **新增 Nacos** | 21 个后端靠静态配置，扩容/摘除全靠人；Nacos 是收益最高的一项 |
| 服务调用 | 逐步 Hessian → OpenFeign | 仅限纯 Java 间调用；对 C 的 TCP 通道保留 DS，不动 |
| 配置 | `api.json` → Nacos Config | 补热更新，正好是自己文档里列的改进项；注意契约与配置分离 |
| 熔断 | **新增 Sentinel** | 补三态熔断 + 热点参数限流，改造成本低（注解式） |
| 隔离 | 线程池隔离 | 受 Servlet 模型限制，优先做"慢接口单独线程池" |
| 追踪 | **SkyWalking agent** | traceId 已有，接采集端即可，改动最小 |
| 事务 | **不换 Seata** | 月级长事务，Saga 是对的选择 |
| 消息 | 不引入 Stream | 现有 outbox 可靠性更强，Stream 只加抽象不加保障 |

> 这张表的用法：面试官问"如果让你改造，你上不上 Spring Cloud"，你按"**该补的四项 + 不该换的五项**"回答，比"我们不用"或"我们全上"都高一档。

---

## 6. 注解与配置速查（唤醒记忆用）

这些是"用过就懂、忘了就答不出"的东西，扫一眼即可：

```java
@EnableDiscoveryClient                 // 开启注册发现（Nacos/Eureka 通用）
@EnableFeignClients                    // 开启 Feign 扫描
@FeignClient(name = "fund-service", fallbackFactory = FundFallback.class)
@LoadBalanced                          // RestTemplate 走服务名 + 负载均衡
@RefreshScope                          // 配置变更时重建该 Bean
@SentinelResource(value = "createOrder", blockHandler = "flowBlock", fallback = "degrade")
```

```yaml
spring:
  cloud:
    gateway:
      routes:
        - id: fund
          uri: lb://fund-service          # lb:// = 走 LoadBalancer 按服务名寻址
          predicates:
            - Path=/api/fund/**
          filters:
            - StripPrefix=1
            - name: RequestRateLimiter     # Redis 令牌桶限流
```

```yaml
spring:
  cloud:
    nacos:
      discovery:
        server-addr: 127.0.0.1:8848
        ephemeral: true                   # true=临时实例(AP)，false=持久实例(CP)
      config:
        server-addr: 127.0.0.1:8848
        file-extension: yaml
```

---

## 7. 学习路径（按你已有的知识反推，不要从零学）

**第 1 步：把已有能力翻译成术语（半天）**
对着第 1 节总览表，把每一行用自己的话讲一遍。目标不是背，是**听到 "Nacos" 能立刻反应出"我那个静态配置 + 连接池的位置"**。

**第 2 步：按依赖顺序补四个缺口（2–3 天）**
```
Nacos（注册+配置）→ OpenFeign + LoadBalancer → Gateway → Sentinel
```
顺序不能反：Feign 依赖注册发现，Gateway 的 `lb://` 依赖 LoadBalancer，Sentinel 要挂在调用链上才有意义。

**第 3 步：每个组件只答三个问题**
1. 它解决什么问题？（一句话）
2. 核心机制是什么？（两个关键词，例如 Nacos = 心跳 + 长轮询；Sentinel = 滑动窗口 + 三态熔断）
3. 什么场景**不该**用它？（这是区分"背过"和"用过"的地方）

> 答不出来就回 §3 看那条数据流——能画出三五个箭头，比背结论管用。

**第 4 步：跑一个最小 demo（可选，但面试底气最足）**
Nacos 单机 → 两个 provider（不同端口）→ 一个 consumer 用 Feign 调 → 加一个 Gateway 路由 → 停掉一个 provider 看 LoadBalancer 切换 → 给接口加 `@SentinelResource` 看限流。**两小时能跑完，胜过背两天。**

---

## 8. 面试口径（30 秒版 + 追问速查）

**30 秒版**（承接面试重点 §3.1 的三段式，不重复）：

> "Spring Cloud 我按七件套理解：注册、配置、网关、负载、熔断、链路、调用。我们生产是自研路线——midservice 管接入治理，Hessian 管 Java 间同步调用，Kafka 管异步，DS 管 C/Java 异构边界。对照下来，注册发现、配置热更新、熔断三态、慢调用隔离这四项是缺口，要补我会按 Nacos → Sentinel → SkyWalking 的顺序补，不会整体替换。"

**追问速查**

| 追问 | 15 秒答法 |
|---|---|
| Nacos 是 AP 还是 CP？ | 临时实例 AP（Distro），持久实例 CP（Raft）；生产大部分服务用临时实例 |
| Eureka 自我保护是什么？ | 15 分钟内续约率 <85% 就不剔除任何实例，宁可调不通也不清空注册表 |
| Feign 和 Hessian 区别？ | 都是声明式代理调用；Feign 走文本 HTTP + 服务名寻址 + 客户端负载均衡，Hessian 走二进制 + 直连，序列化效率高但没治理能力 |
| Gateway 为什么用 WebFlux？ | 网关是 IO 密集型，响应式少量线程扛高并发；代价是不能和 MVC 应用同进程 |
| Sentinel 熔断三态？ | CLOSED → OPEN → HALF_OPEN，半开只放探测请求，成功回闭、失败回开 |
| 配置热更新原理？ | 客户端长轮询（挂起约 30s）+ 本地快照兜底，变更推回后 `@RefreshScope` 重建 Bean |
| Seata 为什么不适合你们？ | AT 靠全局锁，月级长事务锁不住，只能用 Saga + 对账 |
| Sleuth 还用吗？ | 已停更，现在用 Micrometer Tracing + OpenTelemetry，或者直接 SkyWalking |

---

## 9. 一句话收口

> **Spring Cloud 是一套默认答案，不是唯一答案。** 你已经用自研方案回答了其中六道题，其中网关、契约、事务、安全答得比标准答案更细；剩下四道（注册、配置、熔断、隔离）不是不会，是场景没逼到。面试要证明的是**你知道每道题在问什么、为什么选这个答案**，而不是你背过参考答案。
