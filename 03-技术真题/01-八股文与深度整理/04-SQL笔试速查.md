# SQL 笔试速查（海寻 · 2026-12-04 笔试专用）

> 定位：笔试不是背八股，是**手写**。本文只收「高频骨架 + 场景实战 + 简答速记」，明早过一遍即可。
> 完整八股题库看 `03-MySQL面试题深度整理.md`，本文不重复。

---

## 目录

- [一、手写 SQL 高频骨架（背骨架，不背题面）](#一-手写-sql-高频骨架背骨架不背题面)
  - [1. 多表连接 + 分组统计（出现率最高）](#1-多表连接--分组统计出现率最高)
  - [2. 子查询三种写法（同一个需求，三种姿势）](#2-子查询三种写法同一个需求三种姿势)
  - [3. CASE WHEN（条件聚合 + 行转列，笔试常客）](#3-case-when条件聚合--行转列笔试常客)
  - [4. 窗口函数（MySQL 8+；老版本问一句"怎么不用窗口函数写"）](#4-窗口函数mysql-8-老版本问一句怎么不用窗口函数写)
  - [5. 去重两种含义（别混）](#5-去重两种含义别混)
  - [6. 日期与时间](#6-日期与时间)
- [二、场景实战题（带表结构 + 答案）](#二-场景实战题带表结构--答案)
  - [题 1 · 每部门工资第二高](#题-1-每部门工资第二高)
  - [题 2 · 连续登录 ≥3 天的用户（经典高难题）](#题-2-连续登录-3-天的用户经典高难题)
  - [题 3 · 次日留存率](#题-3-次日留存率)
  - [题 4 · 每个用户最近一条订单](#题-4-每个用户最近一条订单)
  - [题 5 · 慢查询优化（简答也要写步骤）](#题-5-慢查询优化简答也要写步骤)
- [三、简答速记（笔试常以选择/填空出现）](#三-简答速记笔试常以选择填空出现)
- [四、考场策略（比多会一道题更值钱）](#四-考场策略比多会一道题更值钱)
- [五、跨库差异速查（本文主体按 MySQL 写；换库只改这几处）](#五-跨库差异速查本文主体按-mysql-写换库只改这几处)

---

## 一、手写 SQL 高频骨架（背骨架，不背题面）

### 1. 多表连接 + 分组统计（出现率最高）

```sql
SELECT u.id, u.name,
       COUNT(o.id)        AS order_cnt,
       SUM(o.amount)      AS total
FROM users u
LEFT JOIN orders o ON o.user_id = u.id
WHERE o.status = 'PAID'          -- 过滤条件位置决定语义，别随手放
GROUP BY u.id, u.name            -- 非聚合列必须全写上
HAVING total > 1000              -- 对聚合结果过滤，放 WHERE 里直接错
ORDER BY total DESC;
```

### 2. 子查询三种写法（同一个需求，三种姿势）

```sql
-- IN：子查询结果集驱动
SELECT p.name FROM products p
WHERE p.id IN (SELECT product_id FROM orders WHERE status='PAID');

-- EXISTS：外表逐行探测，命中即停，适合"有/没有"判断
SELECT d.name FROM dept d
WHERE EXISTS (SELECT 1 FROM emp e
              WHERE e.dept_id = d.id AND e.salary > 10000);

-- 标量子查询：每行取一个聚合值
SELECT e.name,
       (SELECT MAX(salary) FROM emp WHERE dept_id = e.dept_id) AS dept_max
FROM emp e;
```

### 3. CASE WHEN（条件聚合 + 行转列，笔试常客）

```sql
-- 条件聚合：一列算出多列
SELECT user_id,
       SUM(CASE WHEN status='PAID'   THEN amount ELSE 0 END) AS paid,
       SUM(CASE WHEN status='REFUND' THEN amount ELSE 0 END) AS refund
FROM orders GROUP BY user_id;

-- 行转列（pivot）
SELECT user_id,
       SUM(CASE WHEN month='2026-01' THEN amount ELSE 0 END) AS m01,
       SUM(CASE WHEN month='2026-02' THEN amount ELSE 0 END) AS m02
FROM orders GROUP BY user_id;
```

### 4. 排名 / TopN / 环比（经典子查询版，兼容 MySQL 5.x）

```sql
-- 分组排名：数出"比自己大的行数"，+1 即名次（并列同名次）
SELECT e1.id, e1.name, e1.salary,
       (SELECT COUNT(*) FROM emp e2
        WHERE e2.dept_id = e1.dept_id AND e2.salary > e1.salary) + 1 AS rnk
FROM emp e1;

-- 分组取 TopN：子查询先筛出"每组前几名"，再取明细
SELECT * FROM emp e
WHERE (SELECT COUNT(*) FROM emp e2
       WHERE e2.dept_id = e.dept_id AND e2.salary > e.salary) < 3
ORDER BY dept_id, salary DESC;

-- 环比（自连接：拿"上一行"）
SELECT b.month, b.amount, p.amount AS prev_month
FROM monthly_sales b
LEFT JOIN monthly_sales p
       ON p.month = DATE_SUB(b.month, INTERVAL 1 MONTH);
```

> 库是 MySQL 8+ 时可用 `ROW_NUMBER()/DENSE_RANK()` 更简洁，但笔试写经典版最稳——**不知道笔试环境版本时，经典子查询永远不会错**。

### 5. 去重两种含义（别混）

```sql
-- 结果去重
SELECT DISTINCT user_id FROM logs;

-- 分组取"一行"：配合聚合
SELECT user_id, MAX(create_time) AS last_login
FROM logs GROUP BY user_id;
```

### 6. 日期与时间

```sql
SELECT DATE(create_time)                      -- 截到天
     , DATE_FORMAT(create_time, '%Y-%m')      -- 截到月
     , DATEDIFF(NOW(), created_at)            -- 相差天数
     , DATE_SUB(create_time, INTERVAL 7 DAY)  -- 往前推
FROM orders;
```

---

## 二、场景实战题（带表结构 + 答案）

**表 `employee(id, name, dept_id, salary)`**

### 题 1 · 每部门工资第二高

```sql
SELECT dept_id, MAX(salary) AS second_salary
FROM employee e1
WHERE salary < (SELECT MAX(salary) FROM employee e2
                WHERE e2.dept_id = e1.dept_id)
GROUP BY dept_id;
-- 原理：排除"本部门最高工资"后，剩下的最大值就是第二高
-- 追问：并列第二怎么算？MAX 天然去重并列；若要并列都返回，
--       把 MAX 改成"排除所有比它大的"——直接用子查询排除 e2.salary > e1.salary 的所有行
```

**表 `login_log(user_id, login_date)`**

### 题 2 · 连续登录 ≥3 天的用户（经典高难题）

```sql
SELECT DISTINCT a.user_id
FROM login_log a
JOIN login_log b ON b.user_id = a.user_id
                AND b.login_date = DATE_ADD(a.login_date, INTERVAL 1 DAY)
JOIN login_log c ON c.user_id = a.user_id
                AND c.login_date = DATE_ADD(a.login_date, INTERVAL 2 DAY);
-- 原理：a、b、c 三行日期连续 = 存在连续 3 天；DISTINCT 去重
-- 追问：要输出"连续段起止日 + 天数"？→ 自连接配 MIN/MAX 分组；或 MySQL 8+ 用日期减 ROW_NUMBER() 分组法
```

### 题 3 · 次日留存率

```sql
SELECT DATE_FORMAT(d.login_date, '%Y-%m') AS day,
       COUNT(DISTINCT CASE WHEN d2.user_id IS NOT NULL THEN d.user_id END) * 100.0
       / COUNT(DISTINCT d.user_id) AS next_day_rate
FROM login d
LEFT JOIN login d2
       ON d2.user_id = d.user_id
      AND d2.login_date = DATE_ADD(d.login_date, INTERVAL 1 DAY)
GROUP BY day;
```

### 题 4 · 每个用户最近一条订单

```sql
SELECT * FROM orders o
WHERE order_time = (SELECT MAX(order_time)
                    FROM orders WHERE user_id = o.user_id);
-- 窗口函数版更稳：ROW_NUMBER() OVER (PARTITION BY user_id ORDER BY order_time DESC) 取 rn=1
```

### 题 5 · 慢查询优化（简答也要写步骤）

1. 加索引：WHERE / JOIN / ORDER BY 的列，联合索引最左前缀，等值在前范围在后
2. 索引列上别套函数：`WHERE DATE(create_time)=...` → 改范围 `create_time >= ? AND < ?`
3. 小表驱动大表（INNER JOIN 让优化器决定；LEFT JOIN 左表必须小）
4. 深分页改游标：`LIMIT 1000000,10` → 记住上一页最大 ID，`WHERE id > ? LIMIT 10`
5. 延迟关联：分页仍走覆盖索引拿 ID，再回表取整行

---

## 三、简答速记（笔试常以选择/填空出现）

| 考点 | 一句话答案 |
|---|---|
| 联合索引最左前缀 | `(a,b,c)` 相当于 a、(a,b)、(a,b,c) 三个索引；`WHERE b=?` 走不了；范围列之后的列失效 |
| 回表 / 覆盖索引 | 二级索引存主键，取整行要回聚簇索引；查询列全在索引里则免回表（Extra: `Using index`） |
| EXPLAIN 看什么 | `type`（至少 range，理想 ref/eq_ref）、`key`、`rows`、`Extra`（filesort / temporary / Using index condition） |
| 隔离级别 | RU / RC / RR / Serializable；MySQL 默认 RR；RC 无间隙锁，死锁更少 |
| MVCC 一句话 | 读不加锁，undo 版本链 + ReadView 挑可见版本；RR 下 ReadView 在事务第一次读时生成 |
| 锁 | 行锁 + 间隙锁防幻读（RC 无间隙锁）；死锁 = 两事务互等，InnoDB 主动回滚代价小的一方 |
| 索引失效姿势 | 函数包索引列、隐式类型转换（字符串列传数字）、`LIKE '%x'` 前缀通配、OR 两边不全有索引 |
| GROUP BY 坑 | 非聚合列必须出现在 GROUP BY 里；HAVING 过滤聚合、WHERE 过滤行 |

---

## 四、考场策略（比多会一道题更值钱）

1. **先扫全卷**，把会的先写掉——笔试按题给分，不按顺序给分。
2. **表结构抄准**：字段名拼错 = 0 分，题干给的表结构一个字都别改。
3. **GROUP BY 别偷懒**：SELECT 里的非聚合列全部列进 GROUP BY。
4. **NULL 先想清楚**：`COUNT(col)` 不数 NULL、`SUM` 忽略 NULL、`!=` 不匹配 NULL（用 `<>` 且注意 NULL 行被过滤）。
5. **写不完写思路**：场景题写出 SQL 骨架 + 关键一步，阅卷按步骤给分。
6. 手写要**工整**：缩进对齐，阅卷 30 秒扫一眼，糊成一团的答案再好也吃亏。

---

## 五、跨库差异速查（本文主体按 MySQL 写；换库只改这几处）

> SELECT / JOIN / GROUP BY / HAVING / 子查询 / CASE WHEN / 窗口函数 / WITH CTE —— **全部是标准 SQL**，MySQL 8+、PostgreSQL、SQL Server、Oracle 通用。
> 只有日期函数和分页是各家方言。

| 能力 | MySQL | PostgreSQL | SQL Server |
|---|---|---|---|
| 日期往前推 | `DATE_SUB(x, INTERVAL 7 DAY)` | `x - INTERVAL '7 days'` | `DATEADD(day, -7, x)` |
| 相差天数 | `DATEDIFF(a, b)`（a-b） | `a - b` | `DATEDIFF(day, b, a)`（参数顺序反） |
| 截到月 | `DATE_FORMAT(x, '%Y-%m')` | `TO_CHAR(x, 'YYYY-MM')` | `FORMAT(x, 'yyyy-MM')` |
| 分页 | `LIMIT 1000000, 10` | `LIMIT 10 OFFSET 1000000` | `OFFSET 1000000 ROWS FETCH NEXT 10 ROWS ONLY` |
| GROUP BY 非聚合列 | 宽松（ONLY_FULL_GROUP_BY 关掉就放行） | 直接报错 | 直接报错 |

**明日动作**：笔试前问一句 HR「笔试用什么数据库？」——问到了就把本文 §一§二里的 `DATE_SUB/DATE_FORMAT/DATEDIFF/LIMIT` 按上表替换，其余照写。
