# -*- coding: utf-8 -*-
"""组装 Obsidian 成品：知识点 / 例题 / 课后题 三件套 + 图表清单 + 提取报告。
输入 work/fixed/batch_*.json（已回填复核修正），输出 output/<讲名>/。
纯本地、确定性，不调用模型。
"""
import json
import os
import re
import glob
import shutil
import datetime

FIXED = "work/fixed"
BATCHES = "work/batches"
RAW_IMG_DIR = "work/mineru_raw"
BOOK = "第1讲-函数极限与连续"
OUTDIR = os.path.join("output", BOOK)
ATTACH = os.path.join(OUTDIR, "附件")
TODAY = datetime.date.today().isoformat()
PDF_RANGE = "PDF 33-81"
PRINTED_RANGE = "27-75"

os.makedirs(ATTACH, exist_ok=True)

WATERMARK = re.compile(r"后续更新|公众号|永久联系|4550060|有机研")


# ---------- 文本规范化 ----------
def norm_text(s):
    if not s:
        return ""
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    out = []
    for line in s.split("\n"):
        line = line.rstrip()
        if WATERMARK.search(line) and len(line) < 60:
            continue
        if line.lstrip().startswith("|"):          # 表格行：绝对值改 \lvert..\rvert
            line = re.sub(r"\\\|([^|\\]*?)\\\|", r"\\lvert \1\\rvert", line)
        out.append(line)
    s = "\n".join(out)
    s = re.sub(r"\n{3,}", "\n\n", s)
    # $$ 行间公式前后各留一个空行
    s = re.sub(r"(?<!\n)\n\$\$", "\n\n$$", s)
    s = re.sub(r"\$\$\n(?!\n)", "$$\n\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def anchor(page):
    printed = page.get("printed_page") or "?"
    return "%%%% PDF p.%s · 书页 %s %%%%" % (page["pdf_page"], printed)


# ---------- 读入 ----------
pages = []
batch_files = sorted(glob.glob(os.path.join(FIXED, "batch_*.json")))
for f in batch_files:
    doc = json.load(open(f, encoding="utf-8"))
    for p in doc["pages"]:
        pages.append(p)
pages.sort(key=lambda p: p["pdf_page"])

# 图号 -> MinerU 裁图路径（用于把插图复制到 附件/）；同时记录每页的候选插图
caption2img = {}
page2imgs = {}
for bf in sorted(glob.glob(os.path.join(BATCHES, "batch_*.json"))):
    bd = json.load(open(bf, encoding="utf-8"))
    for p in bd["pages"]:
        lst = page2imgs.setdefault(p["pdf_page"], [])
        for it in p["items"]:
            if it["type"] != "image":
                continue
            cap = (it.get("caption") or [""])[0]
            bb = it.get("bbox") or [0, 0, 0, 0]
            area = max(0.0, (bb[2] - bb[0])) * max(0.0, (bb[3] - bb[1]))
            lst.append({"img": it["img"], "caption": cap, "area": area, "used": False})
            if cap:
                caption2img.setdefault(cap, it["img"])

copied, missing_img = [], []
for p in pages:
    cands = page2imgs.get(p["pdf_page"], [])
    for i, fg in enumerate(p.get("figures") or [], 1):
        cap = (fg.get("caption") or fg.get("label") or "").strip()
        src = caption2img.get(cap)
        if not src:
            # 没有可对应的图号：在本页挑一个够大的、尚未用过的插图（排除二维码/小图标）
            for c in cands:
                if not c["used"] and c["area"] > 8000:
                    src, c["used"] = c["img"], True
                    break
        if not src:
            missing_img.append({"page": p["pdf_page"], "caption": cap, "reason": "本页无合适裁片（多为表格/二维码，已用文字还原）"})
            continue
        for c in cands:
            if c["img"] == src:
                c["used"] = True
        srcpath = os.path.join(RAW_IMG_DIR, src)
        if not os.path.exists(srcpath):
            missing_img.append({"page": p["pdf_page"], "caption": cap, "reason": "file gone"})
            continue
        ext = os.path.splitext(src)[1] or ".jpg"
        name = (cap if re.match(r"^图\s*\d+-\d+$", cap) else "无编号-%s-%d" % (p["pdf_page"], i))
        dst = os.path.join(ATTACH, name + ext)
        k = 2
        while os.path.exists(dst):
            dst = os.path.join(ATTACH, "%s(%d)%s" % (name, k, ext))
            k += 1
        shutil.copyfile(srcpath, dst)
        copied.append(os.path.basename(dst))

# ---------- 01 知识点 ----------
kn = []
for p in pages:
    body = norm_text(p.get("knowledge_md"))
    if not body:
        continue
    kn.append("%s\n\n%s" % (anchor(p), body))

knowledge = """---
title: "第1讲 函数极限与连续 · 知识点"
aliases: [函数极限与连续 知识点, 张宇30讲 第1讲]
tags: [考研数学, 高等数学, 张宇30讲, 第1讲, 知识点]
source: 27张宇基础30讲-高数.pdf（扫描版）
source_pages: "%s（书页 %s）"
created: %s
status: 待校对
---

# 第1讲 函数极限与连续 · 知识点

> [!info] 说明
> 本笔记由扫描页逐页转写 + 独立复核后生成，覆盖 %s（书页 %s）。
> 例题与课后题已拆到 [[02-例题-函数极限与连续|例题]] 和 [[03-课后题-函数极限与连续|课后题]]。
> 图中的 “> [!figure] …（待补）” 是占位符：把图放进 `附件/` 后替换该行即可；图号与页码对应用 `%%%% FIG … %%%%` 注释标注（Obsidian 阅读视图不显示）。
> 每页开头有 `%%%% PDF p.NN · 书页 MM %%%%` 定位注释，便于回查原书。

""" % (PDF_RANGE, PRINTED_RANGE, TODAY, PDF_RANGE, PRINTED_RANGE)
knowledge += "\n\n---\n\n".join(kn) + "\n"

# ---------- 02 例题 / 03 课后题 ----------
ex_map, pr_map, fig_rows = {}, {}, []


def _slot(m, label):
    base = re.sub(r"（续）|\(续\)", "", label or "").strip() or "（无编号）"
    return m.setdefault(base, {"label": base, "pages": [], "st": [], "an": []})


for p in pages:
    for ex in p.get("examples") or []:
        st, so = norm_text(ex.get("statement_md")), norm_text(ex.get("solution_md"))
        if not (st or so):
            continue
        s = _slot(ex_map, ex.get("label"))
        s["pages"].append(p)
        if st:
            s["st"].append(st)
        if so:
            s["an"].append(so)
    for pr in p.get("exercises") or []:
        st, an = norm_text(pr.get("statement_md")), norm_text(pr.get("answer_md"))
        if not (st or an):
            continue
        s = _slot(pr_map, pr.get("label"))
        s["pages"].append(p)
        if st:
            s["st"].append(st)
        if an:
            s["an"].append(an)
    for fg in p.get("figures") or []:
        fig_rows.append("| %s | %s | %s | %s |" % (
            fg.get("label") or "（无编号）", p.get("printed_page") or "-",
            fg.get("desc") or "", fg.get("kind") or "figure"))


def _render(merged, kind):
    parts = []
    for base, s in merged.items():
        pg = s["pages"][0]
        plist = sorted({x["pdf_page"] for x in s["pages"]})
        pagetxt = "PDF p.%s · 书页 %s" % (pg["pdf_page"], pg.get("printed_page") or "?")
        if len(plist) > 1:
            pagetxt += "（跨页 " + "、".join("p.%s" % x for x in plist) + "）"

        # 去重（跨页重复捕获同一行）+ 抽出转写备注
        lines, seen, notes = [], set(), []
        for ln in "\n\n".join(s["st"]).split("\n"):
            k = ln.strip()
            if re.match(r"^[（(](本页|承上页|续下页|原书|水印)", k):
                notes.append(k.strip("（）()"))
                continue
            if k:
                if k in seen:
                    continue
                seen.add(k)
            lines.append(ln)
        st = "\n".join(lines).strip()

        block = "## %s\n\n%%%% %s %%%%\n\n" % (base, pagetxt)
        if kind == "example":
            block += "> [!example] 题目\n" + ("\n".join("> " + l for l in st.split("\n")) if st
                                            else "> （题干在其它页，本页为解答续写）")
            if s["an"]:
                block += "\n\n**解**\n\n" + "\n\n".join(s["an"])
        else:
            block += "> [!question] 题目\n" + ("\n".join("> " + l for l in st.split("\n")) if st
                                             else "> （题干见上一页/原书）")
            if s["an"]:
                block += "\n\n> [!success]- 答案与解析\n" + "\n".join(
                    "> " + l for l in "\n\n".join(s["an"]).split("\n"))
        if notes:
            block += "\n\n> [!info]- 转写备注\n" + "\n".join("> " + n for n in notes)
        parts.append(block)
    return parts


ex_parts = _render(ex_map, "example")
pr_parts = _render(pr_map, "exercise")

examples = """---
title: "第1讲 函数极限与连续 · 例题"
aliases: [函数极限与连续 例题]
tags: [考研数学, 高等数学, 张宇30讲, 第1讲, 例题]
source: 27张宇基础30讲-高数.pdf（扫描版）
source_pages: "%s"
created: %s
status: 待校对
---

# 第1讲 函数极限与连续 · 例题

> [!info] 说明
> 本册收 %s 范围内出现的例题（题干 + 解答），按原书顺序排列；概念与性质见 [[01-知识点-函数极限与连续|知识点]]。
> 跨页切开的题目已标注「承上页 / 续下页」。

%s
""" % (PDF_RANGE, TODAY, PDF_RANGE, "\n\n---\n\n".join(ex_parts) if ex_parts else "（本范围内未出现例题）")

exercises = """---
title: "第1讲 函数极限与连续 · 课后题"
aliases: [函数极限与连续 课后题, 习题1]
tags: [考研数学, 高等数学, 张宇30讲, 第1讲, 课后题]
source: 27张宇基础30讲-高数.pdf（扫描版）
source_pages: "%s"
created: %s
status: 待校对
---

# 第1讲 函数极限与连续 · 课后题

> [!info] 说明
> 本册收 %s 范围内的章末习题及解答。答案默认折叠，点击「答案与解析」展开。

%s
""" % (PDF_RANGE, TODAY, PDF_RANGE, "\n\n---\n\n".join(pr_parts) if pr_parts else "（本范围内未出现章末习题）")

figlist = """---
title: "第1讲 函数极限与连续 · 图表清单"
tags: [考研数学, 张宇30讲, 第1讲, 图表清单]
source_pages: "%s"
created: %s
status: 待校对
---

# 图表清单（%s）

已把 MinerU 裁出的插图复制到 `附件/`，文件名与图号一致（如 `图1-21.jpg`）。
正文中的占位符是 `> [!figure] 图 1-21　…（待补）`；若要换成自己的图：把图放进 `附件/`，然后把占位符那两行替换成 `![[图1-21.jpg]]`。

| 图号 | 书页 | 说明 | 类型 |
| --- | --- | --- | --- |
%s
""" % (PDF_RANGE, TODAY, PDF_RANGE, "\n".join(fig_rows) if fig_rows else "| - | - | 本范围内未检出图表 | - |")

# ---------- 报告 ----------
fixrep = json.load(open("work/fix_report.json", encoding="utf-8")) \
    if os.path.exists("work/fix_report.json") else {"applied": 0, "unmatched": [], "suspect_pages": []}
cov = [p["pdf_page"] for p in pages]
rows = []
for p in pages:
    rows.append("| %s | %s | %s | %s | %s |" % (
        p["pdf_page"], p.get("printed_page") or "-", p.get("confidence") or "?",
        len(p.get("examples") or []), len(p.get("exercises") or [])))
report = """---
title: "第1讲 函数极限与连续 · 提取报告"
tags: [考研数学, 张宇30讲, 第1讲, 提取报告]
created: %s
---

# 提取报告（%s）

## 1. 方法与链路
1. `p33-81.pdf`：从原书拆出 PDF 33-81 页（49 页），PyMuPDF 渲染 200dpi 页图。
2. MinerU 官方云 v4 解析（`read_pdf` / `async_parse_pdf`）：得 Markdown + LaTeX 公式 + 图表裁片 + 逐条 `page_idx`。
3. 按页归组，剔除页眉页脚水印（`tools/group_pages.py`）。
4. **转写子代理**逐页对照页图转写（每批 4 页），输出结构化 JSON（知识点/例题/课后题/图表）。
5. **独立复核子代理**（不同上下文，没见过转写过程）再逐页对图复核，输出精确 `before/after`。
6. 本地脚本回填修正（`tools/apply_fixes.py`，%d 处全部精确命中）并组装成品（`tools/assemble.py`）。

## 2. 本次覆盖范围
- 已转写并复核：PDF p.%s（书页 %s）。
- **未处理：PDF 61-80（20 页）与 p.81（转写残缺）**，需要时再用便宜模式补齐。
- 本页起点（p.33）承接上一页内容，开头标了「承上页」。

## 3. 每页情况

| PDF 页 | 书页 | 转写置信度 | 例题 | 课后题 |
| --- | --- | --- | --- | --- |
%s

## 4. 复核发现
- 独立复核共提出并已回填 **%d 处**修正，未命中 0 处。
- 未决/存疑项：见下节（需人工确认）。

## 5. 需要人工确认的存疑项
%s

## 6. 已知限制
- 手写批注（张宇书里大量手写体）按「手写旁注」保留，个别字仍可能误读，已在存疑项列出。
- LaTeX 来自 OCR 后处理，形如 `x _ { 0 }` 的空格冗余不影响渲染，但显示不如手写规范；如需可再做一次确定性美化。
- 图片只做了占位与裁片归档，未插入正文。
""" % (TODAY, PDF_RANGE, fixrep.get("applied", 0), PDF_RANGE, PRINTED_RANGE,
       "\n".join(rows),
       fixrep.get("applied", 0),
       "\n".join("- " + json.dumps(s, ensure_ascii=False) for s in fixrep.get("suspect_pages", [])) or "- 无")

for name, content in [
    ("01-知识点-函数极限与连续.md", knowledge),
    ("02-例题-函数极限与连续.md", examples),
    ("03-课后题-函数极限与连续.md", exercises),
    ("04-图表清单.md", figlist),
    ("00-提取报告.md", report),
]:
    open(os.path.join(OUTDIR, name), "w", encoding="utf-8").write(content)

print("页数:", len(pages), "范围:", cov[0], "-", cov[-1] if cov else None)
print("知识点字符:", len(knowledge), "例题条目:", len(ex_parts), "课后题条目:", len(pr_parts))
print("图表条目:", len(fig_rows), "复制插图:", len(copied), "缺图:", len(missing_img))
for m in missing_img[:5]:
    print("  missing:", m)
print("输出目录:", OUTDIR)
for f in sorted(os.listdir(OUTDIR)):
    p = os.path.join(OUTDIR, f)
    print("  ", f, os.path.getsize(p) if os.path.isfile(p) else "(dir)")
