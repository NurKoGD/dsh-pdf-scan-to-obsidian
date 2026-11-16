# -*- coding: utf-8 -*-
"""回填复核修正：把 work/verify/batch_NN.json 里的 before→after 精确替换应用到
work/out/batch_NN.json（只在该页自己的字符串字段内替换）。
纯本地、确定性，不调用模型。
产出：work/fixed/batch_NN.json + work/fix_report.json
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
import glob

_ap = argparse.ArgumentParser(description="把复核结果里的 before/after 精确回填到转写结果")
_ap.add_argument("--work-dir", default="work")
_ap.add_argument("--offset", type=int, default=6,
                 help="书页 = PDF页 - offset，用于补齐被水印遮挡的印刷页码")
_a = _ap.parse_args()
WORK = _a.work_dir
PAGE_OFFSET = _a.offset
OUT = os.path.join(WORK, "out")
VER = os.path.join(WORK, "verify")
FIXED = os.path.join(WORK, "fixed")
os.makedirs(FIXED, exist_ok=True)

STR_FIELDS_PAGE = ("knowledge_md",)
STR_FIELDS_ITEM = ("statement_md", "solution_md", "answer_md", "desc", "caption", "label")


def page_strings(page):
    """返回该页所有可替换字符串 (取值, setter) 列表。"""
    out = []

    def add(get, set_):
        v = get()
        if isinstance(v, str):
            out.append((v, set_))

    add(lambda: page.get("knowledge_md"), lambda s: page.__setitem__("knowledge_md", s))
    for key in ("examples", "exercises", "figures"):
        for i, item in enumerate(page.get(key) or []):
            for f in STR_FIELDS_ITEM:
                if isinstance(item.get(f), str):
                    idx = i
                    out.append((item[f],
                                (lambda k, j, ff: (lambda s: page[k][j].__setitem__(ff, s)))(key, idx, f)))
    return out


report = {"batches": [], "applied": 0, "unmatched": [], "suspect_pages": []}

for of in sorted(glob.glob(os.path.join(OUT, "batch_*.json"))):
    bid = os.path.basename(of)[:-5]
    vf = os.path.join(VER, bid + ".json")
    out_doc = json.load(open(of, encoding="utf-8"))
    if not os.path.exists(vf):
        json.dump(out_doc, open(os.path.join(FIXED, bid + ".json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        report["batches"].append({"batch": bid, "pages": len(out_doc["pages"]),
                                  "applied": 0, "unmatched": 0, "verified": False})
        continue
    ver_doc = json.load(open(vf, encoding="utf-8"))
    by_page = {p["pdf_page"]: p for p in out_doc["pages"]}
    b_applied = b_unmatched = 0

    for vp in ver_doc.get("pages", []):
        pg = by_page.get(vp.get("pdf_page"))
        if pg is None:
            report["unmatched"].append({"batch": bid, "page": vp.get("pdf_page"),
                                        "reason": "page not in out file"})
            continue
        if vp.get("status") == "suspect":
            report["suspect_pages"].append({"batch": bid, "page": vp.get("pdf_page"),
                                            "notes": vp.get("notes", "")[:400]})
        for e in vp.get("errors", []):
            before, after = e.get("before", ""), e.get("after", "")
            if not before:
                report["suspect_pages"].append({"batch": bid, "page": vp.get("pdf_page"),
                                                "kind": e.get("kind"), "note": e.get("note", "")[:400]})
                continue
            hit = 0
            for val, setter in page_strings(pg):
                if before in val:
                    setter(val.replace(before, after))
                    hit += 1
            if hit:
                b_applied += 1
                report["applied"] += 1
            else:
                b_unmatched += 1
                report["unmatched"].append({"batch": bid, "page": vp.get("pdf_page"),
                                            "kind": e.get("kind"), "before": before[:200],
                                            "after": after[:200], "note": e.get("note", "")[:300]})

    # 印刷页码被水印遮挡的页：用已验证一致的固定偏移（书页 = PDF 页码 - 6）补齐，
    # 并同步修正图表占位里的 p.PDFnn 写法
    for pg in out_doc["pages"]:
        if not (pg.get("printed_page") or "").strip():
            pg["printed_page"] = str(pg["pdf_page"] - PAGE_OFFSET)
            report.setdefault("offset_filled", []).append(pg["pdf_page"])
        for c in page_strings(pg):
            val, setter = c
            if ("p.PDF%d" % pg["pdf_page"]) in val:
                setter(val.replace("p.PDF%d" % pg["pdf_page"], "p.%d" % (pg["pdf_page"] - PAGE_OFFSET)))

    json.dump(out_doc, open(os.path.join(FIXED, bid + ".json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    report["batches"].append({"batch": bid, "pages": len(out_doc["pages"]),
                              "applied": b_applied, "unmatched": b_unmatched, "verified": True})

json.dump(report, open(os.path.join(WORK, "fix_report.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("已回填修正:", report["applied"])
print("未能精确匹配:", len(report["unmatched"]))
for b in report["batches"]:
    print(" ", b)
for u in report["unmatched"][:10]:
    print("  [UNMATCHED]", u["batch"], u["page"], u.get("kind"), "|", str(u.get("before"))[:80])
