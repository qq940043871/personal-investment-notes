# MinerU 源码修改记录 — 面试文档

> **定位**：公司项目（ai-rag-dify）中直接修改 MinerU 开源项目源码的实证记录。
> **保密边界**：只讲方法论和修改思路，不暴露具体业务文档内容。
> **飞书原文档**：`pipeline表格ocr识别调整vlm识别`（2025-07-10，hasWhere 修改）

---

## 1. 背景：为什么要改 MinerU 源码

MinerU 的 pipeline 后端用 **RapidTableModel**（基于传统 OCR）做表格识别，对**扫描件和复杂表格**还原度差：
- 表格线被识别成文字、单元格合并错误、数值与显示值不一致
- 多栏排版时表格跨栏被拆散

而 MinerU 的 **VLM 后端**用多模态大模型直接"看"表格，精度高但太重（每次都加载 VLM 模型）。

**目标**：在 pipeline 后端里加一个开关，让表格识别可以按需走 OCR（RapidTableModel）或 VLM，不用改配置文件、不用换后端。

---

## 2. 修改的文件

**唯一文件**：`mineru/backend/pipeline/batch_analyze.py`

---

## 3. 三处修改

### 修改 1：BatchAnalyze 类初始化 — 加 VLM 开关 + 延迟初始化

**原始代码：**
```python
class BatchAnalyze:
    def __init__(self, model_manager, batch_ratio: int, formula_enable, table_enable,
                 enable_ocr_det_batch: bool = True):
        self.table_model = model_manager.get_table_model()
```

**修改后：**
```python
class BatchAnalyze:
    def __init__(self, model_manager, batch_ratio: int, formula_enable, table_enable,
                 enable_ocr_det_batch: bool = True, use_vlm_table: bool = False):
        self.use_vlm_table = use_vlm_table
        self.vlm_predictor = None  # 延迟初始化
        self.table_model = model_manager.get_table_model()
```

**设计要点：**
- `use_vlm_table: bool = False` — 默认关闭，**向后兼容**，不影响原有调用方
- `vlm_predictor = None` — 延迟初始化，不是每个文档都有表格，不加载就省显存
- `table_model` 保留 — 两条路线共存，开关切换

---

### 修改 2：新增 `get_vlm_predictor()` — 按需加载 VLM 模型

```python
def get_vlm_predictor(self):
    """获取VLM预测器（延迟初始化，只在真正需要表格识别时才加载）"""
    if self.vlm_predictor is None:
        self.vlm_predictor = self.vlm_model_singleton.get_model(
            backend="transformers",
            # ... 其他参数
        )
    return self.vlm_predictor
```

**设计要点：**
- **延迟初始化（Lazy Loading）**：VLM 模型大（几 GB），不是每个文档都含表格，避免每次启动都加载
- **单例模式**：`vlm_model_singleton` 保证整个进程只加载一次，多文档复用
- `backend="transformers"` — 指定 HuggingFace Transformers 后端

---

### 修改 3：表格识别调用处 — 条件路由

**原始代码：**
```python
table_result = self.table_model.predict(table_image)
```

**修改后：**
```python
if self.use_vlm_table:
    vlm = self.get_vlm_predictor()
    table_result = vlm.predict(table_image)  # VLM 识别
else:
    table_result = self.table_model.predict(table_image)  # OCR 识别
```

**核心逻辑：** 扫描件/复杂表格走 VLM（准），电子版标准表格走 OCR（快），一个布尔开关切换。

---

## 4. 能力维度（面试官追问方向）

| 维度 | 体现 |
|------|------|
| **读懂第三方源码** | 能定位到 `batch_analyze.py` 是表格识别入口，理解 `BatchAnalyze` 类的生命周期 |
| **最小侵入修改** | 加参数默认 False，不改原有调用链路，向后兼容 |
| **性能意识** | 延迟初始化 + 单例模式，避免 VLM 模型每次加载 |
| **架构设计** | 两条路线共存（OCR / VLM），通过开关切换而非硬替换 |
| **接口契约对齐** | VLM 预测器的 `predict()` 接口与 RapidTableModel 对齐，上层调用代码零改动 |

---

## 5. 面试叙事线（30 秒版）

> 我直接修改了 MinerU 的 pipeline 后端源码，改动在 `batch_analyze.py`，做了三件事：
> 1. 在 `BatchAnalyze.__init__` 里加了 `use_vlm_table` 开关和 `vlm_predictor` 的延迟初始化，默认 False 保证向后兼容；
> 2. 新增 `get_vlm_predictor()` 方法，用单例模式按需加载 VLM 模型，没表格的文档不加载，省显存；
> 3. 在表格识别调用处加了条件路由——`use_vlm_table=True` 走 VLM 预测器（多模态大模型直接"看"表格，精度高），`False` 走原来的 RapidTableModel（传统 OCR，快）。
>
> 解决的问题是：RapidTableModel 对扫描件和复杂表格还原度差，VLM 能直接理解表格语义但太重。通过开关让用户按需选择，不用改配置文件。

---

## 6. 关联：01-minerU-block 完整链路

本次源码修改是 `01-minerU-block` 目录中完整 RAG 文档预处理链路的一环：

```
PDF/扫描件
  │  ⓿ MinerU 解析 (00_ / 00b_) ← 本源码修改在此环节
  │     三通路：CLI本地 → HTTP自建服务 → mineru.net云端
  │     页级路由：抽样判扫描件→vlm / 电子版→pipeline
  │     结构归一化：补H1/H2/H3、去页眉页脚
  ▼
原始 Markdown (_norm.md)
  │  ① 预埋 @@ 子分段标记 (02_)
  ▼
带 @@ 标记的 md
  │  ② 按 @!@ 切片 + 补回标题 (01_)
  ▼
切片 md
  │  ③ 灌 Dify (08_ / GUI)
  │     父分段 @!@ max_tokens=2000
  │     子分段 @@ max_tokens=500
  │     hybrid_search + bge-reranker-v2-m3 top_k=8
  ▼
Dify 知识库（层级分段）
```

质量门禁（A/B/C 三层）保证解析和检索质量：
- **A 层**：解析保真（字符比、目录对齐、页覆盖、表格公式完整性）
- **B 层**：分片合法（标题完整、token 不超限、代码块配对）
- **C 层**：检索准确性（Recall/Precision/MRR/nDCG）
