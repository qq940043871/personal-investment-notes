# 14 · MinerU 源码级 PDF 解析链路（2025.06 / 2.0.6）

> **定位**：本文回答"**一份 PDF 进来，MinerU 在代码里到底做了什么、在哪一行做了什么**"。
> 与 [`04-关键步骤/02-政策文件PDF解析深度问题与解法.md`](./04-关键步骤/02-政策文件PDF解析深度问题与解法.md) 分工：**12 讲"哪里会坏、怎么补"，14 讲"代码怎么跑、为什么这么设计"**。12 是病历，14 是解剖图。
>
> **覆盖范围**：2.0.x 是**双后端**——`pipeline`（**六模型**流水线：五个解析模型 + 一个阅读顺序模型，§二–§五）与 `vlm`（单 0.9B 多模态模型，§六）。两条路内部实现不共享一行代码，只在 `pdf_info` 这层产物契约上对齐。**只讲 pipeline 等于只讲了一半**，所以 §六 是完整展开的，不是附录。
>
> 🔴 **2026-12-06 更正**：上一版写"五个模型""阅读顺序靠几何规则"，**两处都错**。第六个模型是 **LayoutReader（LayoutLMv3）**，在 `mineru/utils/block_sort.py` 里用独立单例加载，不在 `MineruPipelineModel` 里——读 `model_init.py` 一份文件永远看不到。几何（XY-Cut）只是**一页超过 200 行时的兜底**。§3.1 与 §4.5 已按源码重写。
>
> **版本锚点**：`mineru` 2.0.6（2025-06-20），tag `mineru-2.0.6-released`。这是本项目 2025.06 选型期的实际版本，包名刚从 `magic-pdf` 改成 `mineru`（2.0.0，2025-06-13）。
> **源码来源**：GitHub `opendatalab/MinerU` 该 tag 实拉，函数名 / 文件名 / 字段名均按源码原样记录，未做改写。
>
> ⚠️ **一个必须分清的事**：本文记的是 **2.0.6**。4.x 已把 `pipeline`/`vlm` 双后端改成 `flash`/`basic`/`standard`/`advanced` 四档质量，并改用 `docvortex.middle` 协议 2.0 —— **拿 4.x 的目录结构套本文会全线对不上**。讲"我们当时怎么解析"只说 2.0.x。

---

## 〇、30 秒答辩口径

> "MinerU 2.0 的 pipeline 后端本质是**六个模型串成的一条流水线**，不是一个端到端大模型：DocLayoutYOLO 出版面框，YOLOv8 做公式检测、Unimernet 做公式识别，PaddleOCR 做文字，SLANet+ 出表格 HTML，最后还有一个 **LayoutReader（LayoutLMv3）专管阅读顺序**。
>
> 它的关键设计是**先统一成一份 `middle.json` 块树，再从块树派生出 markdown 和 content_list 两种视图**——所以下游无论要人读的 md 还是要程序读的 json，读的都是同一份中间态，不会两套逻辑各说各话。
>
> 这条链路的命门在中间态组装那一步：阅读顺序由 `sort_blocks_by_bbox` 调 LayoutReader 出行序（**一页超过 200 行才降级成 XY-Cut 几何排序**）、文本靠 `txt_spans_extract` 从 PDF 文本层抽 span、表格和公式被 `cut_image_and_table` 截成图同时保留 HTML/LaTeX。**表格和公式的"双轨"不是我们加的，是 MinerU 原生就长这样。**"

**如果追问 VLM，口径换成这段：**

> "另一条路是 vlm 后端，只有一个 0.9B 的多模态模型 `MinerU2.0-2505-0.9B`。它**不输出 JSON，输出的是一串带特殊 token 的文本**——`<|box_start|>坐标<|box_end|><|ref_start|>类型<|ref_end|><|md_start|>内容<|md_end|>`，坐标还是 1000×1000 归一化的，代码里靠一条正则拆成块。
>
> 它比 pipeline 强的地方很关键：**阅读顺序是模型生成顺序，零额外模型、无行数上限**。pipeline 虽然也有模型级排序（LayoutReader），但那是**事后补的一个 133M 排序模型**，而且一页超过 200 行就降级成几何——前者是"原生"，后者是"补课"。跨栏段落写不完时模型还会吐 `<|txt_contd|>`，代码见到就把下一块并进来——这是 pipeline 的 `sort_blocks_by_bbox` 做不到的语义级续接。
>
> 弱的地方也实在：`discarded_blocks` 是硬编码的空数组，**页眉页脚不丢**；`max_new_tokens` 截断后正则匹配不到闭合块，**静默丢块不报错**；content_list 里公式**没有原图轨**。而且 prompt 里几乎什么都没写——user prompt 就 `Document Parsing:` 四个字，能力是微调进权重的。"

---

## 一、总览：一次 `mineru -p x.pdf -o out` 到底跑了什么

```
mineru CLI
 └─ mineru/cli/client.py              # argparse → do_parse
     └─ mineru/cli/common.py :: do_parse()
         │
         ├─ ① convert_pdf_bytes_to_bytes_by_pypdfium2()   # 按 -s/-e 裁页
         │
         ├─ ② backend == "pipeline" ?
         │   ├─ pipeline_doc_analyze()                    # backend/pipeline/pipeline_analyze.py
         │   │    └─ BatchAnalyze.__call__()              # backend/pipeline/batch_analyze.py
         │   │         ├─ layout_model.batch_predict()    # DocLayoutYOLO
         │   │         ├─ mfd_model.batch_predict()       # YOLOv8 公式检测
         │   │         ├─ mfr_model.batch_predict()       # Unimernet 公式识别
         │   │         ├─ ocr_model.text_detector...      # PaddleOCR 文本
         │   │         └─ table_model.predict()           # RapidTable → HTML
         │   │
         │   ├─ ③ result_to_middle_json()                 # backend/pipeline/model_json_to_middle_json.py
         │   │    └─ page_model_info_to_page_info()       # 块树组装（本文重点）
         │   │
         │   └─ ④ union_make(pdf_info, MM_MD / CONTENT_LIST)
         │        └─ pipeline_middle_json_mkcontent.py
         │
         ├─ backend == "vlm-*" ?                          # §六 完整展开
         │   ├─ vlm_doc_analyze()                         # backend/vlm/vlm_analyze.py
         │   │    ├─ load_images_from_pdf(dpi=200)        # 整页转图（不读文本层）
         │   │    ├─ predictor.batch_predict()            # 0.9B 多模态，逐页 forward
         │   │    └─ result_to_middle_json()              # backend/vlm/token_to_middle_json.py
         │   │         └─ token_to_page_info()            # 特殊 token → para_blocks
         │   └─ vlm_union_make(pdf_info, ...)             # backend/vlm/vlm_middle_json_mkcontent.py
         │
         └─ ⑤ 落盘
```

### 1.1 产物清单（`prepare_env` 定的目录结构）

输出根目录下 `{pdf名}/{parse_method}/`，其中 `parse_method` 是 `auto` / `ocr` / `txt` / `vlm`：

| 文件 | 内容 | 谁在用 |
|---|---|---|
| `{name}.md` | 人读的 Markdown | 人工复核、下游切分 |
| `{name}_content_list.json` | 按阅读顺序平铺的块数组 | **程序消费主入口**（我们统计表格/公式数就靠它） |
| `{name}_middle.json` | 层级块树 + bbox | 需要几何坐标、做二次加工时用 |
| `{name}_model.json` | 原始模型输出（未组装） | 排障：到底是模型没检出还是组装丢了 |
| `{name}_layout.pdf` | 版面框可视化 | 人眼验证版面检测对不对 |
| `{name}_span.pdf` | span 框可视化 | 人眼验证文字框准不准 |
| `{name}_origin.pdf` | 裁剪后的原始 PDF | 对齐页码 |
| `images/*.jpg` | 表格/公式/图片截图 | 双轨里的"原图轨" |

**vlm 后端的产物差异**（`common.py` 的 else 分支）：

| 项 | pipeline | vlm |
|---|---|---|
| 输出子目录 | `{name}/auto` / `ocr` / `txt/` | `{name}/vlm/`（`parse_method` 被硬置为 `"vlm"`） |
| 模型裸输出 | `_model.json`（结构化） | **`_model_output.txt`**（原始 token 串，纯文本） |
| `_span.pdf` | 有 | **没有**（`f_draw_span_bbox = False` 强制关闭） |
| 其余 `.md` / `_content_list.json` / `_middle.json` / `_layout.pdf` / `images/` | 有 | 有，同名同结构 |

> 💡 **为什么 vlm 一定关 span 可视化**：`draw_span_bbox` 遍历的是 `page['preproc_blocks']`（`draw_bbox.py:254`），而 vlm 的 `page_info` **只有 `para_blocks`**，压根没有 `preproc_blocks` —— 不关就 `KeyError`。这不是"没做"，是"做不了"。
> 而 `draw_layout_bbox` 遍历的是 `page['para_blocks']`（`draw_bbox.py:81`），两个后端都有，所以 `_layout.pdf` 照常输出。

> 💡 **排障顺序就藏在这张表里**：结果不对时，先看 `_layout.pdf`（版面检出没有）→ 再看 `_model.json`（vlm 后端是 `_model_output.txt`，模型给没给对类别）→ 再看 `_middle.json`（组装有没有丢）→ 最后看 `.md`（渲染有没有错）。**跳过前两步直接改 prompt/换模型，是最常见的白费功夫。**

---

## 二、第 0 步：先判"这份 PDF 要不要 OCR"

```python
# pipeline_analyze.py :: doc_analyze
if parse_method == 'auto':
    if classify(pdf_bytes) == 'ocr':
        _ocr_enable = True
elif parse_method == 'ocr':
    _ocr_enable = True
```

`classify()` 在 `mineru/utils/pdf_classify.py`，判的是**这份 PDF 有没有可用的文本层**——有文本层走"抽文本 + 只对局部做 OCR"，没有就走全页 OCR。

这个判定直接决定后面 `txt_spans_extract` 走哪条路：

```python
# model_json_to_middle_json.py
if ocr_enable:
    pass                                  # 文本已在 OCR 阶段填好
else:
    spans = txt_spans_extract(page, spans, page_pil_img, scale, all_bboxes, all_discarded_blocks)
```

**这是本项目"页级路由"的祖师爷**。我们在 `00b_mineru_pdf_parse.py::probe_pdf()` 里自己又做了一遍，判据是 `chars_per_page >= 50 → pipeline`，理由是 MinerU 的 `classify` 是**整份文档一个结论**，而政策文件经常是"正文电子版 + 附件扫描件"混排，必须按页判。

---

## 三、核心一：六个模型怎么串（`BatchAnalyze.__call__`）

这一段是整条链路的物理核心。源码顺序不可颠倒，因为后一步依赖前一步的产出。

> ⚠️ **"六个"不是笔误**。`BatchAnalyze` 里跑的是五个解析模型；第六个 LayoutReader 不在这个函数里，而在 §4.5 的 `sort_blocks_by_bbox` 里被调用。**两处分开加载，所以按功能数容易漏。**

### 3.1 模型清单（`model_init.py` + `block_sort.py` 实拉）

| 角色 | 类 | 权重路径（`ModelPath` 常量） |
|---|---|---|
| 版面检测 | `DocLayoutYOLOModel` | `models/Layout/YOLO/doclayout_yolo_docstructbench_imgsz1280_2501.pt` |
| 公式检测（MFD） | `YOLOv8MFDModel` | `models/MFD/YOLO/yolo_v8_ft.pt` |
| 公式识别（MFR） | `UnimernetModel` | `models/MFR/unimernet_hf_small_2503` |
| OCR | `PytorchPaddleOCR` | `models/OCR/paddleocr_torch`（`PP-OCRv4_server_rec_doc` 默认档） |
| 表格识别 | `RapidTableModel`（`model_type='slanet_plus'`） | `models/TabRec/SlanetPlus/slanet-plus.onnx` |
| **阅读顺序** | `LayoutLMv3ForTokenClassification` | `models/ReadingOrder/layout_reader` |

前五个由 `AtomModelSingleton` 单例持有，`MineruPipelineModel` 在初始化时按 `formula_config.enable` / `table_config.enable` 决定要不要加载公式和表格模型。

**第六个为什么单独一份**：

```python
# mineru/utils/block_sort.py —— 另一个单例，另一个类
class ModelSingleton:          # 注意：不是 AtomModelSingleton
    def get_model(self, model_name):
        if model_name not in self._models:
            self._models[model_name] = model_init(model_name=model_name)
        return self._models[model_name]

if model_name == 'layoutreader':
    model = LayoutLMv3ForTokenClassification.from_pretrained(layoutreader_model_dir)
    # 本地没有 → fallback 到 HF 'hantian/layoutreader'
```

> ✅ **README 原文印证**（`README_zh-CN.md` 0.9.0 更新日志）：
> "重构排序模块代码，使用 layoutreader 进行阅读顺序排序，确保在各种排版下都能实现极高准确率"
>
> 💡 **离线部署必踩**：`layout_reader` 也在 `PDF-Extract-Kit-1.0` 仓库里（`models/ReadingOrder/layout_reader`）。只下"看得见的五个"会漏这一份，首跑就去连 HF。

> ⚠️ **这就是"纯 CPU 能跑"的真相**：六个都是小模型（最大的 LayoutReader 是 LayoutLMv3-base 量级，其余更小），加起来显存需求低。也解释了为什么 pipeline 后端"不容忍幻觉但复杂排版会崩"——**判别式模型没有语义理解，只有分类 + 几何**。

### 3.2 执行顺序（源码顺序，不能乱）

```python
# 1) 版面检测：整页出框
images_layout_res += self.model.layout_model.batch_predict(layout_images, YOLO_LAYOUT_BASE_BATCH_SIZE)

# 2) 公式检测 + 公式识别（先检框，再识别框内内容）
if self.formula_enable:
    images_mfd_res = self.model.mfd_model.batch_predict(images, MFD_BASE_BATCH_SIZE)
    images_formula_list = self.model.mfr_model.batch_predict(images_mfd_res, images, batch_size=...)
    for image_index in range(len(images)):
        images_layout_res[image_index] += images_formula_list[image_index]

# 3) 按版面类别把框拆成两堆：要 OCR 的 / 要表格识别的
ocr_res_list, table_res_list, single_page_mfdetrec_res = get_res_list_from_layout_res(layout_res)

# 4) OCR（det → 排序 → 合并 → 用公式位置修正 → 识别）
ocr_res = ocr_model.text_detector.batch_predict(batch_images, batch_size)
dt_boxes_sorted = sorted_boxes(dt_boxes)
dt_boxes_merged = merge_det_boxes(dt_boxes_sorted)
dt_boxes_final  = update_det_boxes(dt_boxes_merged, adjusted_mfdetrec_res)   # ← 关键
ocr_result_list = get_ocr_result_list(ocr_res, useful_list, ocr_enable, new_image, lang)

# 5) 表格识别：裁剪图 → HTML
html_code, table_cell_bboxes, logic_points, elapse = table_model.predict(table_img)
table_res_dict['table_res']['html'] = html_code
```

### 3.3 三个必须讲清的细节

**① `update_det_boxes` 用公式框修正文字框**

OCR 的检测框会把公式区域也框进去，导致公式被当成文字识别成乱码。所以流程是：先 MFD 检出公式框 → OCR 出文字框 → **把与公式框重叠的文字框切掉** → 再识别。

这就是为什么 `get_adjusted_mfdetrec_res(...)` 要把公式框坐标按裁剪偏移换算——**裁剪图上的坐标必须映射回原页坐标，否则切错位置**。

**② OCR 按「语言 + 分辨率」双分组批处理**

```python
lang_groups = defaultdict(list)          # 先按语言分
resolution_groups = defaultdict(list)    # 再按 (h,w) 向上取整到 32 的倍数分
target_h = ((max_h + 32 - 1) // 32) * 32
padded_img = np.ones((target_h, target_w, 3), dtype=np.uint8) * 255
padded_img[:h, :w] = img
```

为什么要 padding？因为 PaddleOCR 的 det 是 CNN，**一批里尺寸必须一致**。这不是优化，是硬约束。

**③ 低置信度文本降级：`category_id` 15 → 16**

```python
layout_res_item['text']  = ocr_text
layout_res_item['score'] = float(f"{ocr_score:.3f}")
if ocr_score < OcrConfidence.min_confidence:
    layout_res_item['category_id'] = 16      # OcrText(15) → LowScoreText(16)
```

`CategoryId` 全表（`enum_class.py` 实拉）：

| 值 | 含义 | 值 | 含义 |
|---|---|---|---|
| 0 | Title | 9 | InterlineEquationNumber_Layout |
| 1 | Text | 13 | InlineEquation |
| 2 | Abandon | 14 | InterlineEquation_YOLO |
| 3 | ImageBody | 15 | OcrText |
| 4 | ImageCaption | 16 | **LowScoreText** |
| 5 | TableBody | 101 | ImageFootnote |
| 6 | TableCaption | | |
| 7 | TableFootnote | | |
| 8 | InterlineEquation_Layout | | |

**低分文本没有被丢弃，只是换了类别**——后面组装时会进 `discarded_blocks`，仍保留在 `middle.json` 里。这个设计对我们有用：**被降级的块可以按页码捞回来人工复核**。

---

## 四、核心二：中间态组装（`result_to_middle_json`）

这是**整条链路最容易出错、也最值得讲**的一段。输入是五个解析模型的裸输出（一堆带 bbox 的框，阅读顺序要到 ⑨ 才由第六个模型补上），输出是一棵有层级、有阅读顺序的块树。

### 4.1 七个阶段

```
page_model_info_to_page_info()
 ├─ ① MagicModel 分类取块
 │     get_discarded / get_text_blocks / get_title_blocks
 │     get_equations / get_imgs / get_tables
 ├─ ② process_groups() 给图/表配 caption / footnote
 ├─ ③ 文本图判定（ratio > 0.25 → 当文本处理）
 ├─ ④ prepare_block_bboxes() 汇总所有 bbox
 ├─ ⑤ span 清洗三连
 │     remove_outside_spans
 │     remove_overlaps_low_confidence_spans
 │     remove_overlaps_min_spans
 ├─ ⑥ txt_spans_extract() 或 OCR 结果填充
 ├─ ⑦ fill_spans_in_blocks(阈值 0.4 / 0.5) → fix_block_spans
 ├─ ⑧ cut_image_and_table() 截图落盘
 ├─ ⑨ sort_blocks_by_bbox() 阅读顺序
 │     └─ LayoutReader 出行序 → 块序取中位数（超 200 行退化 XY-Cut）
 └─ ⑩ make_page_info_dict() 出 page_info
```

### 4.2 阶段③：图片还是文本，靠面积比判

```python
if span['type'] == 'text' and calculate_overlap_area_in_bbox1_area_ratio(span['bbox'], block['bbox']) > 0.7:
    span_in_block_list.append(span)
...
ratio = spans_area / block_area
if ratio > 0.25 and ocr_enable:
    block.pop('group_id', None)
    text_blocks.append(block)      # 当文本块处理
else:
    img_body_blocks.append(block)  # 当图片块处理
```

**为什么要有这一步**：版面模型经常把"一页全是字的扫描页"整页判成 `ImageBody`。如果直接当图片，整页文字就没了。所以用"框内文字 span 面积占比 > 25%"把它救回文本。

> ⚠️ **这个阈值 0.25 是硬编码的经验值**。政策文件的盖章页、红头页正好卡在这个边界上——红头被当图片丢掉，或盖章页被当文本 OCR 出一堆乱码，根都在这里。

### 4.3 阶段⑥：文本从哪来（两条完全不同的路）

| 路径 | 条件 | 做法 |
|---|---|---|
| **抽文本层** | `ocr_enable == False` | `txt_spans_extract(page, spans, ...)` 用 pymupdf 从 PDF 文本层抽字符 + 坐标，再和版面框对齐 |
| **用 OCR 结果** | `ocr_enable == True` | 前面 OCR 阶段已把 `text` 写进 `layout_res`，这里直接跳过 |

**这就是"电子版 PDF 解析快、扫描件慢"的根因**：电子版走的是字符级抽取（毫秒级），扫描件走的是 CNN 检测 + 识别（秒级/页）。

**也是"字段静默丢失"的根因**：`txt_spans_extract` 是按字符坐标对齐的，跨栏、上下标、行内公式都会让字符错位——丢了几个字，字符保真度还是 0.99，门禁查不出来（详见 12 篇 §3.2）。

### 4.4 阶段⑧：截图落盘（双轨的物理来源）

```python
for span in spans:
    if span['type'] in [ContentType.IMAGE, ContentType.TABLE, ContentType.INTERLINE_EQUATION]:
        span = cut_image_and_table(span, page_pil_img, page_img_md5, page_index, image_writer, scale=scale)
```

**一句话**：表格、公式、图片这三类，**既保留结构化文本（HTML/LaTeX），又截一张原图存到 `images/`**。截图这一步就发生在这里，不是后加的。

这解释了 12 篇的核心结论"双轨不是二选一"——**代码里就是两个字段同时写**：

```python
# content_list 里同一条 table 记录
{
  "type": "table",
  "img_path": "images/xxx.jpg",              # 原图轨
  "table_body": "<html><table>...</table></html>",  # 结构化轨
  "table_caption": [...], "table_footnote": [...], "page_idx": 5
}
```

### 4.5 阶段⑨：阅读顺序是 LayoutReader 模型，几何只是兜底

> 🔴 **这一节上一版写错了**。原文写"`sort_blocks_by_bbox` 是纯几何规则：先按 y 坐标分栏带，再按 x 排序"——**这是 1.x 的行为，2.0.6 早就不是了**。

```python
# mineru/utils/block_sort.py :: sort_blocks_by_bbox()
line_height = get_line_height(blocks)                    # ① 全页行高中位数
sorted_bboxes = sort_lines_by_model(blocks, ...)         # ② LayoutReader 出行序
blocks = cal_block_index(blocks, sorted_bboxes)          # ③ 块序 = 行序中位数
blocks = revert_group_blocks(blocks)
sorted_blocks = sorted(blocks, key=lambda b: b['index']) # ④ 按 index 重排
```

**四步拆开看**：

| 步骤 | 做什么 | 关键细节 |
|---|---|---|
| ① `get_line_height` | 取全页行高**中位数** | 用中位数不用均值，抗大标题干扰；拿不到就默认 10 |
| ② `sort_lines_by_model` | 把每块切成**虚拟行**（`insert_lines_into_block`）→ 坐标归一化到 1000×1000 → `model(**inputs).logits` → `parse_logits` | `x_scale = 1000.0 / page_w`，越界坐标会被钳到页面内并打 warning |
| ③ `cal_block_index` | 块的 `index` = 它所有行 `index` 的**中位数** | 块跨栏时中位数决定归属，比取最小/最大稳 |
| ④ 重排 | `sorted(key=lambda b: b['index'])` | 到这一步才有"阅读顺序" |

**唯一的降级条件**：

```python
if len(page_line_list) > 200:   # 注释写"layoutreader 最高支持 512 line"
    return None                 # → cal_block_index 走 xycut 分支
```

> ⚠️ **注释与代码不一致**：注释说 512，判断是 `> 200`。**以代码为准**。超过 200 行的页面（密集政策正文页很容易超）**静默降级到几何排序，不报错、不提示**——这是"同一种版式，有的页顺序对、有的页顺序错"的根因，也是排障时最容易怀疑到别处去的地方。

**XY-Cut 兜底做了什么**（`mineru/model/reading_order/xycut.py`，纯 `numpy` + `cv2`，无模型）：

```python
def recursive_xy_cut(boxes, indices, res):
    # 向 y 轴投影 → 切出横带 → 每带内按 x 投影 → 递归到不可切
```

递归投影切分：先按 y 投影找空白间隔切横带，再在每条横带内按 x 投影切竖列，切不动为止。**这是 1.x 的主力算法，2.0.6 里降级成了"超 200 行时的备胎"。**

> 💡 **这个更正改变 pipeline vs vlm 的对比结论**：
> - 旧说法（错）：pipeline 靠几何、vlm 靠语义；
> - 新说法（对）：**pipeline 也有模型级阅读顺序，只是"事后补一个排序模型 + 200 行上限"；vlm 的顺序是生成时自带的，零额外模型、无上限。**
>
> 所以 vlm 的优势不是"有语义而 pipeline 没有"，而是**"顺序不需要单独一遭、也不受行数约束"**。这个区别在面试里很值钱——说错第一版会被追到"那 LayoutReader 是干嘛的"。

> ⚠️ **多栏 + 跨栏图表仍然是死穴**，只是原因变了：不是"没有排序模型"，而是**排序模型只看行级 bbox，跨栏的长段落会被切成两截独立排序**，且超过 200 行直接退化。这才是"复杂版式要走 VLM"的真实理由。

### 4.6 阶段⑩：`page_info` 的最终形状

```python
{
  'preproc_blocks': blocks,          # 组装好的块（含 lines → spans）
  'page_idx': page_id,
  'page_size': [page_w, page_h],
  'discarded_blocks': discarded_blocks,   # 页眉页脚/低分文本/水印
}
```

`middle_json` 顶层：

```python
{
  "pdf_info": [ page_info, ... ],
  "_backend": "pipeline",
  "_version_name": __version__
}
```

**注意字段名从 `preproc_blocks` 变成 `para_blocks`**：`para_split(middle_json["pdf_info"])` 做段落合并后，块被重组成 `para_blocks`。所以 `union_make` 里读的是：

```python
paras_of_layout = page_info.get('para_blocks')    # ← 不是 preproc_blocks
```

**这是个真实的坑**：直接读 `middle.json` 想拿块，读 `preproc_blocks` 拿到的是**未合并的行级块**，读 `para_blocks` 才是段落级。两个都在文件里，名字很像。

> ⚠️ **但这条坑只对 pipeline 成立。** vlm 后端的 `page_info` 里**根本没有 `preproc_blocks`**，它一步就出 `para_blocks`（见 §6.9）。所以"读哪个字段"这件事必须先知道后端是哪个——`middle_json["_backend"]` 就是干这个用的。

### 4.7 后置 OCR 与 LLM 辅助标题

组装完之后还有两步：

1. **后置 OCR**：`span` 里带 `np_img` 的（即没有文本层、又没在 OCR 阶段处理的）批量再识别一次，置信度低于阈值就 `content = ''`、`score = 0.0`。**注意这里是置空，不是删 span**——所以会出现"块存在但内容为空"，下游切分时就是空块。
2. **`llm_aided_title`**：可选，用 LLM 优化标题层级。默认关闭，开了会引入外部调用。

---

## 五、核心三：从块树派生两种视图（`union_make`）

```python
# pipeline_middle_json_mkcontent.py
def union_make(pdf_info_dict, make_mode, img_buket_path=''):
    for page_info in pdf_info_dict:
        paras_of_layout = page_info.get('para_blocks')
        if make_mode in [MakeMode.MM_MD, MakeMode.NLP_MD]:
            page_markdown = make_blocks_to_markdown(paras_of_layout, make_mode, img_buket_path)
            output_content.extend(page_markdown)
        elif make_mode == MakeMode.CONTENT_LIST:
            for para_block in paras_of_layout:
                para_content = make_blocks_to_content_list(para_block, img_buket_path, page_idx)
                if para_content:
                    output_content.append(para_content)
```

**同一棵块树，两个消费函数，互不影响**——这是 MinerU 最值得抄的设计。

### 5.1 Markdown 视图的映射规则

| `BlockType` | Markdown 输出 |
|---|---|
| `TEXT` / `LIST` / `INDEX` | `merge_para_with_text(block)` 纯段落 |
| `TITLE` | `'#' * title_level + ' ' + text`，`title_level` 上限 4、下限 0 |
| `INTERLINE_EQUATION` | 有 `content` → `$$...$$`；无 `content` → `![](img_buket_path/图片路径)` |
| `IMAGE` | `![](路径)` + caption 在前 / footnote 在后（顺序取决于有无 footnote） |
| `TABLE` | 优先 `span['latex']`，其次 `span['html']`；都没有就 `![](路径)` |

> ⚠️ **`NLP_MD` 模式会直接丢掉 `IMAGE` 和 `TABLE`**（`if mode == MakeMode.NLP_MD: continue`）。我们默认用 `MM_MD`，否则表格全没。

### 5.2 `merge_para_with_text` 里的三个坑

```python
# ① 全角转半角（只转字母数字）
span['content'] = full_to_half(span['content'])

# ② 行内公式包 $，行间公式包 $$ 并换行
elif span_type == ContentType.INLINE_EQUATION:
    content = f"{inline_left_delimiter}{span['content']}{inline_right_delimiter}"
elif span_type == ContentType.INTERLINE_EQUATION:
    content = f"\n{display_left_delimiter}\n{span['content']}\n{display_right_delimiter}\n"

# ③ 中日韩不加空格，西文加空格；西文行尾连字符要去掉
if block_lang in ['zh', 'ja', 'ko']:
    para_text += content
else:
    if __is_hyphen_at_line_end(content):
        para_text += content[:-1]     # 去掉行尾 "-"
```

**坑①**：`full_to_half` 只转 `FF21-FF3A` / `FF41-FF5A` / `FF10-FF19`，**不转中文标点**。所以 `〔2015〕9号` 里的 `〔〕` 不会被转成 `[]`——这是好事，但下游正则必须按全角写。

**坑③**：`detect_lang(block_text)` 是**逐块判语言**。中英混排的块会被判成 `zh`，于是英文单词之间不加空格，输出变成 `thepolicyfile`。政策文件里中英混排的条款标题正好踩这个。

### 5.3 `content_list` 的字段表（下游对接就靠它）

| `type` | 字段 |
|---|---|
| `text` | `text`，标题额外带 `text_level` |
| `equation` | `img_path`、`text`（LaTeX）、`text_format: "latex"` |
| `image` | `img_path`、`img_caption[]`、`img_footnote[]` |
| `table` | `img_path`、`table_body`（HTML 或 LaTeX）、`table_caption[]`、`table_footnote[]` |

全部带 `page_idx`。**没有 `table_id`、没有 `bbox`**（bbox 只在 `middle.json` 里）——这就是 12 篇说的"跨页续表是两个没有共同 ID 的孤儿"的**源码级证据**：`make_blocks_to_content_list` 里压根没有生成 ID 的代码。

---

## 六、第二条路：VLM 后端（`mineru/backend/vlm/`）

> 上一版这里只有一张 6 行对照表——**等于没写**。VLM 不是 pipeline 的"降级替代"，它是**另一条完整实现**：不同的模型、不同的输入、不同的中间表示、不同的排序依据。产物只在 `pdf_info` 这一层对齐。

### 6.0 一句话概括

pipeline 是「**五个解析模型 + 一个阅读顺序模型（LayoutReader）**」；vlm 是「**一个 0.9B 多模态模型 + 一套特殊 token 协议**」。两条路在 `do_parse` 里就分叉，往后**不共享一行代码**，直到 `pdf_info` 重新汇合。

### 6.1 分叉点：`do_parse` 的 else 分支

```python
# mineru/cli/common.py :: do_parse
if backend == "pipeline":
    ...                                    # §三–§五 那套
else:
    if backend.startswith("vlm-"):
        backend = backend[4:]              # vlm-transformers → transformers
    f_draw_span_bbox = False               # ← 强制关掉 span 可视化
    parse_method = "vlm"                   # ← 决定输出子目录名
    for idx, pdf_bytes in enumerate(pdf_bytes_list):
        middle_json, infer_result = vlm_doc_analyze(
            pdf_bytes, image_writer=image_writer, backend=backend, server_url=server_url)
        pdf_info = middle_json["pdf_info"]
        md_content_str = vlm_union_make(pdf_info, f_make_md_mode, image_dir)
```

CLI 只认四个值（`client.py` 的 `click.Choice`）：

| `-b` 值 | 剥前缀后 | 实际 predictor | 说明 |
|---|---|---|---|
| `pipeline` | — | 六模型流水线（5 解析 + 1 排序） | CPU 可跑 |
| `vlm-transformers` | `transformers` | `HuggingfacePredictor` | 最通用，逐页串行 |
| `vlm-sglang-engine` | `sglang-engine` | `SglangEnginePredictor` | 快，内置 sglang server |
| `vlm-sglang-client` | `sglang-client` | `SglangClientPredictor` | 要配 `-u <server_url>` |

**三个 vlm 后端的差别只在"怎么跑模型"，不在"怎么解析"**——`token → 块树` 那段逻辑三者完全共用。换后端不改产物，这是 `BasePredictor` 抽象的价值。

> ⚠️ `common.py` 末尾 `__main__` 里还写着 `backend='vlm-huggingface'`，但剥完前缀是 `huggingface`，`get_predictor` 只认 `transformers / sglang-engine / sglang-client`，这行会直接抛 `Unsupported backend: huggingface`。**是没跟着 CLI 一起改的调试残留，别照抄。**

### 6.2 唯一的模型

```python
# mineru/utils/enum_class.py :: ModelPath
vlm_root_hf        = "opendatalab/MinerU2.0-2505-0.9B"
vlm_root_modelscope = "OpenDataLab/MinerU2.0-2505-0.9B"
```

模型类是 `Mineru2QwenForCausalLM`（`mineru/model/vlm_hf_model/`），Qwen2-VL 架构改的：

```python
# hf_predictor.py :: __init__
self.tokenizer = AutoTokenizer.from_pretrained(model_path)
self.model = Mineru2QwenForCausalLM.from_pretrained(model_path, low_cpu_mem_usage=True, **kwargs)
vision_tower = self.model.get_model().vision_tower
self.image_processor = vision_tower.image_processor
```

**0.9B，比 pipeline 六个模型加起来还小**，但它是一个统一模型——出的是"块 + 类型 + 内容 + 顺序"的完整结构，不是六个模型的中间结果拼接。官方 README 的原话是"参数不足 1B，解析精度超越 72B 级 VLM"。

### 6.3 推理入口：`vlm_analyze.doc_analyze`

```python
# mineru/backend/vlm/vlm_analyze.py
def doc_analyze(pdf_bytes, image_writer, predictor=None, backend="transformers",
                model_path=None, server_url=None):
    if predictor is None:
        predictor = ModelSingleton().get_model(backend, model_path, server_url)
    images_list, pdf_doc = load_images_from_pdf(pdf_bytes)          # dpi=200
    images_base64_list = [d["img_base64"] for d in images_list]
    results = predictor.batch_predict(images=images_base64_list)
    middle_json = result_to_middle_json(results, images_list, pdf_doc, image_writer)
    return middle_json, results
```

三个必须注意的点：

**① `load_images_from_pdf(dpi=200)` —— 它不读文本层**

```python
# mineru/utils/pdf_image_tools.py
def load_images_from_pdf(pdf_bytes, dpi=200, start_page_id=0, end_page_id=None):
```

pipeline 是"文本层 + 局部 OCR"，vlm 是"整页渲染成图，全靠看"。dpi 决定细节上限：**200dpi 下小字号会糊**——政策文件附件里的表格常用小五号甚至六号字，这是 vlm 在中文公文上最实际的短板。

**② `ModelSingleton` 按三元组缓存**

```python
key = (backend, model_path, server_url)
if key not in self._models:
    self._models[key] = get_predictor(backend=backend, model_path=model_path, server_url=server_url)
```

同一进程里换 `server_url` 会**重新加载模型**。批处理时别在循环里改 `-u`，否则每份文件重载一次 0.9B。

**③ HF 后端的 `batch_predict` 是假的批**

```python
# hf_predictor.py :: batch_predict
for prompt, image in tqdm(zip(prompts, images), total=len(images), desc="Predict"):
    output = self.predict(image, prompt, ...)      # 逐页串行，一次一张
```

一页一次 forward，**没有 batch 维度**。真批处理要上 `sglang-engine`。这是"vlm 慢"的第一个原因，第二个是 `do_sample=False` 的纯贪心必须把 16384 token 吐完。

### 6.4 prompt 是什么？——几乎什么都没有

```python
# mineru/backend/vlm/base_predictor.py
DEFAULT_SYSTEM_PROMPT = ("A conversation between a user and an LLM-based AI assistant. "
                         "The assistant gives helpful and honest answers.")
DEFAULT_USER_PROMPT = "Document Parsing:"

def build_prompt(self, prompt: str) -> str:
    if prompt.startswith("<|im_start|>"):
        return prompt
    if not prompt:
        prompt = DEFAULT_USER_PROMPT
    return (f"<|im_start|>system\n{self.system_prompt}<|im_end|>"
            f"<|im_start|>user\n\n{prompt}<|im_end|>"
            f"<|im_start|>assistant\n")
```

**system prompt 是一句通用的"你是个有帮助的助手"，user prompt 就 `Document Parsing:` 四个字。** 没有版面指令、没有表格规则、没有公式要求、没有 JSON schema、没有 few-shot。

这说明一件事：**解析能力是微调进权重的，不是 prompt 出来的。**

> 💡 想让它"多认几张表"改 prompt 完全无效——只能换模型或加后处理。这条和 [`../个人储备/13-大模型能力是怎么炼出来的-训练机制与配置开关对照.md`](../个人储备/13-大模型能力是怎么炼出来的-训练机制与配置开关对照.md) 里"能力来自后训练、不来自配置"是同一个结论在解析层的实证。

> 📌 源码里还留着一段被注释掉的实验：在 prompt 末尾硬拼 `<|box_start|>` 强迫模型出框（`build_prompt` 里 `# if "Document OCR" in prompt:` 那段）。最终没用——微调后模型自己就会稳定出框，不需要 prompt 兜。

### 6.5 生成参数：几乎是贪婪解码

```python
DEFAULT_TEMPERATURE          = 0.0
DEFAULT_TOP_P                = 0.8
DEFAULT_TOP_K                = 20
DEFAULT_REPETITION_PENALTY   = 1.0
DEFAULT_PRESENCE_PENALTY     = 0.0
DEFAULT_NO_REPEAT_NGRAM_SIZE = 100
DEFAULT_MAX_NEW_TOKENS       = 16384

do_sample = (temperature > 0.0) and (top_k > 1)      # temperature=0 → False
```

| 参数 | 值 | 意味着什么 |
|---|---|---|
| `temperature` | `0.0` | **纯贪心**。同一份 PDF 跑两次结果一致，门禁可复现 |
| `no_repeat_ngram_size` | `100` | 100-gram 内禁止重复，防模型陷入复读；代价是长表格里真重复的单元格内容可能被压 |
| `max_new_tokens` | `16384` | 一页最多 1.6 万 token。**密排页 + 大表格可能被截断** |
| `repetition_penalty` | `1.0` | 等于不惩罚（1.0 是中性值） |
| `presence_penalty` | `0.0` | 不启用（且 HF 后端注释写明 `not supported by hf`） |

> ⚠️ **截断 = 静默丢块**，这是 vlm 后端最阴的一个失败模式：`MagicModel` 的正则要求块必须以 `<|md_end|>` 或 `<|im_end|>` 闭合，被 `max_new_tokens` 截断的**最后一个块直接不匹配、不报错、不计数**。
> pipeline 至少有 `_model.json` 能查"模型到底给了什么"；vlm 只有 `_model_output.txt` 的原始 token 串——**得自己数 `<|box_start|>` 的个数，才能知道丢了几块**。

### 6.6 输出协议：特殊 token + 千分坐标

模型输出的是一串带特殊 token 的文本，**不是 JSON**。下面这段是 `token_to_middle_json.py` 里 `__main__` 的原样示例：

```
<|box_start|>079 624 285 638<|box_end|><|ref_start|>title<|ref_end|><|md_start|># 2.2. Zero flow day analysis<|md_end|>
<|box_start|>079 656 482 801<|box_end|><|ref_start|>text<|ref_end|><|md_start|>A notable feature of Fig. 1 is ...<|md_end|>
<|box_start|>076 813 368 853<|box_end|><|ref_start|>equation<|ref_end|><|md_start|>\[\nN_{\mathrm{zero}}=a+b(\Delta P)+\frac{Y}{1+\exp\left(...\right)}\n\]<|md_end|>
```

解析用的正则（`vlm_magic_model.py :: MagicModel.__init__`）：

```python
pattern = (r"<\|box_start\|>(.*?)<\|box_end\|>"
           r"<\|ref_start\|>(.*?)<\|ref_end\|>"
           r"<\|md_start\|>(.*?)(?:<\|md_end\|>|<\|im_end\|>)")
block_infos = re.findall(pattern, token, re.DOTALL)
```

三个捕获组：`bbox` 字符串、`ref` 类型、`md` 内容。

**坐标是 1000×1000 归一化的，不是像素**：

```python
x_1 = int(x1 * width / 1000)
y_1 = int(y1 * height / 1000)
if x_2 < x_1: x_1, x_2 = x_2, x_1      # 模型偶尔吐反的，代码兜住了
if y_2 < y_1: y_1, y_2 = y_2, y_1
```

> ⚠️ **这是 vlm 后端的坐标系陷阱**：`middle.json` 里存的是换算后的像素坐标（和 pipeline 一致，下游无感）；但 `_model_output.txt` 里是千分坐标。**自己解析裸 token 时必须先乘 `page_size / 1000`**，否则所有框都挤在左上角一小块。

### 6.7 `ref` 类型 → 块的映射（11 种）

模型只吐 11 个 `ref` 字符串，`MagicModel` 把它们映射到 pipeline 那套 `BlockType` / `ContentType`：

| `ref` | `span_type` | `block_type` | 说明 |
|---|---|---|---|
| `text` | `TEXT` | `text` | 正文 |
| `list` / `index` | `TEXT` | `list` / `index` | 列表 / 索引 |
| `title` | `TEXT` | `title` | **层级靠内容里的 `#` 个数** |
| `image_caption` / `image_footnote` | `TEXT` | 同名 | 图片题注 / 脚注 |
| `table_caption` / `table_footnote` | `TEXT` | 同名 | 表格题注 / 脚注 |
| `image` | `IMAGE` | `image_body` | 截图落盘 |
| `table` | `TABLE` | `table_body` | OTSL → HTML |
| `equation` | `INTERLINE_EQUATION` | `interline_equation` | LaTeX |

**注意：VLM 一次就吐出了 body + caption + footnote 三个独立块**，不需要像 pipeline 那样从一堆无标注框里猜配对。这是 vlm 最实在的优势——**题注归属是模型判的，不是几何猜的**。

但 `MagicModel` 之后仍要做一次"两层结构"整理，因为下游的 `BlockType.IMAGE` / `TABLE` 是 `blocks` 里套 body/caption/footnote 的嵌套结构：

```python
def fix_two_layer_blocks(blocks, fix_type):
    need_fix_blocks = get_type_blocks(blocks, fix_type)
    two_layer_block = {"type": fix_type, "bbox": body["bbox"],
                       "blocks": [body, *caption_list, *footnote_list],
                       "index": body["index"]}
```

`get_type_blocks` 内部是 `__tie_up_category_by_distance_v3`——**仍然是几何距离**，只是在模型已分好类的基础上做归属，比从零猜靠谱得多。里面有个启发式：

```python
if pair_dis >= 3 * nearest_dis:      # 配对距离超过最近邻 3 倍 → 认为配错了，放弃
    seen_idx.add(sub_idx)
    continue
```

> ⚠️ **这个 `3 *` 是硬编码经验阈值**。政策文件里"表 1 在本页、表 1 的注在下一页"时，跨页距离必然超 3 倍，题注会被判成孤儿——**跨页表格的题注归属，vlm 也没解决**。

### 6.8 三个 VLM 独有的处理

**① 表格是 OTSL，不是 HTML**

模型吐的表格是 OTSL（Optical Table Structure Language）标记：

| 标记 | 含义 |
|---|---|
| `<fcel>` | 有内容的单元格（f = filled） |
| `<ecel>` | 空单元格（e = empty） |
| `<lcel>` | 与左邻合并（left） |
| `<ucel>` | 与上邻合并（up） |
| `<xcel>` | 跨格（cross） |
| `<nl>` | 换行 |

`MagicModel` 检测到这些标记就转 HTML：

```python
if "<fcel>" in block_content or ...:
    line = convert_otsl_to_html(line)          # mineru/utils/format_utils.py
span["html"] = "\n\n".join(new_lines)
```

`convert_otsl_to_html` 的链路是 `otsl_extract_tokens_and_text` → `otsl_parse_texts` → `TableData` → `export_to_html`，其中 `export_to_html` **会按 `rowspan` / `colspan` 还原合并单元格**：

```python
if rowspan > 1: opening_tag += f' rowspan="{rowspan}"'
if colspan > 1: opening_tag += f' colspan="{colspan}"'
```

> 💡 **对 12 篇的"合并单元格归属丢失"有直接意义**：vlm 产出的 HTML 里 `rowspan` 是完整的。丢的是**下游扁平消费**——`content_list` 的 `table_body` 虽然带 HTML，但按行切分时还是丢。所以**换 vlm 只解决上游还原，不解决下游切分**。

**② 行内公式在 text 块里被切成 span**

模型把 `... \((N_{\mathrm{zero}})\) ...` 这种行内公式**直接混在 text 的 md 内容里**，用 `\(...\)` 包着。`MagicModel` 必须自己切：

```python
if block_content.count("\\(") == block_content.count("\\)") and block_content.count("\\(") > 0:
    for match in re.finditer(r'\\\((.+?)\\\)', block_content):
        # 公式前的文本 → TEXT span
        # 公式本体（剥掉 \( \)）→ INLINE_EQUATION span
        # 公式后的文本 → TEXT span
```

> ⚠️ **这些切出来的 span 全部共享同一个 `block_bbox`**，没有各自的精确坐标。所以 vlm 的 `middle.json` 里，行内公式的位置是**块级精度**——不能拿来做字符级对齐。这点 pipeline 更细（那边行内公式有独立 bbox）。

**③ `<|txt_contd|>` 跨块续接 —— VLM 最值钱的设计**

模型在"这段没写完、下一块接着写"时，会在内容末尾吐 `<|txt_contd|>`。`fix_text_blocks` 见到它就把**下一个块的 lines 并进当前块**：

```python
# vlm_magic_model.py :: fix_text_blocks
if last_span and last_span['content'].endswith('<|txt_contd|>'):
    last_span['content'] = last_span['content'][:-len('<|txt_contd|>')]
    next_idx = i + 1
    while next_idx < len(blocks) and blocks[next_idx].get(SplitFlag.LINES_DELETED, False):
        next_idx += 1
    if next_idx < len(blocks):
        next_block = blocks[next_idx]
        block["lines"].extend(next_block["lines"])     # 合并
        next_block["lines"] = []                       # 清空
        next_block[SplitFlag.LINES_DELETED] = True     # 打标记
        continue                                       # 不增加 i，继续检查当前块
```

**这是 pipeline 根本做不到的事。** pipeline 的阅读顺序要单独跑一遭 LayoutReader，而且只看行级 bbox——跨栏的长段落会被切成两截各自排序，超过 200 行还直接退化；vlm 是**模型自己说"我这段没说完"**——语义级续接。政策文件里"跨栏的条款正文"、"跨页的长表格说明"，靠的就是这个标记。

> ⚠️ 但注意最后两行：`next_block["lines"] = []` 只是**清空**，没把空块从 `page_blocks` 里删掉。于是 `para_blocks` 里留下一个 `lines: []` 的空壳。
> Markdown 视图被 `if para_text.strip() == '': continue` 过滤掉了，但 `make_blocks_to_content_list` **没有这个过滤** —— 所以 **vlm 的 `content_list.json` 会出现 `{"type": "text", "text": ""}` 的空条目**。下游按条数统计、按条切分时，这就是个白占位的坑。

### 6.9 中间态组装：`token_to_page_info`

比 pipeline 那七个阶段短得多：

```python
# mineru/backend/vlm/token_to_middle_json.py
def token_to_page_info(token, image_dict, page, image_writer, page_index) -> dict:
    scale = image_dict["scale"]
    page_pil_img = image_dict["img_pil"]
    page_img_md5 = str_md5(image_dict["img_base64"])
    width, height = map(int, page.get_size())
    magic_model = MagicModel(token, width, height)

    image_blocks              = magic_model.get_image_blocks()
    table_blocks              = magic_model.get_table_blocks()
    title_blocks              = magic_model.get_title_blocks()
    text_blocks               = magic_model.get_text_blocks()
    interline_equation_blocks = magic_model.get_interline_equation_blocks()
    all_spans                 = magic_model.get_all_spans()

    for span in all_spans:                      # 截图，和 pipeline 同一个函数
        if span["type"] in [ContentType.IMAGE, ContentType.TABLE, ContentType.INTERLINE_EQUATION]:
            span = cut_image_and_table(span, page_pil_img, page_img_md5,
                                       page_index, image_writer, scale=scale)

    page_blocks = []
    page_blocks.extend([*image_blocks, *table_blocks, *title_blocks,
                        *text_blocks, *interline_equation_blocks])
    page_blocks.sort(key=lambda x: x["index"])  # ← 按模型输出顺序，不是几何

    page_info = {"para_blocks": page_blocks, "discarded_blocks": [],
                 "page_size": [width, height], "page_idx": page_index}
    return page_info
```

**四个必须记住的差异：**

| | pipeline | vlm |
|---|---|---|
| 块字段名 | `preproc_blocks` → `para_split` → `para_blocks` | **直接就是 `para_blocks`**，没有 `preproc_blocks` |
| 阅读顺序 | `sort_blocks_by_bbox` 调 **LayoutReader**（超 200 行退化 XY-Cut） | `sort(key=index)`（**模型生成顺序**，零额外模型） |
| `discarded_blocks` | 页眉 / 页脚 / 低分文本 / 水印 | **恒为 `[]`** |
| 段落合并 | `para_split()` 单独一步 | 无此步，模型直接出段 |

`middle_json` 顶层：

```python
{"pdf_info": [...], "_backend": "vlm", "_version_name": __version__}
```

> ⚠️ **`discarded_blocks` 恒空是 vlm 的一个真实缺陷**：pipeline 会把页眉页脚（"XX省发展和改革委员会"、页码、"内部资料"水印）扔进 `discarded_blocks` 不进正文；**vlm 不扔**。如果模型把这些当 `text` 吐出来，它们就直接进了 `para_blocks`，变成正文的一部分。**政策文件的红头页、页码行，最容易踩这个。**

### 6.10 渲染层：`vlm_middle_json_mkcontent.py`

函数名和 pipeline **故意错开**（避免 import 混淆）：

| | pipeline | vlm |
|---|---|---|
| 模块 | `pipeline_middle_json_mkcontent.py` | `vlm_middle_json_mkcontent.py` |
| 导出 | `union_make` | `union_make`（`common.py` 里 `import ... as vlm_union_make`） |
| 页级 markdown | `make_blocks_to_markdown` | **`mk_blocks_to_markdown`**（少个 `a`） |
| content_list | `make_blocks_to_content_list` | `make_blocks_to_content_list`（同名） |
| 标题层级 | 读 `block['level']` | `get_title_level(block)`，同样夹在 0–4 |

`content_list` 字段几乎一样，**只有一处实质差异**：

```python
elif para_type == BlockType.INTERLINE_EQUATION:
    para_content = {'type': 'equation', 'text': merge_para_with_text(para_block),
                    'text_format': 'latex'}
    # ← 没有 img_path
```

> ⚠️ **vlm 的 `content_list` 里公式没有 `img_path`**（pipeline 有）。原图轨只在 `middle.json` 的 span 里（`image_path`）。所以"公式双轨"在 vlm 的 `content_list` 层面**只剩文本一轨**——下游若靠 `img_path` 兜底公式，vlm 后端会拿到空。

`merge_para_with_text` 也简单很多：

```python
if span_type in [ContentType.TEXT, ContentType.INLINE_EQUATION]:
    if j == len(line['spans']) - 1:
        para_text += content
    else:
        para_text += f'{content} '      # ← 无条件加空格
```

对比 pipeline 那套 `detect_lang` + 中日韩不加空格 + `full_to_half` 的逻辑，vlm 这里是**无条件加空格、不做全角转半角**。两个后果：

- 中文块里只要有行内公式，公式两侧会被插空格（`电量 （万千瓦时） 为`）；
- 全角数字 `２０２４` 不会被转成半角。

> 💡 这在 RAG 切分时是真伤害：`２０２４年` 和 `2024年` 是两个不同 token，BM25 和向量都匹配不上。**用 vlm 后端必须在下游补一次全角转半角**——这是 12 篇 §5 归一化层该加的一条。

### 6.11 硬件与速度（官方 README 实拉）

> 📌 **速度数据见 `02-技术选型与组件/06-模型与硬件性能基线.md` §2**（4090 单卡 / 4×4090 集群 / H100 三套环境的页/秒与秒/页，含官方 2.12 页/秒 与"2-5 秒/页"两个口径的区别、flash-attn 回退的坑）。本节只讲**后端选型**。

| 后端 | 系统 | CPU 推理 | GPU 要求 |
|---|---|---|---|
| `pipeline` | windows / linux / mac | ✅ | Turing 及以后 / 6G+ 或 Apple Silicon |
| `vlm-transformers` | windows / linux | ❌ | **Ampere 及以后 / 8G+** |
| `vlm-sglang` | windows(wsl2) / linux | ❌ | **Ampere 及以后 / 24G+** |

内存最低 16G（推荐 32G），磁盘 20G+。

**一句话取舍**：pipeline 能纯 CPU 跑、慢但便宜；vlm 必须上 GPU、逐页 forward，但复杂版式明显更准。**2025.06 我们生产环境是 CPU 机器——这是当时选 pipeline 的硬约束，不是"vlm 不好"。**

> ⚠️ 2.0.x 的 vlm 后端**没有内置 API 服务**。`fastapi` 服务 + `gradio webui` 是 2.1.0（2025-07-04）才加的。2025.06 讲"我们调 MinerU 服务"只能是自建包装，不是官方内置。

### 6.12 对我们自己的路由意味着什么

`00b_mineru_pdf_parse.py::probe_pdf` 的判据：

```python
info["route"] = "pipeline" if info["chars_per_page"] >= 50 else "vlm"
```

**这个判据的隐含假设是"没文本层 = 扫描件 = 复杂版式，所以要 vlm"。** 实际上两件事都不成立：

- **扫描件 ≠ 复杂版式**。一份扫描的纯文字通知，pipeline 全页 OCR 也能出得不错，还不用 GPU；
- **复杂版式 ≠ 没文本层**。双栏排版的政策文件（电子版）文本层完整，但 `sort_blocks_by_bbox` 会把左右栏串起来——**这种才真该走 vlm，而我们的判据会把它送进 pipeline**。

> ⚠️ **这是判据错配**：我们拿"有没有文本层"当"要不要 vlm"的代理变量，而 vlm 真正解决的是**版面语义**，不是**文字识别**。12 篇 L0 写的"公式密集页 / 多栏页强制 VLM"才是对的判据，目前仍是设计态。

### 6.13 一张表背完两条路（面试用这张）

| 维度 | pipeline | vlm |
|---|---|---|
| 模型 | 5 个判别式小模型 | 1 个 0.9B 多模态 `MinerU2.0-2505-0.9B` |
| 输入 | PDF 文本层 + 局部 OCR | 整页图（200dpi），不读文本层 |
| 中间表示 | 模型裸输出 → 九阶段组装 | 特殊 token 串 → 一条正则 |
| 阅读顺序 | **LayoutReader 模型**（超 200 行退化 XY-Cut） | **生成顺序（`index`）**，零额外模型 |
| 题注归属 | `process_groups` 几何配对 | 模型直接分类 + 几何兜底（`3*nearest`） |
| 表格格式 | RapidTable → HTML | OTSL → `convert_otsl_to_html` |
| 跨块续接 | 无，靠 `index` 相邻 | **`txt_contd` 语义续接标记** |
| `discarded_blocks` | 有（页眉页脚 / 低分） | **恒 `[]`** |
| 块字段 | `preproc_blocks` → `para_blocks` | 直接 `para_blocks` |
| 公式 `img_path`（content_list） | 有 | **无** |
| 全角转半角 | 有（`full_to_half`） | **无** |
| prompt | — | 就 `Document Parsing:` 四个字 |
| 硬件 | CPU 可跑 | 必须 Ampere+ GPU |
| 产物 | `_model.json` + `_span.pdf` | `_model_output.txt`，无 `_span.pdf` |

---

## 七、和我们自己脚本的对接（`00b_mineru_pdf_parse.py`）

我们的脚本没重写解析，做的是**三件事**：选通路、页级路由、结构归一化。

### 7.1 三通路同接口

| 通路 | 触发条件 | 实现 |
|---|---|---|
| `cli` | 本机有 `mineru` 可执行文件 | `subprocess.run([mineru, -p, pdf, -o, out, -b, backend])` |
| `http` | 给了 `--base-url` | `POST {base}/file_parse`，multipart，返回 `{markdown, pages, assets}` |
| `open` | 有 `MINERU_OPEN_TOKEN` | mineru.net `/api/v4` 三步流：`POST /file-urls/batch` → 裸 PUT → `GET /extract-results/batch/{id}` |

优先级：`cli` → `http` → `open`。理由是 **cli 不限页数**，云端有单文件 200 页上限。

### 7.2 页级路由（比 MinerU 的 `classify` 更细）

```python
def probe_pdf(pdf, sample_pages=3):
    with fitz.open(str(pdf)) as doc:
        n = max(1, min(sample_pages, doc.page_count))
        info["text_chars"] = sum(len(doc[i].get_text("text").strip()) for i in range(n))
        info["chars_per_page"] = round(info["text_chars"] / n, 1)
        info["route"] = "pipeline" if info["chars_per_page"] >= 50 else "vlm"
```

**判据是"每页平均字符数 ≥ 50"**。MinerU 的 `classify` 给整份文档一个结论，我们抽样 3 页给一个结论——粒度还是文档级，但抽样更便宜。

> ⚠️ **这是设计上的已知不足**：真正该做的是**逐页判定 + 混排拼接**（电子页走 pipeline、扫描页走 vlm，最后合并 `pdf_info`）。12 篇 L0 里写的"公式密集页强制 VLM"就是这个思路的延伸，目前仍是设计态。

### 7.3 结构归一化（`normalize`）

```python
# 1) 多个 H1 → 保留第一个，其余降 H2（MinerU 常把每章都识别成 H1）
# 2) 缺 H2 → 顶层编号行 "1. 总则" 提升为 H2
# 3) 缺 H3 → 二级编号行 "1.1. 制定目的" 提升为 H3
# 4) 全文无 H1 → 补一行 "# 文件名"
```

**只补层级，不动正文编号**。因为正文编号（`2.1.1.`）是下游 `02_add_split_to_periods.py` 插 `@@` 子分段标记的锚点，动了就切错。

这正好对应 12 篇 §3.3 的"条款编号结构丢失"——**MinerU 把编号当纯文本，我们靠正则捞，MinerU 一识别成全角点 `2．1．1` 就捞不到**。

### 7.4 产物统计（喂给质量门禁）

```python
def _collect_facts(out_dir):
    items = json.loads(cands[0].read_text(encoding="utf-8"))   # *content_list*.json
    for it in items:
        if it.get("type") == "table":            facts["tables"] += 1
        elif it.get("type") in ("equation", "interline_equation"): facts["equations"] += 1
        elif it.get("type") == "image":          facts["images"] += 1
```

**这就是 12 篇说的"数量型指标"的源码**——数的是 `content_list` 里 `type` 的个数。表格没识别出来，两边都是 0，差值 0，PASS。**门禁抓不到内容错，不是门禁写得烂，是它只能看见数量。**

---

## 八、两条路的结构性缺陷（源码级归因）

### 8.1 pipeline 侧

| 缺陷 | 源码位置 | 为什么改不了 |
|---|---|---|
| **跨页续表无 `table_id`** | `make_blocks_to_content_list` 不生成 ID | 要加 ID 就得改 MinerU 核心，升级即冲突 |
| **合并单元格归属丢失** | 扁平视图只输出 `merge_para_with_text` | HTML 里有 `rowspan`，扁平视图没有；两视图不共用 `evidence_id` |
| **公式中文下标乱码** | `UnimernetModel` 对中文变量支持弱 | 模型能力问题，不是后处理能修的 |
| **阅读顺序受 200 行上限约束** | `sort_lines_by_model` 里 `len(page_line_list) > 200` 就退化 XY-Cut | 密集正文页静默降级，顺序错但不报错，只能靠 `_middle.json` 的 index 反查 |

### 8.2 vlm 侧

| 缺陷 | 源码位置 | 后果 |
|---|---|---|
| **页眉页脚不丢** | `token_to_page_info` 里 `"discarded_blocks": []` 硬编码 | 红头、页码、水印混进正文；要丢就得自己写规则，等于把 pipeline 的活重做 |
| **截断即静默丢块** | `max_new_tokens=16384` + 正则只匹配闭合块 | 密排页最后一两块消失，**不报错不计数** |
| **content_list 公式无原图轨** | `make_blocks_to_content_list` 的 equation 分支不写 `img_path` | 靠 `img_path` 兜底公式的下游拿到空 |
| **空块残留** | `fix_text_blocks` 只清 `lines` 不删块 | `content_list` 出现 `{"type":"text","text":""}` 空条目 |
| **跨页题注仍会孤儿** | `__tie_up_category_by_distance_v3` 的 `3 * nearest_dis` | 跨页表格的注被判成孤儿，vlm 也没解决 |
| **不转全角** | `merge_para_with_text` 无 `full_to_half` | `２０２４` 与 `2024` 在检索层是两个 token |
| **行内公式只有块级 bbox** | `MagicModel` 切 span 时共用 `block_bbox` | 不能做字符级对齐 |

**统一应对**：不改 MinerU 核心，在中间态之上补一层（12 篇的五层解法）。这是"扩展跟版本、核心不动"原则在解析层的具体落地。

> 💡 **两条路的缺陷不能互相抵消**：vlm 免掉了"额外排序模型 + 200 行上限"，但引入了"页眉页脚不丢 + 截断丢块"；pipeline 有 `discarded_blocks` 和 `_model.json` 可查，但排序要单独跑一遭、密集页会退化。**没有一个后端是"更好的"，只有"更适合某类版面的"。**

---

## 九、面试追问接力

**Q1：MinerU 是一个大模型吗？**
A：不是。pipeline 后端是**六个**模型串联——DocLayoutYOLO 版面、YOLOv8 公式检测、Unimernet 公式识别、PaddleOCR 文字、SLANet+ 表格，再加一个 **LayoutReader（LayoutLMv3）专管阅读顺序**。前五个在 `model_init.py`，第六个在 `block_sort.py`，两个单例分开加载。vlm 后端才是单个 0.9B 多模态模型。

**Q2：为什么要先转 middle.json 再出 md？**
A：因为要出两种视图。`union_make` 用同一棵 `para_blocks` 块树分别生成 Markdown 和 `content_list.json`，下游要人读的给 md、要程序读的给 json，不会两套逻辑各说各话。

**Q3：表格和公式在中间态里是什么？**
A：双轨。`table_body` 是 HTML（保 `rowspan`/`colspan`），`img_path` 是原图截图；公式 `text` + `text_format: latex`，加 `img_path`。截图是 `cut_image_and_table` 在组装阶段做的，不是后加的。**但注意这是 pipeline 的口径**——vlm 后端的 `content_list` 里公式没有 `img_path`，原图轨只在 `middle.json` 的 span 里。

**Q4：跨页表格为什么拼不回来？**
A：源码里 `make_blocks_to_content_list` 压根不生成 `table_id`，第 N 页和第 N+1 页各登记一个 `type: "table"`，没有任何字段说明它俩是同一张表。续表段还常丢表头。

**Q5：电子版和扫描件的差别在哪一行代码？**
A：`classify()` 判 OCR 开关，然后在 `result_to_middle_json` 里分叉——`ocr_enable` 为假走 `txt_spans_extract` 从 PDF 文本层抽字符（快），为真直接用 OCR 结果（慢）。

**Q6：你们在 MinerU 外面做了什么？**
A：三件。页级路由（抽样判扫描件，走 vlm）、三通路（cli/http/云端，cli 不限页数）、结构归一化（只补 H1/H2/H3，不动正文编号）。**解析本身没重写，重写的是"选哪条路"和"产物怎么校验"。**

**Q7：为什么不用 4.x？**
A：4.x 把双后端改成四档质量、改用 `docvortex.middle` 协议 2.0，下游消费层要重做适配。2025.06 的时间点 4.x 还不存在（4.0.0 是 2026-09-16）。

**Q8：pipeline 和 vlm 你们用哪个？为什么？**
A：生产用 pipeline。2025.06 的机器是 CPU，vlm 要 Ampere 及以后架构、8G 显存起（sglang 要 24G），上不了。路由上我们按"每页平均字符数 ≥ 50"分流，但这个判据其实是错的——它分的是"有没有文本层"，而 vlm 真正解决的是"版面有没有语义"（多栏、跨栏图、跨页续段）。正确的判据是"多栏 / 跨页 / 公式密集 → vlm"，目前还是设计态。

**Q9：vlm 那条路怎么保证不丢内容？**
A：保证不了，它有三个静默失败点：`max_new_tokens=16384` 截断后正则匹配不到 `<|md_end|>`、`discarded_blocks` 恒空导致页眉页脚混进正文、`<|txt_contd|>` 合并后留空壳块。所以用 vlm 必须自己加校验——数 `_model_output.txt` 里 `<|box_start|>` 的个数，对 `content_list` 的条数，差一个都要查。

**Q10：vlm 的 prompt 是怎么写的？**
A：几乎没写。system prompt 是通用对话模板，user prompt 就 `Document Parsing:` 四个字。解析能力是微调进 0.9B 权重里的，不是 prompt 出来的——所以"调 prompt 让它多认表格"这条路在 vlm 上根本不存在。

**Q11：vlm 的阅读顺序为什么比 pipeline 准？**
A：因为它不排序。`token_to_page_info` 里是 `page_blocks.sort(key=lambda x: x["index"])`，`index` 就是模型吐块的先后——模型是按人的阅读顺序生成的。pipeline 得额外跑一遭 LayoutReader 拿行序、再取中位数还原块序，而且**一页超过 200 行就退化成 XY-Cut 几何排序**；跨栏长段落还会被切成两截各自排。再加一个 `<|txt_contd|>` 标记做跨块续接，这是语义级的，几何永远做不到。

---

## 十、依据指针（可复核）

| 结论 | 核验入口 |
|---|---|
| 2.0.6 目录结构 | `https://api.github.com/repos/opendatalab/MinerU/contents/mineru/backend/pipeline?ref=mineru-2.0.6-released` |
| 六模型清单 | `mineru/backend/pipeline/model_init.py`（前五）+ `mineru/utils/block_sort.py`（LayoutReader） |
| 执行顺序 | `mineru/backend/pipeline/batch_analyze.py` :: `BatchAnalyze.__call__` |
| 中间态组装 | `mineru/backend/pipeline/model_json_to_middle_json.py` :: `page_model_info_to_page_info` |
| Markdown/content_list 映射 | `mineru/backend/pipeline/pipeline_middle_json_mkcontent.py` :: `make_blocks_to_markdown` / `make_blocks_to_content_list` |
| 产物清单 | `mineru/cli/common.py` :: `do_parse` |
| 枚举全表 | `mineru/utils/enum_class.py` :: `BlockType` / `ContentType` / `CategoryId` / `MakeMode` / `ModelPath` |
| 我们的对接脚本 | `personal-ai-engineering/ai-rag-dify/01-minerU-block/00b_mineru_pdf_parse.py` |
| 解析产物实证 | `personal-ai-engineering/ai-rag-dify/01-minerU-block/doc/ZF_V3_250709_164304.md`（1375 行） |
| **vlm 后端入口** | `mineru/backend/vlm/vlm_analyze.py` :: `doc_analyze` |
| **vlm 模型清单** | `mineru/utils/enum_class.py` :: `ModelPath.vlm_root_hf` = `opendatalab/MinerU2.0-2505-0.9B` |
| **vlm 推理后端分发** | `mineru/backend/vlm/predictor.py` :: `get_predictor` |
| **vlm 生成参数与 prompt** | `mineru/backend/vlm/base_predictor.py`（`DEFAULT_*` 常量、`build_prompt`） |
| **vlm token 解析** | `mineru/backend/vlm/vlm_magic_model.py` :: `MagicModel` / `fix_text_blocks` / `fix_two_layer_blocks` |
| **vlm 中间态** | `mineru/backend/vlm/token_to_middle_json.py` :: `token_to_page_info` |
| **vlm 渲染** | `mineru/backend/vlm/vlm_middle_json_mkcontent.py` :: `union_make` / `mk_blocks_to_markdown` |
| **OTSL → HTML** | `mineru/utils/format_utils.py` :: `convert_otsl_to_html` / `export_to_html` |
| **CLI 后端枚举** | `mineru/cli/client.py` :: `--backend` 的 `click.Choice` |
| **span 可视化为何对 vlm 关闭** | `mineru/utils/draw_bbox.py:254` 读 `preproc_blocks`，vlm 不产出该字段 |

---

*创建：2026-12-06｜版本锚点：MinerU 2.0.6（2025-06-20）｜源码实拉自 GitHub tag `mineru-2.0.6-released`，函数名与字段名未做改写｜与 12 篇分工：12 讲失效与解法，14 讲实现与设计*
*补全记录：2026-12-06 补齐 §六 VLM 后端（原为 6 行对照表，现为 13 小节完整源码链路），并同步修正硬件要求口径（vlm-transformers = Ampere+ / 8G+，原文误写 Turing+ / ≥8GB）*
