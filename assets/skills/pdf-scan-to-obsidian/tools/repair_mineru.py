# -*- coding: utf-8 -*-
r"""MinerU 系统性缺陷的确定性修复（0 额度、纯本地、逐条可审计）。

只修"规则明确、可机械判定"的缺陷；有歧义的一律不动，只在报告里点名，留给看图核对。

规则：
  R1/R2  \\to 箭头丢失
         MinerU 把 `\to` 吃掉的形态是"两个空格"：
           `_{n  \infty}`（下标组） / `\underset{x  x_0}` / 行内 `$\Delta x  0$`
         判别范围取"最内层花括号组"，组内若出现 \frac/\mathbb/\mathrm/& 等结构 token
         则视为已被弄乱，不自动修，只记 skip + 原因。
  R3     书页码回填：缺 printed_page 的页用 `书页 = PDF 页 - offset` 补（另存字段，不覆盖原值）

用法：
  cd /home/nurkogd/NurKoGD/book
  python tools/repair_mineru.py --pages-raw work/X/pages_raw.json --offset 6 --dry-run
  python tools/repair_mineru.py --pages-raw work/X/pages_raw.json --offset 6 \
      --out-json work/X/pages_raw.fixed.json --report work/reports/repair_report.md
"""
import argparse
import collections
import json
import os
import re

try:
    import sys as _sys
    _sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    _sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

_ap = argparse.ArgumentParser(description="MinerU 系统性缺陷的确定性修复（可审计）")
_ap.add_argument("--pages-raw", required=True, help="group_pages.py 产出的 pages_raw.json")
_ap.add_argument("--offset", type=int, default=None,
                 help="书页 = PDF 页 - offset；给了就回填缺失的 printed_page")
_ap.add_argument("--out-json", default=None, help="修好的 pages_raw（默认 <in>.fixed.json）")
_ap.add_argument("--report", default=None, help="逐条改动报告（markdown）")
_ap.add_argument("--dry-run", action="store_true", help="只报告，不写输出")
_a = _ap.parse_args()

# ------------------------------------------------------------------ 规则定义
# 需要补 \to 的左侧：孤立变量字母 / \Delta x / 下标组 / 右括号
LEFT = (r"(?<![A-Za-z0-9\\])"
        r"(?:[A-Za-z](?![A-Za-z])"
        r"|\\Delta\s*x"
        r"|_\s*\{\s*[A-Za-z0-9\s\\{}^+\-]*\}"
        r"|(?<=[A-Za-z0-9\}])\s*\)"
        r"|(?<![A-Za-z0-9\\])\})")
RIGHT = r"(?:\+\s*)?(?:\\infty|[0-9]|[A-Za-z](?![A-Za-z]))"
GAP = r" {2,}"
BS = chr(92)
ARROW = " " + BS + "to "          # 补进去的字面量：空格 + \to + 空格

# 组内出现这些 token = 该处已被 MinerU 弄乱 / 本来就是别的结构 → 不自动修
SKIP_TOKENS = ["\\frac", "\\mathbb", "\\xrightarrow", "\\tag", "\\begin", "\\end",
               "\\mathrm", "\\text", "\\quad", "\\qquad", "&", "\\sqrt"]
# `0^{+}` 这类"值+上标"做左操作数时方向可能相反（书上常写 0^+ ← x），不自动修
VALUE_SUP = re.compile(r"[0-9]\s*\^\s*\{?\s*[+-]\s*\}?$")
MATH_SEG = re.compile(r"(\$\$.*?\$\$|\$[^$]*\$)", re.S)


def enclosing_group(s, i):
    """返回包含位置 i 的最内层 {...} 组 (start, end)，没有则 None"""
    depth, start = 0, None
    for j in range(i, -1, -1):
        if s[j] == "}":
            depth += 1
        elif s[j] == "{":
            if depth == 0:
                start = j
                break
            depth -= 1
    if start is None:
        return None
    depth = 0
    for k in range(start, len(s)):
        if s[k] == "{":
            depth += 1
        elif s[k] == "}":
            depth -= 1
            if depth == 0:
                return (start, k + 1)
    return None


def context_of(s, m):
    """判 skip 用的上下文：优先最内层花括号组，否则左右各 20 字"""
    g = enclosing_group(s, m.start())
    if g:
        return s[g[0]:g[1]]
    return s[max(0, m.start() - 20):m.end() + 20]


def fix_math(s):
    """在数学串里补 \\to；返回 (新串, 改动列表)"""
    if not s:
        return s, []
    out, changes, pos = [], [], 0
    for m in re.finditer(r"(%s)%s(%s)" % (LEFT, GAP, RIGHT), s):
        left, right = m.group(1), m.group(2)
        ctx = context_of(s, m)
        bad = [t for t in SKIP_TOKENS if t in ctx]
        if VALUE_SUP.search(left):
            bad = ["左侧是 0^{+} 这类值，方向可能相反"]
        if bad:
            changes.append({"kind": "skip", "before": m.group(0), "after": m.group(0),
                            "reason": "、".join(bad)})
            continue
        out.append(s[pos:m.start()])
        out.append(left + ARROW + right)
        changes.append({"kind": "fix", "before": m.group(0), "after": left + ARROW + right,
                        "reason": "双空格=被吃掉的 \\to"})
        pos = m.end()
    out.append(s[pos:])
    return "".join(out), changes


def fix_inline(s):
    """只对正文里的数学段做修复，中文正文不动"""
    if not s:
        return s, []
    res, changes, pos = [], [], 0
    for m in MATH_SEG.finditer(s):
        res.append(s[pos:m.start()])
        new, ch = fix_math(m.group(1))
        res.append(new)
        changes += ch
        pos = m.end()
    res.append(s[pos:])
    return "".join(res), changes


# ------------------------------------------------------------------ 执行
pages = json.load(open(_a.pages_raw, encoding="utf-8"))
all_changes, stats = [], collections.Counter()

for p in pages:
    for it in p["items"]:
        if it["type"] == "equation":
            key, where = "latex", "equation"
        elif it["type"] == "text":
            key, where = "text", "text"
        else:
            continue
        new, ch = (fix_math if key == "latex" else fix_inline)(it.get(key) or "")
        for c in ch:
            c.update({"pdf_page": p["pdf_page"], "printed_page": p.get("printed_page"),
                      "where": where})
            all_changes.append(c)
            stats["R1/R2 " + c["kind"]] += 1
        if not _a.dry_run:
            it[key] = new

if _a.offset is not None:
    for p in pages:
        if not p.get("printed_page"):
            p["printed_page_inferred"] = str(p["pdf_page"] - _a.offset)
            stats["R3 回填页码"] += 1

fixed_n, skip_n = stats["R1/R2 fix"], stats["R1/R2 skip"]

# ------------------------------------------------------------------ 输出
if not _a.dry_run:
    out_json = _a.out_json or re.sub(r"\.json$", "", _a.pages_raw) + ".fixed.json"
    json.dump(pages, open(out_json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("wrote", out_json)

if _a.report:
    os.makedirs(os.path.dirname(_a.report) or ".", exist_ok=True)
    reasons = collections.Counter(c["reason"] for c in all_changes if c["kind"] == "skip")
    L = ["# MinerU 确定性修复报告（`tools/repair_mineru.py`，0 额度）", "",
         "| 规则 | 动作 | 条数 |", "| --- | --- | --- |",
         "| R1/R2 `%sto` 箭头 | 已补 | %d |" % (BS, fixed_n),
         "| R1/R2 `%sto` 箭头 | 跳过（有歧义，留给看图） | %d |" % (BS, skip_n),
         "| R3 书页码 | 回填（offset=%s） | %d 页 |" % (_a.offset, stats["R3 回填页码"]), ""]
    if reasons:
        L += ["## 跳过原因分布", "", "| 原因 | 条数 |", "| --- | --- |"]
        for r, n in reasons.most_common():
            L.append("| %s | %d |" % (r, n))
        L.append("")
    L += ["## 逐条改动（before → after）", ""]
    if all_changes:
        L += ["| PDF 页 | 书页 | 位置 | 动作 | before | after | 说明 |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
        for c in all_changes:
            L.append("| %s | %s | %s | %s | `%s` | `%s` | %s |" % (
                c["pdf_page"], c.get("printed_page") or "-",
                "公式" if c["where"] == "equation" else "正文",
                "补 `%sto`" % BS if c["kind"] == "fix" else "**跳过**",
                c["before"].replace("|", BS + "|"), c["after"].replace("|", BS + "|"),
                c.get("reason", "")))
    else:
        L.append("（无改动）")
    open(_a.report, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("wrote", _a.report)

print("已补 %sto：%d 处；跳过（需看图）：%d 处；回填页码：%d 页"
      % (BS, fixed_n, skip_n, stats["R3 回填页码"]))
for c in all_changes[:12]:
    print("  p%-4s %-8s %-4s %-22r -> %r" % (c["pdf_page"], c["where"], c["kind"],
                                             c["before"], c["after"]))
