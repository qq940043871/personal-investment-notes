# -*- coding: utf-8 -*-
"""把 articles/src/*.md 转成带统一排版的 HTML 文章页。"""
import io, os, markdown

ROOT = r"D:\ai_person\personal-ai-skills-test\portfolio\articles"
SRC = os.path.join(ROOT, "src")

TPL = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title} · hasWhere 的可视化技能作品集</title>
<style>
:root {{ --ink:#1c2430; --sub:#5b6b7c; --accent:#0a7ea4; --line:#e4e9ef; --bg:#f6f8fa; }}
* {{ margin:0; padding:0; box-sizing:border-box; }}
body {{ font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif; background:var(--bg); color:var(--ink); line-height:1.85; }}
.topbar {{ background:#0d1420; color:#dfe7ef; padding:14px 24px; display:flex; justify-content:space-between; align-items:center; }}
.topbar a {{ color:#7fd0ea; text-decoration:none; font-size:14px; }}
.topbar b {{ font-size:15px; }}
main {{ max-width:760px; margin:0 auto; background:#fff; padding:56px 48px 72px; min-height:100vh; box-shadow:0 0 24px rgba(13,20,32,.06); }}
h1 {{ font-size:26px; line-height:1.45; margin-bottom:10px; }}
h2 {{ font-size:20px; margin:40px 0 14px; padding-left:12px; border-left:4px solid var(--accent); }}
h3 {{ font-size:17px; margin:28px 0 10px; }}
p {{ margin:14px 0; }}
blockquote {{ margin:20px 0; padding:10px 18px; background:#f0f6f9; border-left:4px solid var(--accent); color:var(--sub); font-size:14.5px; }}
ul,ol {{ padding-left:26px; margin:12px 0; }}
li {{ margin:6px 0; }}
code {{ background:#eef2f6; border-radius:4px; padding:2px 7px; font-size:13.5px; font-family:Consolas,Menlo,monospace; }}
pre {{ background:#0d1420; color:#d8e4ee; border-radius:10px; padding:18px 20px; overflow-x:auto; margin:18px 0; }}
pre code {{ background:none; color:inherit; padding:0; font-size:13px; line-height:1.7; }}
hr {{ border:0; border-top:1px solid var(--line); margin:36px 0 24px; }}
em {{ color:var(--sub); }}
strong {{ color:#0b3a52; }}
footer {{ text-align:center; color:var(--sub); font-size:13px; padding:28px 0 40px; }}
footer a {{ color:var(--accent); text-decoration:none; }}
@media (max-width:640px) {{ main {{ padding:36px 22px 56px; }} }}
</style>
</head>
<body>
<div class="topbar"><b>hasWhere · 可视化技能作品集</b><a href="../index.html">← 返回作品集</a></div>
<main>
{body}
<hr>
<footer>本文是 <a href="../index.html">可视化 Skill 四件套作品集</a> 的一部分 · 作者 hasWhere</footer>
</main>
</body>
</html>"""

md = markdown.Markdown(extensions=["fenced_code", "tables"])
out = []
for fn in sorted(os.listdir(SRC)):
    if not fn.endswith(".md"):
        continue
    text = io.open(os.path.join(SRC, fn), encoding="utf-8").read()
    md.reset()
    body = md.convert(text)
    title = text.splitlines()[0].lstrip("# ").strip()
    html = TPL.format(title=title, body=body)
    target = os.path.join(ROOT, fn[:-3] + ".html")
    io.open(target, "w", encoding="utf-8").write(html)
    out.append("%s -> %s (%d chars)" % (fn, os.path.basename(target), len(html)))
print("\n".join(out))
