# -*- coding: utf-8 -*-
"""生成公众号封面 + 核心论点信息图。零积分，纯 PIL 绘制。"""
from PIL import Image, ImageDraw, ImageFont
import numpy as np
import os

OUT = os.path.dirname(os.path.abspath(__file__))
FONT_BD = "C:/Windows/Fonts/msyhbd.ttc"
FONT_RG = "C:/Windows/Fonts/msyh.ttc"

WARM = (255, 138, 76)     # 暖橙：面试官的追问 / 差距
COOL = (79, 209, 197)     # 冷青：我做过的解析层
WHITE = (238, 244, 252)
GREY = (150, 168, 192)


def gradient(w, h, c0, c1, diagonal=True):
    ys = np.linspace(0, 1, h)[:, None, None]
    xs = np.linspace(0, 1, w)[None, :, None]
    t = (xs * 0.42 + ys * 0.58) if diagonal else ys
    t = np.squeeze(t, axis=2)  # (h,w,1) -> (h,w)
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    for i in range(3):
        arr[:, :, i] = (c0[i] + (c1[i] - c0[i]) * t).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def font(path, size):
    return ImageFont.truetype(path, size)


def text_w(draw, text, fnt):
    box = draw.textbbox((0, 0), text, font=fnt)
    return box[2] - box[0]


# ---------------- 图 1：公众号封面 1080x460 ----------------
W, H = 1080, 460
img = gradient(W, H, (13, 22, 38), (28, 45, 70))
d = ImageDraw.Draw(img, "RGBA")

# 右侧地铁车窗：三个透暖光的窗
wx0, wy0, ww, wh, gap = 742, 96, 88, 188, 20
for i in range(3):
    x = wx0 + i * (ww + gap)
    d.rounded_rectangle([x, wy0, x + ww, wy0 + wh], radius=12,
                        fill=(255, 170, 96, 34), outline=(150, 178, 210, 110), width=2)
    # 窗内暖光带
    d.rounded_rectangle([x + 8, wy0 + 24, x + ww - 8, wy0 + wh - 20], radius=7,
                        fill=(255, 176, 104, 26))
    # 窗框中竖线
    d.line([(x + ww // 2, wy0 + 8), (x + ww // 2, wy0 + wh - 8)], fill=(180, 200, 225, 60), width=1)
# 车体腰线
d.line([(700, wy0 + wh + 18), (1050, wy0 + wh + 18)], fill=(150, 178, 210, 90), width=2)
d.line([(700, wy0 - 18), (1050, wy0 - 18)], fill=(150, 178, 210, 60), width=1)

# 斜雨夹雪：斜线 + 雪点
rng = np.random.default_rng(7)
for _ in range(130):
    x = int(rng.integers(0, W))
    y = int(rng.integers(0, H))
    ln = int(rng.integers(8, 26))
    alpha = int(rng.integers(30, 95))
    d.line([(x, y), (x - ln // 3, y + ln)], fill=(210, 228, 245, alpha), width=1)
for _ in range(90):
    x = int(rng.integers(0, W))
    y = int(rng.integers(0, H))
    r = int(rng.integers(1, 3))
    d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, int(rng.integers(70, 175))))

# 左侧竖强调条
d.rounded_rectangle([56, 108, 62, 300], radius=3, fill=(*WARM, 255))

# 顶部小标签
f_tag = font(FONT_RG, 19)
d.text((80, 96), "面 试 复 盘   /   2026.12.07", font=f_tag, fill=(*GREY, 255))

# 主标题
f_title = font(FONT_BD, 50)
d.text((78, 150), "35岁，雪天去面AI架构师", font=f_title, fill=(*WHITE, 255))

# 副标题：分色高亮 "可观测"
f_sub = font(FONT_BD, 31)
s1 = "被「"
s2 = "可观测"
s3 = "」三个字问沉默了"
x = 78
y = 236
for seg, col in [(s1, WHITE), (s2, WARM), (s3, WHITE)]:
    d.text((x, y), seg, font=f_sub, fill=(*col, 255))
    x += text_w(d, seg, f_sub)

# 底部元信息
f_meta = font(FONT_RG, 19)
d.text((80, 368), "雨夹雪  ·  地铁  ·  一场没答好但值得的面试", font=f_meta, fill=(*GREY, 255))
# 右下角署名
d.text((900, 408), "hasWhere", font=font(FONT_BD, 17), fill=(*GREY, 200))

cover = os.path.join(OUT, "cover-35岁雪天面AI架构师.png")
img.save(cover, "PNG")
print("cover ->", cover)


# ---------------- 图 2：核心论点信息图 1080x620 ----------------
W2, H2 = 1080, 620
im2 = gradient(W2, H2, (12, 20, 34), (24, 38, 58))
d2 = ImageDraw.Draw(im2, "RGBA")

f_h1 = font(FONT_BD, 36)
f_h2 = font(FONT_BD, 25)
f_body = font(FONT_RG, 20)
f_small = font(FONT_RG, 17)

d2.text((60, 42), "我做过的  vs  面试官问的", font=f_h1, fill=(*WHITE, 255))
d2.text((62, 92), "——差的不是能力，是一层位置", font=font(FONT_RG, 21), fill=(*GREY, 255))

# 上框：面试官问的（运行时层）
bx0, bx1 = 60, 1020
y_top = 148
d2.rounded_rectangle([bx0, y_top, bx1, y_top + 168], radius=16,
                     fill=(255, 138, 76, 20), outline=(*WARM, 190), width=2)
d2.rounded_rectangle([bx0, y_top, bx0 + 8, y_top + 168], radius=4, fill=(*WARM, 255))
d2.text((bx0 + 32, y_top + 18), "面试官问的  ·  Agent 运行时层", font=f_h2, fill=(*WARM, 255))
for j, line in enumerate([
    "可观测：trace / token / 延迟 / 失败回放 / 能不能回放",
    "可评测：评测集 / LLM-as-judge / 回归测试 / bad case 回流",
    "还有：检查点回退 · 上下文预算 · 评估器三态判定",
]):
    d2.text((bx0 + 34, y_top + 62 + j * 33), "· " + line, font=f_body, fill=(*WHITE, 235))

# 中间箭头 + 标注
arrow_y = y_top + 190
d2.line([(540, arrow_y - 8), (540, arrow_y + 34)], fill=(*GREY, 180), width=2)
d2.polygon([(532, arrow_y + 30), (548, arrow_y + 30), (540, arrow_y + 42)], fill=(*GREY, 200))
d2.rounded_rectangle([690, arrow_y - 2, 1010, arrow_y + 40], radius=10,
                     fill=(255, 255, 255, 12))
d2.text((706, arrow_y + 9), "思想同构，位置不同", font=f_small, fill=(*GREY, 255))

# 下框：我做的（解析层）
y_bot = arrow_y + 56
d2.rounded_rectangle([bx0, y_bot, bx1, y_bot + 168], radius=16,
                     fill=(79, 209, 197, 18), outline=(*COOL, 190), width=2)
d2.rounded_rectangle([bx0, y_bot, bx0 + 8, y_bot + 168], radius=4, fill=(*COOL, 255))
d2.text((bx0 + 32, y_bot + 18), "我做的  ·  RAG 解析层", font=f_h2, fill=(*COOL, 255))
for j, line in enumerate([
    "可观测：解析失败不静默丢文档 → 告警 + 降级 + 可重跑",
    "可评测：先建 200-500 页评测集，再谈优化",
    "四类指标：文字 / 顺序 / 结构 / 定位，分类型记",
]):
    d2.text((bx0 + 34, y_bot + 62 + j * 33), "· " + line, font=f_body, fill=(*WHITE, 235))

# 底部金句
d2.text((60, H2 - 46), "「没有回归集的升级等于赌博」——这句话我说的，只是说在了另一层。",
        font=font(FONT_RG, 19), fill=(*GREY, 255))

info = os.path.join(OUT, "info-解析层vs运行时层.png")
im2.save(info, "PNG")
print("info  ->", info)
