# -*- coding: utf-8 -*-
r"""本地确定性检查：不调用模型，抓结构性/规范性问题。
检查项：水印残留、禁用定界符、$$ 配对、\left/\right 配对、\begin/\end 配对、
       图表占位两行是否成对、页码缺漏、例题/习题编号重复与断号。
产出 work/check_report.json
"""
import argparse
import json
import sys

# --- 让脚本在两个 Python（Windows Anaconda / WSL）下都能正常输出中文 ---
try:
    import sys as _sys
    _sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    _sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import glob
import os
import re
import collections

WATERMARK = re.compile(r"后续更新|公众号|永久联系|4550060|有机研")
# 题号：例2.13 / 习题 2.1 / 注例1 / 基础习题精练里的裸编号 3.1（书里课后题就是裸编号）
LABEL_RE = re.compile(r"(注例|例|习题)?\s*(\d+)\s*\.\s*(\d+)")
# 本来就没有数字题号的标签（张宇书里的"注例""一题一练"等），不算异常
NO_NUM_OK = re.compile(r"^(注例\d*|题一练|一题一练|习题|解答|无编号|例\d+|练习\d*)$")

_ap = argparse.ArgumentParser(description="确定性检查（水印/定界符/公式配对/图表占位/编号连续性）")
_ap.add_argument("--work-dir", default="work")
_ap.add_argument("--sub", default="out", help="检查哪个子目录：out（转写）或 fixed（已回填）")
_ap.add_argument("--pages", default="", help='期望覆盖的页段，如 "82-124"；默认取数据的最小～最大页')
_ap.add_argument("--type", dest="type_id", default="",
                 help="按教材类型的 contract 一并验收（types/<id>/type.json）")
_a = _ap.parse_args()
WORK = _a.work_dir
SUB = _a.sub

# 类型契约（可选）
TYPE = None
if _a.type_id:
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import pdfscan_types
        TYPE = pdfscan_types.load(_a.type_id)
    except Exception as e:
        raise SystemExit("装载类型 %r 失败：%r" % (_a.type_id, e))
    print("按类型验收：%s（%s）" % (TYPE.get("name") or TYPE["_id"], TYPE["_id"]))
_CONTRACT = (TYPE or {}).get("_contract") or {}
_PAGE_REQ = _CONTRACT.get("page_required") or []
_ITEM_REQ = {k[:-len("_required")]: v for k, v in _CONTRACT.items()
             if k.endswith("_required") and k != "page_required" and isinstance(v, list)}
_ANY_OF = _CONTRACT.get("at_least_one") or []

issues = collections.defaultdict(list)
stats = collections.Counter()
labels = []          # (kind, lecture, num, pdf_page, is_cont)
pages_all = []

for f in sorted(glob.glob(os.path.join(WORK, SUB, "batch_*.json"))):
    bid = os.path.basename(f)[:-5]
    doc = json.load(open(f, encoding="utf-8"))
    for p in doc["pages"]:
        pages_all.append((p["pdf_page"], bid))
        # --- 类型契约：字段在不在 ---
        if TYPE:
            miss = [k for k in _PAGE_REQ if k not in p]
            if miss:
                issues["类型契约·缺页面字段"].append(
                    {"batch": bid, "page": p["pdf_page"], "missing": miss})
            if _ANY_OF and not any(p.get(k) for k in _ANY_OF):
                issues["类型契约·整页为空"].append(
                    {"batch": bid, "page": p["pdf_page"], "fields": _ANY_OF})
            for kind, req in _ITEM_REQ.items():
                plural = {"example": "examples", "exercise": "exercises",
                          "figure": "figures", "item": "items"}.get(kind, kind + "s")
                for i, it in enumerate(p.get(plural) or []):
                    miss = [k for k in req if k not in it]
                    if miss:
                        issues["类型契约·%s缺字段" % kind].append(
                            {"batch": bid, "page": p["pdf_page"], "index": i, "missing": miss})
        texts = {"knowledge_md": p.get("knowledge_md") or ""}
        for k in ("examples", "exercises"):
            for i, it in enumerate(p.get(k) or []):
                texts["%s[%d].statement" % (k, i)] = it.get("statement_md") or ""
                texts["%s[%d].answer" % (k, i)] = it.get("solution_md") or it.get("answer_md") or ""
                lab = (it.get("label") or "").strip()
                m = LABEL_RE.search(lab)
                if m:
                    kind = m.group(1) or "习题"      # 裸编号 = 章末基础习题精练的题号
                    labels.append((kind, m.group(2), m.group(3), p["pdf_page"], "续" in lab))
                elif NO_NUM_OK.match(lab) or not lab:
                    stats["非编号条目"] += 1
                else:
                    issues["无法解析题号的条目"].append({"batch": bid, "page": p["pdf_page"], "label": lab})
        if (not TYPE or "knowledge_md" in _PAGE_REQ) and \
                not texts["knowledge_md"].strip() and not (p.get("examples") or p.get("exercises")):
            issues["空白页"].append({"batch": bid, "page": p["pdf_page"]})
        for name, t in texts.items():
            if not t:
                continue
            stats["含正文段落数"] += 1
            if WATERMARK.search(t):
                issues["水印残留"].append({"batch": bid, "page": p["pdf_page"], "field": name})
            if re.search(r"(?<!\\)\\[\[\(]", t):
                issues["禁用定界符"].append({"batch": bid, "page": p["pdf_page"], "field": name})
            if t.count("$$") % 2:
                issues["行间公式不成对($$)"].append({"batch": bid, "page": p["pdf_page"], "field": name,
                                                  "count": t.count("$$")})
            nl, nr = len(re.findall(r"\\left(?![a-zA-Z])", t)), len(re.findall(r"\\right(?![a-zA-Z])", t))
            if nl != nr:
                issues["left/right 不配对"].append({"batch": bid, "page": p["pdf_page"], "field": name,
                                                 "left": nl, "right": nr})
            nb = len(re.findall(r"\\begin\{", t))
            ne = len(re.findall(r"\\end\{", t))
            if nb != ne:
                issues["begin/end 不配对"].append({"batch": bid, "page": p["pdf_page"], "field": name,
                                                 "begin": nb, "end": ne})
            nfig = len(re.findall(r">\s*\[!figure\]", t))
            nanch = len(re.findall(r"%%\s*FIG", t))
            if nfig != nanch:
                issues["图表占位不成对"].append({"batch": bid, "page": p["pdf_page"], "field": name,
                                             "figure块": nfig, "FIG注释": nanch, "delta": abs(nfig - nanch)})
            if re.search(r"^[ \t]+\$\$", t, re.M):
                issues["行间公式缩进"].append({"batch": bid, "page": p["pdf_page"], "field": name})

# 页码覆盖
pgs = sorted(p for p, _ in pages_all)
dup = [p for p, c in collections.Counter(pgs).items() if c > 1]
if dup:
    issues["页码重复"].append(sorted(dup))
if _a.pages:
    _lo, _hi = (int(x) for x in _a.pages.split("-"))
else:
    _lo, _hi = (min(pgs), max(pgs)) if pgs else (0, -1)
want = list(range(_lo, _hi + 1))
missing = [p for p in want if p not in pgs]

# 题号连续性（同一类、**同一讲内**分开算；跨讲同号不算重复）
for kind in ("例", "习题"):
    per_lecture = collections.defaultdict(list)
    for k, b, c, pg, cont in labels:
        if k == kind:
            per_lecture[b].append((int(c), cont))
    gap, dbl = [], []
    for b, lst in sorted(per_lecture.items()):
        nums = sorted({n for n, _ in lst})
        gap += ["%s.%d" % (b, n) for n in range(min(nums), max(nums) + 1) if n not in nums] if nums else []
        dbl += ["%s.%d" % (b, n) for n, c in collections.Counter(n for n, cont in lst if not cont).items() if c > 1]
    if gap:
        issues["%s编号断号" % kind].append(gap)
    if dbl:
        issues["%s编号重复(非续写)" % kind].append(dbl)

report = {"pages": len(pages_all), "page_min": min(pgs) if pgs else None,
          "page_max": max(pgs) if pgs else None, "missing_pages": missing,
          "labels": len(labels), "issues": {k: v for k, v in issues.items()}}
json.dump(report, open(os.path.join(WORK, "check_report.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)

print("页数:", len(pages_all), "范围:", report["page_min"], "-", report["page_max"])
print("缺失页:", missing)
print("例题/习题编号条目:", len(labels))
if not issues:
    print("✅ 确定性检查全部通过")
for k, v in issues.items():
    print("⚠️ %s: %d 处" % (k, len(v)))
    for x in v[:6]:
        print("    ", json.dumps(x, ensure_ascii=False)[:200])
