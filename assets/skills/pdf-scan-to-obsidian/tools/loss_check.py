# -*- coding: utf-8 -*-
"""内容丢失对照（0 额度、纯本地、不调用任何模型）。

对比两级产物，列出「上游有、下游没有」的内容：

  第 1 级  MinerU content_list.json / full.md   →  pages_raw.json（group_pages 归组后）
  第 2 级  pages_raw.json                        →  work/<fixed|out>/batch_*.json（成品来源）

用法：
  cd /home/nurkogd/NurKoGD/book
  python tools/loss_check.py --content-list work/第2讲-82-124/mineru_raw/content_list.json \
      --full-md work/第2讲-82-124/mineru_raw/full.md \
      --pages-raw work/第2讲-82-124/pages_raw.json \
      --images-dir work/第2讲-82-124/mineru_raw/images \
      --page-images pages --offset 6 \
      --out-json work/reports/loss_check.json --out-md work/reports/loss_check.md

检查项：
  A 未映射的条目类型（group_pages 未处理的 type，如 chart）——硬丢失
  B 每页 token 级差分：公式 LaTeX（去空白归一）与数字串
  C 页眉/页脚/页码被丢弃的条目（预期丢弃，列出来让人确认）
  D 图片资源核对：content_list 引用 vs images/ 实际文件 vs 已归组条目
  E 书页码缺失（MinerU 只认出奇数页页码）→ 给出 --offset 建议
  F 可疑 OCR：MinerU 丢掉 \\to 箭头、\\# 之类乱码，计数 + 抽样
  G（可选，给 --batches-dir）pages_raw → 成品 JSON 的第二级差分
"""
import argparse
import collections
import glob
import json
import os
import re
import unicodedata

try:
    import sys as _sys
    _sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    _sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

WATERMARK = re.compile(r"后续更新|公众号|永久联系|4550060|有机研")

_ap = argparse.ArgumentParser(description="内容丢失对照（0 额度）")
_ap.add_argument("--content-list", required=True, help="MinerU content_list.json")
_ap.add_argument("--full-md", default=None, help="MinerU full.md（可选，用于交叉核对）")
_ap.add_argument("--pages-raw", required=True, help="group_pages.py 产出的 pages_raw.json")
_ap.add_argument("--images-dir", default=None, help="MinerU images/ 目录（可选）")
_ap.add_argument("--page-images", default=None, help="渲染的页图目录 pages/（可选，只用于报告页数）")
_ap.add_argument("--offset", type=int, default=None,
                 help="书页 = PDF 页 - offset；未给则从已识别的页码自动推断")
_ap.add_argument("--batches-dir", default=None, help="成品来源目录（work/out 或 work/fixed），做第二级差分")
_ap.add_argument("--out-json", default="work/reports/loss_check.json")
_ap.add_argument("--out-md", default="work/reports/loss_check.md")
_ap.add_argument("--sample", type=int, default=6, help="每类问题在报告里列出的样本数")
_a = _ap.parse_args()


# ---------------- 归一化 ----------------
def squash(s):
    """去掉所有空白 + 常见等价写法，只留字符本体，用于 token 比对。"""
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", s)
    s = re.sub(r"\\left|\\right|\\,|\\;|\\!|\\displaystyle|\\limits|\\nonumber", "", s)
    s = re.sub(r"\s+", "", s)
    return s


NUM_RE = re.compile(r"\d+(?:\.\d+)?")
MATH_SQUASH = re.compile(r"\s+")
TO_STRIP = chr(92) + "to"          # B 项只查"内容有没有丢"，箭头丢失由 F 项负责


def tok(s):
    """token 比对键：与 squash 相同，但忽略 \\to（补箭头不算内容丢失）"""
    return squash(s).replace(TO_STRIP, "")


CIRCLED = {chr(0x2460 + i): str(i + 1) for i in range(20)}      # ①…⑳


def unmath(s):
    """数字比对前的记法归一：圈号→数字、\\frac32 这类简写补花括号。
    目的是不把"同一个数的不同写法"误报成丢失。"""
    s = squash(s)
    for k, v in CIRCLED.items():
        s = s.replace(k, v)
    for _ in range(2):
        s = re.sub(r"\\frac(\d)(\d)", r"\\frac{\1}{\2}", s)
        s = re.sub(r"\\frac(\d)([a-zA-Z])", r"\\frac{\1}{\2}", s)
        s = re.sub(r"\\frac([a-zA-Z])(\d)", r"\\frac{\1}{\2}", s)
        s = re.sub(r"\\frac([a-zA-Z])([a-zA-Z])", r"\\frac{\1}{\2}", s)
    return s


def numbers_of(s):
    return collections.Counter(NUM_RE.findall(unmath(s)))


def latex_of(items, key="latex"):
    out = []
    for it in items:
        if it.get("type") == "equation":
            out.append(it.get(key) or "")
    return out


# ---------------- 读入 ----------------
cl = json.load(open(_a.content_list, encoding="utf-8"))
raw_pages = json.load(open(_a.pages_raw, encoding="utf-8"))
raw_by_page = {p["pdf_page"]: p for p in raw_pages}

cl_by_page = collections.defaultdict(list)
for it in cl:
    cl_by_page[it.get("page_idx", -1)].append(it)

FIRST = min(raw_by_page)
report = {"first_pdf_page": FIRST, "pages": len(raw_pages)}

# ---- A 未映射类型 ----
HANDLED = {"text", "equation", "image", "table", "header", "footer", "page_number"}
unmapped = []
for it in cl:
    if it.get("type") not in HANDLED:
        unmapped.append({"type": it.get("type"), "pdf_page": FIRST + it.get("page_idx", -1),
                         "bbox": it.get("bbox"),
                         "img": it.get("img_path"),
                         "caption": (it.get("chart_caption") or it.get("image_caption") or [])[:1]})
report["unmapped"] = unmapped

# ---- B 每页 token 级差分（公式 + 数字） ----
page_diffs = []
for p in raw_pages:
    idx = p["page_idx"]
    src_eqs = [i.get("text") or "" for i in cl_by_page[idx] if i.get("type") == "equation"]
    dst_eqs = [r.get("latex") or "" for r in p["items"] if r["type"] == "equation"]
    src_set = collections.Counter(tok(x) for x in src_eqs)
    dst_set = collections.Counter(tok(x) for x in dst_eqs)
    eq_lost = list((src_set - dst_set).elements())

    src_txt = " ".join((i.get("text") or "") for i in cl_by_page[idx] if i.get("type") == "text")
    dst_txt = " ".join((r.get("text") or "") for r in p["items"] if r["type"] == "text")
    n_lost = numbers_of(src_txt) - numbers_of(dst_txt)
    wm_stripped = sum(1 for i in cl_by_page[idx] if i.get("type") == "text"
                      and WATERMARK.search(i.get("text") or "")
                      and not WATERMARK.search(WATERMARK.sub("", i.get("text") or "")))
    if eq_lost or n_lost or wm_stripped:
        page_diffs.append({"pdf_page": p["pdf_page"], "printed_page": p.get("printed_page"),
                           "equations_lost": eq_lost[:20], "numbers_lost": dict(n_lost),
                           "watermark_removed": wm_stripped})
report["pages_with_loss"] = page_diffs

# ---- C 丢弃的页眉/页脚/页码 ----
dropped = collections.Counter()
dropped_samples = []
for it in cl:
    t = it.get("type")
    if t in ("header", "footer", "page_number"):
        dropped[t] += 1
        if t == "header" and len(dropped_samples) < 25:
            dropped_samples.append({"pdf_page": FIRST + it.get("page_idx", -1), "text": it.get("text")})
report["dropped_expected"] = dict(dropped)
report["dropped_header_samples"] = dropped_samples

# ---- D 图片资源 ----
# 只统计"插图/表格/图表"这一类条目；公式裁片（equation 的 img_path）另算
FIGTYPES = ("image", "table", "chart")
imgs_ref = [i.get("img_path") for i in cl if i.get("type") in FIGTYPES and i.get("img_path")]
eq_crops = [i.get("img_path") for i in cl if i.get("type") == "equation" and i.get("img_path")]
imgs_grouped = [r["img"] for p in raw_pages for r in p["items"] if r["type"] in ("image", "table")]
on_disk = sorted(os.listdir(_a.images_dir)) if _a.images_dir and os.path.isdir(_a.images_dir) else []
all_ref = imgs_ref + eq_crops
report["images"] = {
    "figure_items_referenced": len(imgs_ref),
    "equation_crops": len(eq_crops),
    "grouped": len(imgs_grouped),
    "on_disk": len(on_disk),
    "referenced_not_grouped": sorted(set(imgs_ref) - set(imgs_grouped)),
    "grouped_not_referenced": sorted(set(imgs_grouped) - set(imgs_ref)),
    "on_disk_unreferenced": sorted(set(os.path.basename(x) for x in on_disk)
                                   - set(os.path.basename(x) for x in all_ref)),
}
# 引用但没归组的，应当正好是 A 类未映射类型（chart）
report["images"]["referenced_not_grouped_is_chart"] = bool(
    report["images"]["referenced_not_grouped"]
    and set(report["images"]["referenced_not_grouped"]) <= {u["img"] for u in unmapped})

# ---- E 书页码缺失 ----
missing_pn = [p["pdf_page"] for p in raw_pages if not p.get("printed_page")]
offset = _a.offset
if offset is None:
    pairs = [(p["pdf_page"], int(re.sub(r"\D", "", p["printed_page"])))
             for p in raw_pages if p.get("printed_page") and re.sub(r"\D", "", p["printed_page"])]
    if pairs:
        offset = collections.Counter(pdf - pr for pdf, pr in pairs).most_common(1)[0][0]
report["offset_inferred"] = offset
report["printed_page_missing"] = missing_pn
# 用 offset 回填后，与 MinerU 识别值不一致的页（可发现错位）
pn_mismatch = []
if offset is not None:
    for p in raw_pages:
        if p.get("printed_page"):
            digits = re.sub(r"\D", "", str(p["printed_page"]))
            if not digits:      # 识别成纯符号/空串的页码，跳过（否则 int('') 会抛异常）
                continue
            got = int(digits)
            if got != p["pdf_page"] - offset:
                pn_mismatch.append({"pdf_page": p["pdf_page"], "mineru": got,
                                    "expected": p["pdf_page"] - offset})
report["printed_page_mismatch"] = pn_mismatch

# ---- F 可疑 OCR：丢 \to 箭头、乱码 ----
def oneline(s, n=110):
    return re.sub(r"\s+", " ", s or "").strip()[:n]


# MinerU 吃掉运算符（主要是 \to）的签名：数学串里出现"两个空格"
GAP_SIG = re.compile(r"(?<![A-Za-z0-9\\])"
                     r"(?:[A-Za-z](?![A-Za-z])|\\Delta\s*x|_\s*\{[^{}]*\})"
                     r" {2,}(?:\+\s*)?(?:\\infty|[0-9]|[A-Za-z](?![A-Za-z]))")
GARBLE_SIG = re.compile(r"\\#|\\varkappa|\\mathrm\{r\}")   # 注意 \mathring{U} 是合法写法，不算乱码
MATH_SPANS = re.compile(r"\$\$.*?\$\$|\$[^$]*\$", re.S)

gap_hits, garbled = [], []
for it in cl:
    t = it.get("type")
    if t == "equation":
        chunks = [it.get("text") or ""]
    elif t == "text":
        chunks = MATH_SPANS.findall(it.get("text") or "")
    else:
        continue
    pg = FIRST + it.get("page_idx", -1)
    for ch in chunks:
        for m in GAP_SIG.finditer(ch):
            gap_hits.append({"pdf_page": pg, "kind": "gap(丢运算符)",
                             "snippet": oneline(it.get("text")), "hit": m.group(0)})
        if GARBLE_SIG.search(squash(ch)):
            garbled.append({"pdf_page": pg, "kind": "garbled",
                            "snippet": oneline(it.get("text"))})
report["suspect_lost_arrow"] = gap_hits[:60]
report["suspect_lost_arrow_count"] = len(gap_hits)
report["suspect_garbled"] = garbled[:60]
report["suspect_garbled_count"] = len(garbled)

# 下游（pages_raw 里）残留多少 —— 跑过 repair_mineru.py 后这里应该降到 0
gap_down, garble_down = [], []
for p in raw_pages:
    for r in p["items"]:
        if r["type"] == "equation":
            chs = [r.get("latex") or ""]
        elif r["type"] == "text":
            chs = MATH_SPANS.findall(r.get("text") or "")
        else:
            continue
        for ch in chs:
            for m in GAP_SIG.finditer(ch):
                gap_down.append({"pdf_page": p["pdf_page"], "hit": m.group(0),
                                 "snippet": oneline(r.get("latex") or r.get("text"))})
            if GARBLE_SIG.search(squash(ch)):
                garble_down.append({"pdf_page": p["pdf_page"],
                                    "snippet": oneline(r.get("latex") or r.get("text"))})
report["suspect_downstream"] = {"gap": len(gap_down), "garbled": len(garble_down),
                                "gap_samples": gap_down[:20],
                                "garbled_samples": garble_down[:20]}

# ---- H 版面墨水 vs MinerU 文本量（找"有字但没识别出来"的页） ----
ink = None
if _a.page_images and os.path.isdir(_a.page_images):
    ink = []
    for p in raw_pages:
        fn = os.path.join(_a.page_images, "p%03d.png" % p["pdf_page"])
        if not os.path.exists(fn):
            continue
        try:
            import pymupdf as fitz
        except ImportError:
            try:
                import fitz
            except ImportError:
                ink = None
                break
        px = fitz.Pixmap(fn)
        n = px.n                      # 通道数（RGB=3，灰度=1，含 alpha 会 +1）
        s, stride, w, h, step = px.samples, px.stride, px.width, px.height, 4
        dark = tot = 0
        for y in range(0, h, step):
            base = y * stride
            for x in range(0, w, step):
                o = base + x * n
                v = (s[o] + s[o + 1] + s[o + 2]) // 3 if n >= 3 else s[o]
                tot += 1
                if v < 160:
                    dark += 1
        chars = sum(len(r.get("text") or "") for r in p["items"] if r["type"] == "text")
        chars += sum(len(r.get("latex") or "") for r in p["items"] if r["type"] == "equation")
        # 表格正文与图题也算"识别出来的内容"，否则整页表格会被误判成漏识别
        chars += sum(len(re.sub(r"<[^>]+>", "", r.get("body") or ""))
                     for r in p["items"] if r["type"] == "table")
        chars += sum(len(c) for r in p["items"] if r["type"] in ("image", "table")
                     for c in (r.get("caption") or []))
        ink.append({"pdf_page": p["pdf_page"], "printed_page": p.get("printed_page"),
                    "ink": round(dark / max(tot, 1), 4), "chars": chars,
                    "chars_per_ink": round(chars / max(dark / max(tot, 1), 1e-6), 1),
                    "items": len(p["items"])})
    if ink:
        vals = sorted(x["chars_per_ink"] for x in ink)
        med = vals[len(vals) // 2]
        mad = sorted(abs(v - med) for v in vals)[len(vals) // 2] or 1.0
        for x in ink:
            x["robust_z"] = round((x["chars_per_ink"] - med) / (1.4826 * mad), 1)
        report["ink_stats"] = {"median_chars_per_ink": med, "mad": mad}
        # 墨水不少但字符明显偏少 → 疑似漏识别
        report["thin_pages"] = sorted([x for x in ink if x["robust_z"] < -1.5],
                                      key=lambda x: x["robust_z"])
report["ink_table"] = ink

# ---- G 第二级：pages_raw → 成品 JSON ----
lvl2 = None
if _a.batches_dir and glob.glob(os.path.join(_a.batches_dir, "batch_*.json")):
    got = collections.defaultdict(collections.Counter)      # 必须带重数，否则重复出现的数字会假报丢失
    for f in sorted(glob.glob(os.path.join(_a.batches_dir, "batch_*.json"))):
        for p in json.load(open(f, encoding="utf-8"))["pages"]:
            blob = " ".join([p.get("knowledge_md") or ""]
                            + [x for e in (p.get("examples") or []) + (p.get("exercises") or [])
                               for x in (e.get("label") or "", e.get("statement_md") or "",
                                         e.get("solution_md") or "", e.get("answer_md") or "")])
            got[p["pdf_page"]].update(NUM_RE.findall(unmath(blob)))
    lvl2 = []
    for p in raw_pages:
        src = " ".join([r.get("text") or "" for r in p["items"] if r["type"] == "text"]
                       + [r.get("latex") or "" for r in p["items"] if r["type"] == "equation"])
        lost = numbers_of(src) - got.get(p["pdf_page"], collections.Counter())
        if lost:
            lvl2.append({"pdf_page": p["pdf_page"], "numbers_lost": dict(lost)})
report["level2_pages_raw_to_product"] = lvl2

# ---------------- 写报告 ----------------
os.makedirs(os.path.dirname(_a.out_json) or ".", exist_ok=True)
json.dump(report, open(_a.out_json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

S = _a.sample
L = []
L.append("# 内容丢失对照（`tools/loss_check.py`，0 额度、纯本地）\n")
L.append("对比链路：MinerU `content_list.json` → `pages_raw.json`（归组后）%s\n"
         % ("→ 成品 `%s`" % _a.batches_dir if _a.batches_dir else "（成品尚未生成，只做第一级）"))
L.append("## A 未映射的条目类型（硬丢失）\n")
if unmapped:
    L.append("| 类型 | PDF 页 | bbox | 裁片 | 图题 |")
    L.append("| --- | --- | --- | --- | --- |")
    for u in unmapped:
        L.append("| `%s` | %s | %s | %s | %s |" % (u["type"], u["pdf_page"], u["bbox"],
                                                   os.path.basename(u["img"] or ""),
                                                   (u["caption"] or [""])[0]))
    by = collections.Counter(u["type"] for u in unmapped)
    L.append("\n合计：%s。这些条目 `group_pages.py` 不识别，归组时被整条丢掉。\n"
             % "、".join("%s×%d" % (k, v) for k, v in by.items()))
else:
    L.append("无。\n")
L.append("## B 每页 token 级差分（公式 / 数字串）\n")
if page_diffs:
    L.append("| PDF 页 | 书页 | 丢失公式 | 丢失数字串 | 水印剔除 |")
    L.append("| --- | --- | --- | --- | --- |")
    for d in page_diffs[:S]:
        L.append("| %s | %s | %s | %s | %s |" % (d["pdf_page"], d["printed_page"] or "-",
                                                 len(d["equations_lost"]), d["numbers_lost"],
                                                 d["watermark_removed"]))
    if len(page_diffs) > S:
        L.append("| … | | 共 %d 页有差分，见 JSON | | |" % len(page_diffs))
    for d in page_diffs[:3]:
        for e in d["equations_lost"][:2]:
            L.append("\n- p.%s 公式丢失样本：`%s`" % (d["pdf_page"], e[:120]))
else:
    L.append("无差分：归组后公式与数字串全部保留。\n")
L.append("\n## C 预期丢弃项（页眉 / 页脚 / 页码）\n")
L.append("计数：%s\n" % (report["dropped_expected"] or "无"))
L.append("页眉抽样（应只含书名/讲名/水印，若出现正文内容即为误判）：\n")
for s in dropped_samples[:8]:
    L.append("- p.%s：`%s`" % (s["pdf_page"], s["text"]))
L.append("\n## D 图片资源核对\n")
i = report["images"]
L.append("- 插图/表格/图表条目引用：%d；公式裁片：%d；`images/` 实际文件：%d"
         % (i["figure_items_referenced"], i["equation_crops"], i["on_disk"]))
L.append("- 已归组的插图/表格条目：%d" % i["grouped"])
L.append("- 引用但未归组：%d %s" % (len(i["referenced_not_grouped"]),
                                 "（全部是上面 A 类 chart，可解释）"
                                 if i["referenced_not_grouped_is_chart"] else "（⚠️ 需要人工看）"))
L.append("- 归组但没有引用：%d" % len(i["grouped_not_referenced"]))
L.append("- `images/` 里没有任何条目引用的文件：%d" % len(i["on_disk_unreferenced"]))
L.append("\n## E 书页码覆盖\n")
L.append("- 推断 offset（书页 = PDF 页 − offset）：%s" % report["offset_inferred"])
L.append("- MinerU 未识别出页码的页：%s" % (report["printed_page_missing"] or "无"))
L.append("- 识别值与推断值不一致的页：%s" % (report["printed_page_mismatch"] or "无"))
L.append("\n## F 可疑 OCR\n")
L.append("- MinerU 原始产物里被吃掉的运算符（`\\to` 等，签名=数学串里的双空格）：**%d 处**"
         % report["suspect_lost_arrow_count"])
for g in report["suspect_lost_arrow"][:6]:
    L.append("  - p.%s 命中 `%s` ｜ %s" % (g["pdf_page"], g.get("hit", ""), g["snippet"]))
L.append("- MinerU 原始产物里疑似乱码（`\\#` / `\\varkappa` 等）：**%d 处**"
         % report["suspect_garbled_count"])
for g in report["suspect_garbled"][:S]:
    L.append("  - p.%s：`%s`" % (g["pdf_page"], g["snippet"]))
d = report.get("suspect_downstream") or {}
L.append("- **当前 pages_raw 里的残留**：被吃掉的运算符 **%d 处**、乱码 **%d 处**"
         % (d.get("gap", 0), d.get("garbled", 0)))
for g in (d.get("gap_samples") or [])[:6]:
    L.append("  - 残留 p.%s 命中 `%s` ｜ %s" % (g["pdf_page"], g.get("hit", ""), g["snippet"]))
L.append("\n## H 版面墨水 vs 识别文本量（找漏识别的页）\n")
if ink:
    L.append("每页按 4 像素抽样统计深色像素占比（墨水），与 MinerU 抽出的字符数对比；"
             "字符/墨水比显著偏低 = 有版面内容但没识别出文本。\n")
    L.append("| PDF 页 | 书页 | 墨水占比 | 字符数 | 字符/墨水 | 偏离度 | 条目数 |")
    L.append("| --- | --- | --- | --- | --- | --- | --- |")
    for x in sorted(ink, key=lambda x: x["robust_z"])[:8]:
        L.append("| %s | %s | %s | %s | %s | %s | %s |" % (x["pdf_page"], x["printed_page"] or "-",
                                                           x["ink"], x["chars"], x["chars_per_ink"],
                                                           x["robust_z"], x["items"]))
    L.append("\n中位数 %s 字符/墨水；下面这些页偏离 > 1.5 MAD（越负越可疑）："
             % report.get("ink_stats", {}).get("median_chars_per_ink"))
    for x in report.get("thin_pages", []):
        L.append("- p.%s：偏离 %s，仅 %d 字（墨水 %s）" % (x["pdf_page"], x["robust_z"], x["chars"], x["ink"]))
    if not report.get("thin_pages"):
        L.append("- 无（各页文本量与版面密度一致）")
else:
    L.append("未提供 `--page-images`，跳过。\n")
if lvl2 is not None:
    L.append("\n## G 第二级：pages_raw → 成品\n")
    L.append("数字串丢失的页数：%d\n" % len(lvl2))
    for d in lvl2[:S]:
        L.append("- p.%s：%s" % (d["pdf_page"], d["numbers_lost"]))
open(_a.out_md, "w", encoding="utf-8").write("\n".join(L) + "\n")

print("未映射类型 %d；有差分页 %d；丢箭头 %d；乱码 %d；offset=%s；页码缺失 %d 页"
      % (len(unmapped), len(page_diffs), report["suspect_lost_arrow_count"],
         report["suspect_garbled_count"], report["offset_inferred"], len(missing_pn)))
print("wrote", _a.out_json)
print("wrote", _a.out_md)
