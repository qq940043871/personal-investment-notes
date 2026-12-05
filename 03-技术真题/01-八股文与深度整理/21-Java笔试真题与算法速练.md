# Java 笔试基础速练（基础岗 · 2026-12-04 整理）

> 定位：基础岗笔试 = 选择题 + 简答题 + 手写简单代码。本文按「题目 + 代码 + 常错 + 原理」体例整理易错点，考前把**常错**部分过一遍即可。
> 原理详解见 `01-Java面试题深度整理.md`，本文不重复。

---

## 一、继承与多态（重灾区）

**1. 属性不多态，方法才多态**

```java
class A { int x = 1; int f() { return 1; } static int g() { return 1; } }
class B extends A { int x = 2; int f() { return 2; } static int g() { return 2; } }
A a = new B();
// a.x → 1，a.f() → 2，a.g() → 1
```

**常错**：以为全部走子类。
**原理**：字段是隐藏、静态方法按声明类型绑定，只有实例方法重写才走虚方法表（动态分派）。

**2. 重载看左边，重写看右边**

`A obj = new B();` 传给重载的 `f(A)` / `f(B)`，调的是 `f(A)`。

**常错**：以为按实际对象类型选重载。
**原理**：重载是编译期按声明类型选；重写才是运行期按实际对象选。顺带坑：`f(null)` 选参数类型最具体的那个。

**3. 父类构造器里别调可重写方法**

父类构造器中调用被子类重写的方法时，子类字段还没初始化，拿到的是 0 / null。

**常错**：以为子类字段已经赋好值。
**原理**：执行顺序是「父类构造器 → 子类字段初始化 → 子类构造器」，调重写方法时子类字段还是默认值。

**4. private 方法"重写"不了**

子类写同名同参方法只是新方法，加 `@Override` 直接编译报错，也不具备多态。

**原理**：private / static / final 三者都不参与重写（静态方法叫"隐藏"不叫重写）。

---

## 二、自增与运算符

**5. `i = i++` 白忙一场**

```java
int i = 0;
i = i++;   // i 还是 0
```

**原理**：`i++` 先把旧值 0 存起来，再把 i 改成 1，最后赋值把存起来的 0 写回去。

**6. `i++ + ++i` 与 `i+++++i`**

```java
int i = 1;
int j = i++ + ++i;   // j = 4，i = 3
```

**原理**：从左到右，`i++` 取 1（i→2），`++i` 先加到 3 再取 3。
而 `i+++++i` 按最长匹配切成 `(i++)++ + i`，编译直接报错；`i+++j` 才是合法的 `i++ + j`。

---

## 三、final 家族 & "最终返回值"

**7. final 锁的是引用，不是对象**

```java
final List<String> l = new ArrayList<>();
l.add("x");             // 合法
l = new ArrayList<>();  // 编译报错
```

**常错**：说成"final 变量不可变"。
**原理**：final 锁的是引用不能再指向别的对象，对象本身照样能改。

**8. finally 改变量 ≠ 改返回值**

```java
static int f() { int i = 1; try { return i; } finally { i = 2; } }  // 返回 1
static int g() { try { return 1; } finally { return 2; } }           // 返回 2
```

**原理**：try 里的 return 已经把返回值确定并暂存，finally 改局部变量不影响它；但 finally 里写 return 会直接覆盖，还会吞掉异常——**别在 finally 里 return**。

**9. finalize 别再背了**

**常错**：答"GC 前一定会调用"。
**原理**：JDK 9 起已标记废弃，不保证执行时机、不保证一定执行；资源关闭一律用 try-with-resources。

---

## 四、Java 基础高频（同频高错三连）

**10. `==` 与 Integer 缓存**

```java
Integer a = 127, b = 127; a == b   // true（-128~127 缓存）
Integer a = 128, b = 128; a == b   // false
```

**原理**：IntegerCache 缓存 -128~127（上限可调），超出范围各自装箱是新对象。包装类比较一律用 `equals`。

**11. Java 只有值传递**

传对象传的是「引用值的副本」：方法内 `list.add()` 看得见，但 `list = new ArrayList<>()` 改不到外面的变量。

**原理**：Java 没有引用传递，栈上传的永远是值的副本。

**12. `==` 与 `equals`**

`==` 比引用地址；`equals` 默认也比地址（Object 实现），String 重写为比内容。重写 equals 必须同时重写 hashCode，否则 HashMap 按 hashCode 分桶，equals 相等的对象永远查不到。

**13. String 为什么不可变**

final 类 + 私有数组不暴露修改方法。好处：字符串常量池可复用省内存、天然线程安全、hashCode 可缓存（适合做 HashMap 的 key）。`new String("a")` 创建 2 个对象（常量池 1 个 + 堆 1 个）。

**14. StringBuilder vs StringBuffer**

前者快但非线程安全；后者 synchronized 线程安全。循环拼接用 StringBuilder，别用 `+`。

**15. 异常体系**

Error 不捕获；checked 异常编译期强制处理，unchecked（RuntimeException）不强制。`throw` 抛出一个实例；`throws` 声明方法可能抛出。

---

## 五、集合

**16. HashMap 的 put 流程**

计算 hash → `(n-1)&hash` 定位桶 → 桶空直接放 → 有则链表尾插 → 链表 ≥8 且容量 ≥64 树化 → key 重复覆盖 → 超过 threshold（容量×0.75）扩容翻倍。

**常错**：链表到 8 就树化——还要容量 ≥64，否则先扩容。

**17. ArrayList 扩容**

默认容量 10，满时扩为 1.5 倍（`Arrays.copyOf` 复制整段）。

**18. ArrayList vs LinkedList**

前者随机访问 O(1)；后者头尾插入 O(1)。实际几乎总用 ArrayList（内存连续、CPU 缓存友好）。

**19. HashMap 线程安全吗**

不安全。JDK7 头插并发扩容成环死循环；JDK8 尾插解决死循环但仍有数据丢失。线程安全用 ConcurrentHashMap。

**20. ConcurrentHashMap**

JDK8 用 CAS + synchronized 锁桶头节点；**不支持 null key/value**（并发下无法区分"不存在"与"值为 null"）。

**21. fail-fast**

ArrayList 迭代中结构性修改抛 ConcurrentModificationException。遍历时删元素用迭代器自己的 `remove`，或先复制一份再遍历。

---

## 六、并发

**22. volatile**

保证可见性 + 禁止重排，**不保证原子性**。`volatile int i; i++` 照样错（读-改-写三步）。

**常错**：以为 volatile 能替代 synchronized 做原子操作。
**原理**：它只管"写了对别人立刻可见"和"不让编译器/CPU 乱序"，不管"操作本身是不是一步完成"。

**23. sleep vs wait**

sleep 不释放锁；wait 释放锁，且必须在 synchronized 块内调用。

**24. 线程状态**

BLOCKED 等 synchronized 锁；WAITING 等 wait/join/park 无限等待；TIMED_WAITING 带超时（sleep/wait(timeout)/join(timeout)）。

**25. 线程池执行流程**

提交任务 → 核心未满建核心线程 → 核心满入队 → 队列满建非核心线程到最大 → 再满走拒绝策略。

**常错**：以为任务来了先建最大线程——核心线程优先，队列满了才扩。

---

## 七、JVM / Spring

**26. JDK8 变化**

永久代 → 元空间 Metaspace（本地内存），避免永久代大小固定难调、Full GC 频繁。

**27. String 常量池位置**

JDK7 起在堆中（JDK6 还在方法区/永久代）。

**28. 类加载顺序**

加载 → 验证 → 准备（静态变量分配内存设零值）→ 解析 → 初始化（执行 `<clinit>`，静态赋值 + 静态代码块）。

**29. Spring 高频**

Bean 默认单例且非懒加载（启动即创建）；`@Autowired` byType 优先、`@Resource` byName 优先；有接口 → JDK 动态代理，无接口 → CGLIB；`@Transactional` 失效三场景：自调用（this 不走代理）、方法非 public、异常被 try-catch 吞掉。

---

## 八、手写代码题（默写级别）

### 1. 单例模式（DCL + volatile）

```java
public class Singleton {
    private static volatile Singleton instance;
    private Singleton() {}
    public static Singleton getInstance() {
        if (instance == null) {                    // 第一次检查
            synchronized (Singleton.class) {
                if (instance == null) {            // 第二次检查
                    instance = new Singleton();
                }
            }
        }
        return instance;
    }
}
```

### 2. 生产者消费者（wait / notify）

```java
public class ProducerConsumer {
    private final Queue<Integer> queue = new LinkedList<>();
    private final int capacity = 10;

    public synchronized void produce(int val) throws InterruptedException {
        while (queue.size() == capacity) wait();   // 满则等待
        queue.offer(val);
        notifyAll();
    }

    public synchronized int consume() throws InterruptedException {
        while (queue.isEmpty()) wait();            // 空则等待
        int val = queue.poll();
        notifyAll();
        return val;
    }
}
```

### 3. 简易 LRU 缓存（LinkedHashMap 一行搞定）

```java
public class LRUCache<K, V> extends LinkedHashMap<K, V> {
    private final int capacity;
    public LRUCache(int capacity) {
        super(capacity, 0.75f, true);   // true = 按访问顺序
        this.capacity = capacity;
    }
    @Override
    protected boolean removeEldestEntry(Map.Entry<K, V> eldest) {
        return size() > capacity;       // 超容量淘汰最老的
    }
}
```

---

## 九、简单常考算法（基础岗就考这些）

### 1. 两数之和（哈希表）

```java
public int[] twoSum(int[] nums, int target) {
    Map<Integer, Integer> map = new HashMap<>();
    for (int i = 0; i < nums.length; i++) {
        int complement = target - nums[i];
        if (map.containsKey(complement)) {
            return new int[]{map.get(complement), i};
        }
        map.put(nums[i], i);
    }
    return new int[]{};
}
```
时间 O(n)，空间 O(n)。

### 2. 反转链表（双指针）

```java
public ListNode reverseList(ListNode head) {
    ListNode prev = null, cur = head;
    while (cur != null) {
        ListNode next = cur.next;   // 存后继
        cur.next = prev;            // 反转指针
        prev = cur;                 // prev 前移
        cur = next;                 // cur 前移
    }
    return prev;
}
```
时间 O(n)，空间 O(1)。

### 3. 有效的括号（栈）

```java
public boolean isValid(String s) {
    Deque<Character> stack = new ArrayDeque<>();
    Map<Character, Character> pair = Map.of(')', '(', ']', '[', '}', '{');
    for (char c : s.toCharArray()) {
        if (pair.containsValue(c)) stack.push(c);          // 左括号入栈
        else if (stack.isEmpty() || stack.pop() != pair.get(c))
            return false;                                   // 右括号查栈顶
    }
    return stack.isEmpty();
}
```
时间 O(n)，空间 O(n)。

### 4. 爬楼梯（动态规划入门）

```java
public int climbStairs(int n) {
    if (n <= 2) return n;
    int a = 1, b = 2;               // f(1), f(2)
    for (int i = 3; i <= n; i++) {
        int c = a + b;              // f(i) = f(i-1) + f(i-2)
        a = b; b = c;
    }
    return b;
}
```
时间 O(n)，空间 O(1)。

### 5. 合并两个有序数组（双指针）

```java
public void merge(int[] nums1, int m, int[] nums2, int n) {
    int i = m - 1, j = n - 1, k = m + n - 1;
    while (i >= 0 && j >= 0) {          // 从后往前填
        nums1[k--] = (nums1[i] > nums2[j]) ? nums1[i--] : nums2[j--];
    }
    while (j >= 0) nums1[k--] = nums2[j--];
}
```
时间 O(m+n)，空间 O(1)。

---

## 十、考场策略

1. 选择题快过，不确定的标记回头再看。
2. 手写题先写方法签名和思路注释，再写实现——没写完也有分。
3. 算法题末尾补一行"时间 O(n) 空间 O(1)"，白送的分。
4. 手写代码注意 `null` 检查和数组越界。
