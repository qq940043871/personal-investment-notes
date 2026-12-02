# Java 高级开发实战手册 — B2B 大宗商品交易平台

> **文档定位**：把"Java 高级开发"从八股背诵拉到**真实项目落地**——每个主题都写清"我们怎么用的、踩过什么坑、怎么排查的"。面向面试追问与团队交接，不面向招聘 JD 抄技能表。
>
> **一句话总纲**：高级开发的分水岭不是"知道 HashMap 底层是红黑树"，而是"线上出了 OOM 你能在 30 分钟内定位到根因并给出治本方案"。
>
> **口径标注**：`【底稿】`=项目事实；`【推演】`=设计推演；`【待确认】`=需实测校准。

---

## 0. 与既有文档的关系（单一信息源声明）

| 主题 | 权威版本 | 本文的角色 |
|------|---------|-----------|
| 选型决策（为什么选这个不选那个） | [`04-技术选型决策手册`](./04-技术选型决策手册.md) | 本文只记"怎么用"，选型理由不回写 |
| 排查方法论与命令链 | [`../../03-问题排查/14-Java架构师实战排障手册`](../03-问题排查/14-Java架构师实战排障手册.md) | 本文只记项目现场，命令回指 handbook |
| 网关与高并发面试口径 | [`../../00-面试计划/05-网关与高并发`](../../../00-面试计划/05-网关与高并发.md) | 本文只记项目落地，问答口径不回写 |
| 一致性与异构 | [`../../00-面试计划/06-一致性与异构`](../../../00-面试计划/06-一致性与异构.md) | 本文只记 Java 侧实现，架构叙事不回写 |
| JVM 与线上排查 | [`../../00-面试计划/07-JVM与线上排查`](../../../00-面试计划/07-JVM与线上排查.md) | 本文只记项目案例，方法论回指 07 |

---

## 1. Spring Boot / Spring MVC / JDBC 工程实践

### 1.1 IoC 与依赖注入：我们怎么用的

| 实践 | 做法 | 理由 |
|------|------|------|
| 构造器注入优先 | 所有 Service 用构造器注入，不用 `@Autowired` 字段注入 | 可测试（new 就能测）、不可变、显式依赖 |
| 避免循环依赖 | 拆 Service 职责，必要时用 `@Lazy` | 三级缓存只解决 setter/字段注入的循环依赖，构造器注入直接报错 |
| Bean 命名规范 | `@Service("orderService")` 显式命名 | 避免重名 Bean 启动报错，排障时能直接定位 |

### 1.2 事务管理：踩过的坑

| 坑 | 表现 | 根因 | 解法 |
|----|------|------|------|
| 同类自调用事务失效 | `@Transactional` 方法 A 调同类方法 B，B 的事务不生效 | `this` 走的是原始对象不是代理对象 | 注入自身代理或拆类 |
| 异常被 catch 掉不回滚 | try-catch 包住异常，事务没回滚 | Spring 默认只对 RuntimeException 回滚 | catch 后重新抛或配 `@Transactional(rollbackFor = Exception.class)` |
| 非 public 方法事务失效 | 事务注解加在 private 方法上 | Spring AOP 只能代理 public 方法 | 注解加在 public 方法上 |
| 多线程调用事务失效 | 线程池里调 Service 事务不生效 | 事务绑定 ThreadLocal，子线程没有 | 用 `TransactionTemplate` 编程式事务或 `DelegatingSecurityContextRunnable` |
| 长事务锁资源 | 事务里调远程接口，DB 锁 30 秒 | 事务范围包含 RPC | 事务里只做本地 DB 操作，远程调用挪到事务外（outbox 模式） |

**我们的铁律**：事务里只写自己库里的表——远程调用一律挪到事务提交之后。这不是理论，是"网关扩容打穿 DB"事故换来的教训。

### 1.3 JDBC 数据访问

**我们的做法**：项目使用原生 JDBC（`JdbcTemplate`）执行 SQL，不引入 MyBatis / JPA。SQL 语句以字符串常量或配置文件管理，参数绑定用 `?` 占位符。

| 实践 | 做法 | 理由 |
|------|------|------|
| SQL 集中管理 | SQL 语句抽到常量类或配置文件，Service 层不内联拼接 | 便于审核 SQL 红线、避免注入 |
| 参数绑定 | 一律 `?` 占位符 + `jdbcTemplate.update(sql, args...)` | 防 SQL 注入，类型安全 |
| 避免 `select *` | 明确列出字段名 | 表结构变更不炸、覆盖索引可用 |
| 深分页 | `limit 100000, 20` → 延迟关联（先查主键再关联） | 深分页扫 10 万行只取 20 行，IO 浪费 |
| 批量操作 | `jdbcTemplate.batchUpdate(sql, batchArgs)` | 单条循环 insert 在万级数据下性能差 10 倍 |

### 1.4 契约注册表：数据库脚本 + 界面化配置

契约注册表不是自定义 Starter，也不是纯配置文件自动加载，而是**通过数据库脚本和界面化配置注册**——契约数据落库，网关启动时从数据库加载到 `ServiceConst.ApiCacheMap`，12+ 微服务共用同一份契约：

```
数据库契约表（DDL 脚本初始化）→ 界面化配置注册 → 网关启动加载
  每条 = { API_ID, CACHE_KEY, CACHE_TYPE(PUB/FRM/CLI), CACHE_EXPIRE }
HandlerController.containsKey(api_protocol) → 命中走缓存，未命中回填
```

**为什么用数据库脚本 + 界面化配置，不用 Starter**：契约注册表一处定义、四处生效（校验/文档/监控/限流脱敏），数据库脚本保证契约的版本化与可追溯，界面化配置让非开发人员也能参与契约管理——不用每个服务手写 Bean，也不用引入 Starter 的自动配置复杂度。

### 1.5 追问预案

| 追问 | 答 |
|------|-----|
| 事务自调用怎么解决？ | 注入自身代理（`@Autowired private OrderService self`）或拆类；我们更倾向拆类——职责清晰比 hack 更可维护 |
| 为什么用 JDBC 不用 MyBatis？ | 我们选 JDBC——SQL 完全可控、参数绑定清晰、复杂查询直接写；MyBatis 的 XML/注解映射在团队协作时维护成本高于收益 |
| Spring Boot 自动配置原理？ | `@EnableAutoConfiguration` → `AutoConfigurationImportSelector` → `spring.factories` / `AutoConfiguration.imports` → 条件装配 |

---

## 2. Java 并发实战

### 2.1 线程池：参数怎么定

**现网实际配置**（网关 Tomcat 线程池）：

| 参数 | 值 | 来源 |
|------|-----|------|
| Tomcat 最大线程 | 300/节点 | `application.properties` |
| 单协议舱壁 | 100/节点（默认值） | `bulkhead.properties` |
| dataShare worker 池 | 64 线程（设计目标） | 容量攻坚全案 §3.1 |

**设计稿**（BizPools 分域线程池，未落地）：

| 参数 | 值 | 推导 |
|------|-----|------|
| corePoolSize | 15 | CPU 型任务 ≈ 核数 + 1 |
| maxPoolSize | 30 | 突发余量 |
| queueCapacity | 100 | 有界队列，防止无界队列导致 max 永远不生效 |
| keepAliveTime | 60s | 非核心线程空闲回收 |
| 拒绝策略 | AbortPolicy | 满了显式拒绝，不静默排队 |

> ⚠️ 上表设计稿来自 [`00-面试计划/05-网关与高并发.md`](../../../00-面试计划/05-网关与高并发.md) §2.7，标注为"设计稿/规划，未在现网落地"。现网 Tomcat 是共享线程池，做不到按接口独立线程池。

**铁律**：队列必须有界——`LinkedBlockingQueue` 无界会导致 maxPoolSize 永远不生效，线程数卡在 core，任务无限排队直到 OOM。

**执行顺序**（最常被问错）：core → 队列 → max → 拒绝。不是"core 满了扩到 max 再排队"。

### 2.2 分布式锁：Redis SET NX PX

**我们的用法**（资金类操作统一 Redis 锁）：

```java
// 加锁
String lockKey = "lock:" + bizType + ":" + bizNo;
String lockValue = UUID.randomUUID().toString();
Boolean acquired = redisTemplate.opsForValue()
    .setIfAbsent(lockKey, lockValue, 30, TimeUnit.SECONDS);

// 释放锁（Lua 比对删除，防误删别人的锁）
String script = "if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) else return 0 end";
redisTemplate.execute(new DefaultRedisScript<>(script, Long.class), List.of(lockKey), lockValue);
```

**为什么用 Redis 锁不用 Zookeeper**：我们已有 Redis 集群，Zookeeper 引入运维成本；资金类操作对锁的可靠性要求 Redis SET NX PX + Lua 释放已满足。

**坑**：锁超时 30 秒但业务执行 35 秒 → 锁过期被别人抢到 → 并发写。解法：业务执行期间续期（Redisson 看门狗）或锁超时 > 业务最大耗时。

### 2.3 ThreadLocal：线程池复用必须 remove

**踩过的坑**：线程池复用线程，ThreadLocal 的 value 没 remove，下一个任务读到上一个任务的脏数据。

**我们的铁律**：

```java
try {
    MDC.put("traceId", traceId);
    // 业务逻辑
} finally {
    MDC.remove("traceId");  // 线程池复用必须清
}
```

**为什么 ThreadLocal 会泄漏**：key 是弱引用（ThreadLocal 对象被 GC 后 key 消失），value 是强引用（挂在 Entry 上不释放）。线程池不销毁线程 → Entry 链不释放 → value 泄漏。解法：`finally remove()` 或用 `TransmittableThreadLocal`。

### 2.4 CAS 与 ABA

| 场景 | 用法 | 注意 |
|------|------|------|
| AtomicInteger 计数 | CAS 自增 | 自旋耗 CPU，高竞争下退化 |
| ABA 问题 | `AtomicStampedReference` 加版本号 | 防"值变回原值"的误判 |
| 自旋锁 | `LockSupport.parkNanos` | 自旋时间有上限，超时转阻塞 |

### 2.5 追问预案

| 追问 | 答 |
|------|-----|
| 线程池参数怎么定？ | CPU 型 ≈ 核数+1；IO 型 ≈ 核数 ×(1+等待/计算)；实际按下游容量与压测定；队列必须有界 |
| ThreadLocal 怎么防泄漏？ | `finally remove()`；线程池复用场景必须清；TransmittableThreadLocal 解决传值问题 |
| Redis 分布式锁和 Zookeeper 怎么选？ | 我们已有 Redis 集群，Redis SET NX PX + Lua 释放满足资金类操作；Zookeeper 引入运维成本 |

---

## 3. JVM 调优与线上排查

### 3.1 容器内存预算（limit = Xmx + 堆外预算）

**踩过的事故**：批量导出 PDF 把文件全量读入堆再 ZIP 打包，8 路并发时堆内大对象 + 堆外（线程栈/direct/压缩缓冲）总和突破容器 6Gi → cgroup OOM Killer 强杀，Exit Code 137，日志干净无监控。

**根因链**：
- `-Xmx4g` 与 `limits.memory 6Gi` 只留 2G 给堆外——无人评审
- 没有 RSS / 堆外 / cgroup OOM 事件监控，`memory.events` 的 `oom_kill` 计数无人看

**治本**：
- P0 改 MinIO 预签名 URL 直连下载，文件字节不过 JVM
- 剩余场景流式化（8KB 缓冲 + ZIP 逐文件写）
- `limits.memory = Xmx + 堆外预算` 一起评审，不允许只配一个

### 3.2 GC 调优：G1 收集器

**我们的配置**（依据 [`14-Java架构师实战排障手册`](../03-问题排查/14-Java架构师实战排障手册.md) 第 2 章）：

```bash
-XX:+UseG1GC
-XX:MaxGCPauseMillis=200    # G1 目标停顿
-XX:+HeapDumpOnOutOfMemoryError
-XX:HeapDumpPath=/data/dump/
```

**为什么选 G1 不用 CMS**：CMS 已废弃；G1 的 `MaxGCPauseMillis` 是按 Region 收益排序回收，可预测停顿；小堆（4-8G）G1 表现优于 ZGC。

### 3.3 线上排查六步法（项目实战版）

| 步 | 动作 | 我们的实践 |
|----|------|-----------|
| 1 | 止损 | 回滚最近变更（发布/配置/DDL/网络），先留证再重启（`jstack`/`jmap`/GC 日志落盘） |
| 2 | 看大盘定性质 | CPU/内存/GC/RT/QPS/错误率，找拐点时间对齐变更窗口 |
| 3 | 二分定界 | 单机 vs 集群、单接口 vs 全局、本服务 vs 下游（traceId 拆分段耗时） |
| 4 | 逐层下钻 | 网关 → 应用 → 缓存/中间件 → DB，每层问"耗时、容量、变更" |
| 5 | 数据锁根因 | 一条证据链解释全部现象（含"为什么别的机器没事"） |
| 6 | 复现并固化 | 补监控/告警/压测用例/复盘，能进 checklist 的不靠记忆 |

### 3.4 四个真实排查案例

| 案例 | 根因 | 治本 |
|------|------|------|
| 竞价页面变慢 | DDL 绕过变更流程 → Canal 消费位点停滞 22 分钟 → 缓存更新流断 → 热点击穿回源打满主库（CPU 97%，P99 150ms→3.2s） | Canal 位点停滞与命中率告警 / 热点 key 二级缓存 + 回源并发保护 / DDL 交易时段冻结 |
| 批量导出 OOM（137） | PDF 全量读入堆 + ZIP 打包，堆内+堆外超 6Gi → cgroup SIGKILL | 预签名直连 / 流式化 + 异步导出 / limit 与 Xmx 一起评审 |
| native 崩溃（134/139） | 多线程无锁并发读写同一 PDF 中间文件 → native 渲染引擎段错误 | 唯一临时文件 + `Files.move` 原子替换 / 文件级锁 / 转换队列化 |
| Cookie 认证偶发失败 | 出口 DLP/WAF 深度包检测把 base64 Token 误判改写 | 安全设备白名单 / 支持 Header 承载 + 双通道 / 认证链路监控 |

### 3.5 追问预案

| 追问 | 答 |
|------|-----|
| 线上 OOM 怎么查？ | `jstat -gcutil` 看老年代 → `jmap -histo:live` 看对象 → dump + MAT 支配树 → Path to GC Roots |
| 容器 OOM 和 JVM OOM 区别？ | JVM OOM 有堆栈日志；容器 OOM（137）是 cgroup 强杀，无日志——看 `dmesg` 和 `memory.events` 的 `oom_kill` 计数 |
| Full GC 后老年代不降？ | 内存泄漏 → dump + MAT（Leak Suspects → Dominator Tree → Path to GC Roots） |
| 怎么定 GC 参数？ | G1 + `MaxGCPauseMillis=200` 起步，按压测调；堆大小按业务峰值 + 30% 余量 |

---

## 4. MySQL 性能优化

### 4.1 索引设计实践

| 实践 | 做法 | 理由 |
|------|------|------|
| 联合索引最左前缀 | `(tenant_id, biz_type, created_at)` | 租户 + 业务类型 + 时间范围，最高频查询模式 |
| 覆盖索引 | 查询列都在索引里，避免回表 | `explain` 的 `Using index` |
| 索引失效排查 | 函数/表达式、隐式转换、`%x` 前缀通配、OR 连非索引列 | 隐式转换：字符串列用数字比较会转 double，索引失去可比性 |
| 深分页 | `limit 100000, 20` → 延迟关联 | 深分页扫 10 万行只取 20 行 |

### 4.2 事务与锁

| 实践 | 做法 | 理由 |
|------|------|------|
| 隔离级别 | RR（默认），关键读走主库 | 主从延迟导致读到旧数据 |
| 间隙锁 | RR 下范围当前读加 Next-Key 锁 | 防幻读，但锁范围大——短事务 + 定序访问防死锁 |
| 死锁排查 | `show engine innodb status` 看 LATEST DETECTED DEADLOCK | 预防：定序访问、短事务、必要索引避免锁全表 |
| 长事务 | > 5s 告警 + kill | 长事务锁资源，阻塞其他事务 |

### 4.3 慢 SQL 治理

**我们的四条 SQL 红线**（网关压力参数强制校验兜底）：

| 红线 | 值 | 理由 |
|------|-----|------|
| 单查询条数 | ≤ 200，必须 `limit` | 防全表扫 |
| `IN` 元素 | ≤ 100 | 防 SQL 过长 |
| 排序字段 | 白名单 | 防 `ORDER BY` 注入 |
| 慢查询 kill | > 1s（pt-kill） | 只承受安全流量 |

**慢 SQL 排查链**：`explain` 看 type / key / rows / Extra → 改 SQL 或加索引 → 深分页用延迟关联。

### 4.4 连接池管理

**我们的配置**（Druid / HikariCP 基线）：

| 参数 | 值 | 推导 |
|------|-----|------|
| 最大连接数 | 20/实例 | 5 实例 × 20 = 100 < `max_connections` 200（留运维余量 100） |
| 最小空闲 | 5 | 低峰保底连接 |
| 连接超时 | 1s | 快速失败，不排队等连接 |
| 慢 SQL 监控 | 开启，阈值 1s | 只承受安全流量 |

> 来源：[`11-网关扩容打穿DB-性能开发规范`](../03-问题排查/11-网关扩容打穿DB-性能开发规范.md) §6.3

**踩过的事故**：网关扩容到 5 实例，2500 并发哪怕 10% 在途慢请求就是 250 个 DB 连接需求，远超连接池 → 连接耗尽 → 线程全部阻塞在等连接 → 网关工作线程跟着占满。

**治本**：慢接口限流 200 QPS（利特尔法则反推）+ 连接池每实例 20 + 快速失败 + 列表读走从库。

### 4.5 追问预案

| 追问 | 答 |
|------|-----|
| 索引失效常见原因？ | 函数/表达式、隐式转换、`%x` 前缀通配、OR 连非索引列、区分度太低 |
| MVCC 怎么实现的？ | 隐藏列（trx_id、roll_pointer）+ undo log 版本链 + ReadView；RC 每次快照读新建 ReadView，RR 首次快照读建立并复用 |
| 连接池打满怎么排查？ | 看活跃连接数 vs 等待线程数 → 慢 SQL 占连接 → 限流 + 快速失败 + 从库分流 |
| redo / undo / binlog 区别？ | redo 崩溃恢复（物理、循环写）；undo 回滚与 MVCC；binlog 复制与归档（逻辑）；两阶段提交保证主从一致 |

---

## 5. Redis 缓存实战

### 5.1 缓存模式：Cache Aside

**我们的用法**：

```java
// 读
String value = redisTemplate.opsForValue().get(cacheKey);
if (value == null) {
    value = db.query(...);                    // 回源
    redisTemplate.opsForValue().set(cacheKey, value, 30, TimeUnit.MINUTES);
}
// 写
db.update(...);                                // 先更新 DB
redisTemplate.delete(cacheKey);                 // 再删缓存（不是改缓存）
```

**为什么是删不是改**：并发下改缓存可能写入旧值（读 DB 旧值 → 写缓存 → 另一线程更新 DB → 缓存还是旧值）。删缓存让下次读回源，保证最终一致。

**资金类不允许缓存为准**：资金链路走 DB 直查 + 对账兜底，不走缓存。

### 5.2 缓存三兄弟处置

| 问题 | 我们的做法 |
|------|-----------|
| 穿透（查不存在） | 空值缓存（TTL 5min）+ 布隆过滤器 |
| 击穿（热点 key 失效） | singleflight 合并回源（Guava Cache `get(key, callable)`）|
| 雪崩（大批同时过期） | TTL 加 ±10% 随机抖动 + 限流/熔断兜底 |

### 5.3 Redis 分布式锁（资金类操作）

**我们的铁律**：资金类操作（扣款、过户、质押释放）统一 Redis 锁 + 幂等键双保险。

```java
// 加锁 + 幂等键
String lockKey = "lock:fund:" + bizNo;
String idempotentKey = "idem:fund:" + bizNo + ":" + action;
// 先查幂等键，已处理直接返回
if (redisTemplate.hasKey(idempotentKey)) return cachedResult;
// 加锁
redisTemplate.opsForValue().setIfAbsent(lockKey, UUID, 30, SECONDS);
try {
    // 业务逻辑
    redisTemplate.opsForValue().set(idempotentKey, result, 24, HOURS);
} finally {
    redisTemplate.delete(lockKey);
}
```

### 5.4 大 key / 热 key

| 问题 | 我们的做法 |
|------|-----------|
| 大 key | 拆分（Hash 分片）或用独立 Redis 实例隔离 |
| 热 key | 本地缓存（Caffeine）+ 多副本分散（客户端加随机后缀） |

### 5.5 追问预案

| 追问 | 答 |
|------|-----|
| 缓存和 DB 一致性？ | Cache Aside：先更新 DB 再删缓存，失败重试/订阅 binlog 补偿；资金类不走缓存 |
| 穿透/击穿/雪崩区别？ | 穿透=查不存在（空值缓存+布隆）；击穿=热点 key 失效（singleflight）；雪崩=大批同时过期（TTL 抖动） |
| Redis 6.0 多线程？ | 只用于网络 IO 读写，命令执行仍单线程——所以命令执行还是瓶颈 |
| Redis 挂了怎么办？ | 接口限流 + 降级 + 从库分流 + 定时对账兜底；singleflight 合并回源，不靠本地缓存逃生 |

---

## 6. Kafka 消费实践

### 6.1 消费者组与分区

**我们的实践**：

| 实践 | 做法 | 理由 |
|------|------|------|
| 消费者组 | 一个业务一个 group | 不同业务互不干扰 |
| 分区数 | 按并发度定（≥ 消费者数） | 分区数 < 消费者数则部分消费者空闲 |
| 消费幂等 | 消费端按幂等键去重 | Kafka 可能重复投递（rebalance / 超时） |
| 顺序性 | 同一业务单号路由到同一分区 | `partitionKey = bizNo` 保证同单号顺序消费 |

### 6.2 踩过的坑：Kafka 重复投递

**事故**：短信和站内信重复发送——用户收到两条一样的短信。

**根因链**：Kafka 消费超时 → 消费者被踢出 group → rebalance → 消息重新分配给其他消费者 → 重新消费 → 重复发送。

**取证**：
- 消费日志显示消息被消费两次，时间间隔 = 超时阈值
- 消费 offset 已提交但业务已执行——超时回滚导致重新消费

**治本**：
- 消费端幂等键去重（`idem:sms:{phone}:{contentHash}`）
- 调大 `max.poll.interval.ms`（超过业务最大处理时间）
- 消费逻辑必须在 poll 内完成，不能异步丢到线程池

### 6.3 outbox + Kafka：我们的异步派发

**三段式**：

| 段 | 触发 | 一致性 | 失败应对 |
|----|------|--------|---------|
| 同步段 | 用户操作 | 强一致（本地事务） | 事务回滚 |
| 异步段 | 事务提交后 | 最终一致 | 阶梯重试（1s→2s→4s） |
| 兜底段 | 重试超限 | 人工兜底 | 告警 + 手动重试 |

**核心不变量**：
1. 业务数据变更与待发送记录写入在同一个本地事务
2. 远程调用一律发生在事务提交之后
3. 每次派发带业务幂等键，下游按幂等键去重
4. 每次派发取全局唯一批次号，一条 UPDATE 原子认领整批

### 6.4 追问预案

| 追问 | 答 |
|------|-----|
| Kafka 消息重复怎么保证幂等？ | 消费端按幂等键去重；outbox 派发器以批次号原子认领，重复派发被幂等键拦截 |
| 消费者 rebalance 怎么办？ | 调大 `max.poll.interval.ms`；消费逻辑在 poll 内完成；幂等键兜底 |
| outbox 和 Kafka 什么关系？ | outbox 是落地机制——本地事务写待发送表，派发器以批次号原子认领整批发 Kafka |

---

## 7. 接口性能优化

### 7.1 慢接口治理：利特尔法则反推限流

**事故**：网关扩容到 5 实例能扛 2500 并发，几分钟后后端 DB 被打死。

**反推过程**：

| 步 | 推导 | 结果 |
|----|------|------|
| 1 | 2500 并发 × 10% 在途慢请求 = 250 在途 | 需 250 个 DB 连接 → 连接池耗尽 |
| 2 | DB 100 连接 ÷ 0.3s ≈ 333 QPS 理论上限；×0.7 利用率 ≈ 230 QPS 安全吞吐 | 取 60% 水位，放行 200 QPS |
| 3 | 200 ÷ 5 实例 | 40 QPS/实例 |
| 4 | 在途 = 40 × 0.3s = 12 | 接口级限流 40 QPS/实例 + 连接池 20 |
| 5 | 5 实例 × 20 连接 = 100 < `max_connections` 200 | 留运维余量 100 |
| 6 | 缓存命中率 ≥ 90% → 回源 ≤ 20 QPS | DB 真实负载极低 |

### 7.2 读接口缓存分级（五判据）

> 依据：[`04-读接口缓存判断方法`](../03-网关/midservice/04-读接口缓存判断方法.md) §三

| 判据 | 判断方法 | 结论 |
|------|---------|------|
| 1. 是读还是写 | 协议语义 / 是否触发后端写 | 写协议绝不缓存；只考虑读 |
| 2. QPS 高不高 | 流量埋点聚合，按协议号排 QPS | 低频读加缓存收益低，只处理 Top N 高频 |
| 3. 命中率高不高 | 数据变更频率 + 参数空间 | 变更慢 + 参数空间小 → 命中率高 → 值得；变更快/参数空间巨大 → 不划算 |
| 4. 穿透贵不贵 | 后端 RT（DB 慢查询 vs Redis 快查） | 后端是 DB/撮合（贵）→ 缓存收益高；后端已是 Redis（便宜）→ 收益低 |
| 5. 一致性能不能容忍 | 业务能否接受秒级/分钟级旧值 | 配置/公告能容忍 → 可缓存；资金余额/持仓强一致 → 不做或极短 TTL |

### 7.3 首页性能优化（5s → 2s）

| 优化 | 做法 | 效果 |
|------|------|------|
| 静态资源上 CDN | JS/CSS/图片走 CDN | 减少源站带宽 |
| 按角色拆分工程 | 不同角色加载不同 chunk | 首屏只加载核心框架 |
| 路由懒加载 | `import()` 动态 import | 首屏不加载非当前路由代码 |
| 接口拆分 | N 合一 → 按需并行请求 | 首页接口从串行等待改为并行 |
| 读接口加缓存 | 五判据分级加缓存 | 减少 DB 压力 |

### 7.4 追问预案

| 追问 | 答 |
|------|-----|
| 限流数值怎么定？ | 利特尔法则 + DB 安全吞吐反推，不是拍脑袋 |
| 查询接口能不能异步削峰？ | 不能——查询是同步语义，只能靠隔离 + 限流 + 缓存；异步削峰只适用于写入/通知类 |
| 超时怎么逐层递减？ | 网关 1s > 后端 800ms > DB 500ms——外层比内层短会造成"外层已超时、内层还在打 DB" |

---

## 8. 分布式事务落地：outbox 实现细节

### 8.1 待发送表设计

```sql
CREATE TABLE pending_dispatch (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    biz_no VARCHAR(64) NOT NULL COMMENT '业务单号',
    target_system VARCHAR(32) NOT NULL COMMENT '目标系统：资金/仓单/...',
    biz_action VARCHAR(32) NOT NULL COMMENT '业务动作',
    idempotent_key VARCHAR(128) NOT NULL COMMENT '幂等键：biz_no + target_system + biz_action',
    status TINYINT NOT NULL DEFAULT 0 COMMENT '0待发送 1发送中 2成功 3待重试 4待人工 5已闭环',
    retry_count INT DEFAULT 0 COMMENT '已尝试次数',
    next_dispatch_time DATETIME COMMENT '下次可派发时间（阶梯退避落地点）',
    last_error VARCHAR(512) COMMENT '最近失败原因',
    batch_no VARCHAR(64) COMMENT '派发批次号',
    claim_time DATETIME COMMENT '认领时间',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_status_next (status, next_dispatch_time),
    INDEX idx_idempotent (idempotent_key)
) ENGINE=InnoDB;
```

### 8.2 派发批次号：多实例安全

**核心**：异步线程每扫描一批，先取全局唯一批次号，再一条 UPDATE 原子认领整批。

```sql
-- 原子认领整批
UPDATE pending_dispatch
SET status = 1, batch_no = #{batchNo}, claim_time = NOW()
WHERE status = 0
  AND next_dispatch_time <= NOW()
ORDER BY next_dispatch_time
LIMIT 100;
```

**为什么需要批次号**：多实例同时扫同一张表，没有批次号认领只能逐条竞争——A 捞了记录 1、3，B 捞了 2、4，谁发了谁没发说不清。有了批次号，认领变成一次批量 UPDATE，天然互斥。

### 8.3 阶梯退避重试

| 重试次数 | 退避间隔 | 累计等待 |
|---------|---------|---------|
| 1 | 1s | 1s |
| 2 | 2s | 3s |
| 3 | 4s | 7s |
| 4 | 8s | 15s |
| 5 | 16s | 31s |
| N | 2^N s | 上限 N 次后熔断转人工 |

**熔断条件**：重试次数超限 → 状态转「待人工」→ 告警推送运营 + 界面端手动重试。

### 8.4 追问预案

| 追问 | 答 |
|------|-----|
| outbox 为什么不用 MQ 事务消息？ | 我们的跨系统一致性走 outbox（本地事务 + 待发送表 + 派发器原子认领），不依赖 MQ 事务消息 |
| 一条下游一条记录为什么？ | 两个下游进度互不阻塞——合并在一条记录里，资金成功仓单失败时这条记录到底算成功还是失败？ |
| 成功记录怎么清理？ | 归档策略在设计时就写进方案——写多读多的表不做清理会无限膨胀 |

---

## 9. 代码质量与工程实践

### 9.1 Sonar 静态扫描

**已落地**（简历口径：Sonar 静态扫描已接入 CI）。以下为**建议阈值**，具体数值以团队实际配置为准：

| 规则 | 建议阈值 | 理由 |
|------|---------|------|
| 复杂度 | 单方法 ≤ 15 | 复杂度高 = 分支多 = 难测试 = 易出 bug |
| 重复率 | ≤ 3% | 重复代码 = 改一处漏一处 |
| 单元测试覆盖 | 核心 Service ≥ 60% | 不是覆盖率崇拜，是核心逻辑必须可测 |
| 空 catch | 禁止 | 吞异常 = 排障时找不到根因 |

### 9.2 自研 jar 包合规检测

**我们自研的检测工具**（Sonar 补充）：

| 检测项 | 规则 | 理由 |
|--------|------|------|
| 事务注解 | `@Transactional` 必须配 `rollbackFor` | 默认只对 RuntimeException 回滚，受检异常不回滚 |
| Redis 锁 | `finally` 必须 `delete` 锁 | 不释放锁 = 死锁 |
| 日志规范 | 禁止 `e.printStackTrace()` | 走日志框架，带异常堆栈 |
| 幂等键 | 写操作必须有幂等键 | 防重复提交 |

### 9.3 技术债台账

**我们的做法**：每迭代留 20% 带宽偿还技术债，每笔债挂责任人与档期。

| 债 | 现状 | 偿还计划 |
|----|------|---------|
| 网关不区分协议（通道资源平权） | Tomcat 共享线程池，慢协议拖死快协议 | 触发条件命中后做分域线程池 |
| 全链路追踪（traceId） | 有指标没链路，P0 未实施 | P0 两周：网关生成 traceId → 全链路透传 → 日志 JSON 化 → ES 查询 |
| 单实例无 HA（视频网关） | ZLM/转码全挂则全站断流 | 双实例 + 按设备分片 + 设备重连到备用 |

### 9.4 追问预案

| 追问 | 答 |
|------|-----|
| Sonar 扫描规则怎么定？ | 复杂度 ≤ 15、重复率 ≤ 3%、核心 Service 覆盖率 ≥ 60%、禁止空 catch；自研补充事务/锁/日志/幂等检测 |
| 技术债怎么管理？ | 每迭代 20% 带宽偿还，每笔债挂责任人与档期；触发条件命中再排期，不提前优化 |

---

## 10. 依据指针

| 要查什么 | 去哪 |
|---------|------|
| 选型决策（为什么选这个不选那个） | [`04-技术选型决策手册`](./04-技术选型决策手册.md) |
| 排查方法论与命令链 | [`../../03-问题排查/14-Java架构师实战排障手册`](../03-问题排查/14-Java架构师实战排障手册.md) |
| 网关与高并发面试口径 | [`../../00-面试计划/05-网关与高并发`](../../../00-面试计划/05-网关与高并发.md) |
| 一致性与异构 | [`../../00-面试计划/06-一致性与异构`](../../../00-面试计划/06-一致性与异构.md) |
| JVM 与线上排查 | [`../../00-面试计划/07-JVM与线上排查`](../../../00-面试计划/07-JVM与线上排查.md) |
| 跨系统调用一致性方案 | [`../04-异构与一致性/03-Java服务跨系统调用一致性方案`](../04-异构与一致性/03-Java服务跨系统调用一致性方案.md) |
| 网关性能数值基线 | [`../../03-问题排查/11-网关扩容打穿DB-性能开发规范`](../03-问题排查/11-网关扩容打穿DB-性能开发规范.md) |
| 读接口缓存判断方法 | [`../03-网关/midservice/04-读接口缓存判断方法`](../03-网关/midservice/04-读接口缓存判断方法.md) |
| Kafka 重复投递排查 | [`../../03-问题排查/16-Kafka重复投递导致短信站内信重复-排查与治理`](../03-问题排查/16-Kafka重复投递导致短信站内信重复-排查与治理.md) |
| 技术问答速查（八股层） | [`../../00-面试计划/08-技术问答速查`](../../../00-面试计划/08-技术问答速查.md) |

---

*最后更新：2026-12-02（删除 MyBatis 章节，替换为 JDBC 数据访问实践）*
