# -*- coding: utf-8 -*-
"""把 MinerU 的 content_list.json 按页归组，生成：
  work/pages_raw.json  —— 逐页条目（给子代理做逐页转写+复核）
  work/pages_raw.md    —— 人可读的逐页清单（含页眉/页脚标记，便于核对）
确定性处理：不调用任何模型。
"""
import argparse
import json

# --- 让脚本在两个 Python（Windows Anaconda / WSL）下都能正常输出中文 ---
try:
    import sys as _sys
    _sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    _sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import os
import re
import collections

_ap = argparse.ArgumentParser(description="把 MinerU 的 content_list.json 按页归组（去页眉页脚水印）")
_ap.add_argument("--raw", default="work/mineru_raw/content_list.json")
_ap.add_argument("--first-page", type=int, required=True, help="page_idx 0 对应的真实 PDF 页码")
_ap.add_argument("--out-json", default="work/pages_raw.json")
_ap.add_argument("--out-md", default="work/pages_raw.md")
_a = _ap.parse_args()

RAW = _a.raw
OUT_JSON = _a.out_json
OUT_MD = _a.out_md
FIRST_PDF_PAGE = _a.first_page

WATERMARK = re.compile(r"后续更新|公众号|永久联系|4550060|有机研")


def clean(t):
    if t is None:
        return ""
    return WATERMARK.sub("", t).strip()


items = json.load(open(RAW, encoding="utf-8"))
bypage = collections.defaultdict(list)
for it in items:
    bypage[it.get("page_idx", -1)].append(it)

pages = []
for idx in sorted(bypage):
    pdf_page = FIRST_PDF_PAGE + idx
    rows = []
    header = footer = pageno = None
    for it in bypage[idx]:
        t = it.get("type")
        if t == "header":
            header = clean(it.get("text"))
        elif t == "footer":
            footer = clean(it.get("text"))
        elif t == "page_number":
            pageno = clean(it.get("text"))
        elif t == "text":
            rows.append({"type": "text", "text": clean(it.get("text")),
                         "bbox": it.get("bbox"), "level": it.get("text_level")})
        elif t == "equation":
            rows.append({"type": "equation", "latex": it.get("text", "").strip(),
                         "bbox": it.get("bbox")})
        elif t == "image":
            rows.append({"type": "image", "img": it.get("img_path"),
                         "caption": [clean(c) for c in (it.get("image_caption") or [])],
                         "footnote": it.get("image_footnote") or [],
                         "bbox": it.get("bbox")})
        elif t == "chart":
            # MinerU 把"纯图形、无文字层"的插图（函数图像、示意图）标成 chart，
            # 早期版本漏处理会导致整张图丢失，这里按插图收进来。
            rows.append({"type": "image", "kind": "chart", "img": it.get("img_path"),
                         "caption": [clean(c) for c in (it.get("chart_caption") or [])],
                         "footnote": it.get("chart_footnote") or [],
                         "bbox": it.get("bbox")})
        elif t == "table":
            rows.append({"type": "table", "img": it.get("img_path"),
                         "body": it.get("table_body", ""),
                         "caption": [clean(c) for c in (it.get("table_caption") or [])],
                         "bbox": it.get("bbox")})
    pages.append({"pdf_page": pdf_page, "page_idx": idx, "header": header,
                  "printed_page": pageno, "footer": footer, "items": rows})

json.dump(pages, open(OUT_JSON, "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)

with open(OUT_MD, "w", encoding="utf-8") as f:
    for p in pages:
        f.write("\n\n===== PDF p%d | 书页 %s | %s =====\n"
                % (p["pdf_page"], p["printed_page"] or "?", p["header"] or ""))
        for r in p["items"]:
            if r["type"] == "text":
                lvl = " [H%d]" % r["level"] if r.get("level") else ""
                f.write("[TXT%s] %s\n" % (lvl, r["text"]))
            elif r["type"] == "equation":
                f.write("[EQ ] %s\n" % r["latex"].replace("\n", " "))
            elif r["type"] == "image":
                f.write("[IMG] %s  caption=%s\n" % (r["img"], r["caption"]))
            elif r["type"] == "table":
                f.write("[TBL] %s  caption=%s\n" % (r["img"], r["caption"]))
        if p["footer"]:
            f.write("[FOOTER] %s\n" % p["footer"])

# 统计
cnt = collections.Counter(r["type"] for p in pages for r in p["items"])
print("pages:", len(pages), "items:", dict(cnt))
print("wrote", OUT_JSON, OUT_MD)
for p in pages[:2] + pages[-1:]:
    print("sample: pdf p%d printed=%s header=%s items=%d"
          % (p["pdf_page"], p["printed_page"], p["header"], len(p["items"])))
