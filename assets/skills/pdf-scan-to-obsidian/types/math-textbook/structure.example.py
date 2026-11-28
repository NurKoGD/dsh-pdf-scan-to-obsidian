# -*- coding: utf-8 -*-
"""确定性结构化脚本（参考实现）—— 把 pages_raw.json 切成 build.py 要的 batch JSON。

这是「不开子代理」那条线的核心：0 额度、可重跑、结果可审计。
换一本书时**只改下面 CONFIG 那一段**，逻辑不用动。

用法：
  python types/math-textbook/structure.example.py \
      --pages-raw work/讲目录/pages_raw.json --out-dir work/讲目录/out \
      --offset 6 --batch-size 8

产出：<out-dir>/batch_01.json … 每个文件形如
  {"batch_id": "batch_01", "pdf_pages": [170,171,…], "pages": [ …页面对象… ]}
页面对象的键必须与 type.json 的 contract 一致（knowledge_md / examples / exercises / figures）。
"""
import argparse
import json
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# ============================== CONFIG ==============================
# 页眉 / 页脚 / 水印：命中就丢（按你的书改）
DROP_PAT = [
    re.compile(r"^考研数[字学]基础\s*30\s*讲"),
    re.compile(r"^高等数学分册$"),
    re.compile(r"^\d{4}年\d{1,2}月\d{1,2}日"),
    re.compile(r"后续更新|公众号|永久联系微信|4550060"),
    re.compile(r"^第[0-9一二三四五六七八九十]+讲\s*"),
    re.compile(r"^[-—_·\s]+$"),
]

# 区块切换（原书的 H2 小节名）
SECTION_KN = ("基础内容精讲",)                  # → knowledge
SECTION_EXERCISE = ("基础习题精练", "习题")     # → exercises
SECTION_ANSWER = ("解答",)                      # → answers

# 条目编号
EXAMPLE_RE = re.compile(r"^[★☆]?\s*例\s*(\d+)\s*[.．]\s*(\d+)")   # 例6.1
EXERCISE_RE = re.compile(r"^[★☆]?\s*(\d+)\s*[.．]\s*(\d+)\s*")     # 6.1

# 解答开始的标记（在同一块里也切开）
SOLUTION_START = re.compile(r"^(证|证明|解|分析|方法[一二三四]|【证】|【解】)")

# 算「新小节」而不是「上一条例题的续写」的开头
KNEW_SECTION = re.compile(r"^(定理|注|公式|[①②③④⑤⑥⑦⑧])")

# 跨页时，第一块是这些开头才认为「上一页的话没说完」
CONT_START = re.compile(r"^(又|则|故|即|由|所以|于是|从而|进而|因此|不妨|显然|综上|得|此时|其中|两边|对上式|移项|注意到|若|设|当|且|有)")

# 有数学含义的插图才保留：{裁片文件名: 说明}
# 留空 = 所有裁片都收（不推荐，二维码/人像会被收进来）
KEEP_FIGURES = {}

# 本书专用的定点修正：[(正则, 替换)]，每条都该在报告里写清依据
FIXES = [
    # (r"=\\frac\{1\}\{2\}\\geq0", r"=\\frac{1}{2}>0"),
]


def is_drop(t):
    t = t.strip()
    return (not t) or any(p.search(t) for p in DROP_PAT)


def norm_math(s):
    """$ x $ -> $x$"""
    return re.sub(r"\$\s*([^$]+?)\s*\$", lambda m: "$%s$" % m.group(1).strip(), s)


def clean_lines(text):
    out = []
    for ln in (text or "").split("\n"):
        ln = norm_math(ln.strip())
        if is_drop(ln):
            continue
        out.append(ln)
    return out


def apply_fixes(s):
    for pat, rep in FIXES:
        s = re.sub(pat, lambda m, r=rep: r, s)
    return s


def main():
    ap = argparse.ArgumentParser(description="pages_raw.json → build.py 的 batch JSON")
    ap.add_argument("--pages-raw", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--offset", type=int, default=0, help="书页 = PDF 页 - offset")
    ap.add_argument("--batch-size", type=int, default=8)
    a = ap.parse_args()

    src = json.load(open(a.pages_raw, encoding="utf-8"))
    data = []
    mode = "knowledge"          # knowledge / exercises / answers
    target = None               # 当前写入目标（knowledge 列表 / 例题 dict / 习题 dict）
    phase = "st"                # 例题内部：st=题干 so=解答
    prev_last = None            # 上一页最后在写的目标（跨页续写）

    def new_page(pdf_page):
        return {"pdf_page": pdf_page, "printed_page": str(pdf_page - a.offset),
                "header": "", "confidence": "high", "notes": "",
                "knowledge_md": "", "examples": [], "exercises": [], "figures": [],
                "_kn": []}

    for p in src:
        page = new_page(p["pdf_page"])
        data.append(page)
        kn = {"kind": "knowledge", "md": page["_kn"], "page": page}
        # 页首：只有「上一页没说完」才续写到上一页的目标，否则开本页新正文
        first = next((it for it in p["items"] if it["type"] in ("text", "equation")), None)
        if first is None:
            cont = False
        elif first["type"] == "equation":
            cont = True
        else:
            head0 = clean_lines(first.get("text"))
            cont = bool(head0 and CONT_START.match(head0[0]))
        target = prev_last if (prev_last is not None and cont) else kn
        phase = "st"

        for it in p["items"]:
            typ = it["type"]

            if typ == "image":
                base = os.path.basename((it.get("img") or "").replace("\\", "/"))
                if KEEP_FIGURES and base not in KEEP_FIGURES:
                    continue
                page["figures"].append({"label": "", "caption": "",
                                        "desc": KEEP_FIGURES.get(base, ""),
                                        "kind": "图", "img": base})
                continue

            if typ == "table":
                continue

            if typ == "equation":
                txt = re.sub(r"^\$\$|\$\$$", "",
                             (it.get("latex") or it.get("text") or "").strip()).strip()
                if txt:
                    if "md" not in target:
                        target = kn
                    target["md"].append("$$%s$$" % norm_math(txt))
                continue

            if typ != "text":
                continue

            level = it.get("level")
            lines = clean_lines(it.get("text"))
            if not lines:
                continue
            head = lines[0]

            # --- 区块切换 ---
            if any(s in head for s in SECTION_EXERCISE) or head == "习题":
                mode, target = "exercises", kn
                continue
            if head in SECTION_ANSWER and level == 2:
                mode = "answers"
                continue
            if any(s in head for s in SECTION_KN):
                mode, target = "knowledge", kn
                continue

            # --- 例题 ---
            m = EXAMPLE_RE.match(head)
            if m and mode == "knowledge":
                ex = {"kind": "example", "label": "例%s.%s" % (m.group(1), m.group(2)),
                      "st": [EXAMPLE_RE.sub("", head).strip()], "so": [], "page": page,
                      "_pg": p["pdf_page"]}
                page["examples"].append(ex)
                target, phase = ex, "st"
                lines, head = lines[1:], (lines[1] if len(lines) > 1 else "")
                if not lines:
                    continue

            # --- 习题题干 ---
            if mode == "exercises":
                m = EXERCISE_RE.match(head)
                if m:
                    pr = {"kind": "exercise", "label": "%s.%s" % (m.group(1), m.group(2)),
                          "st": [head[m.end():].strip()], "page": page}
                    page["exercises"].append(pr)
                    target = pr
                    lines, head = lines[1:], (lines[1] if len(lines) > 1 else "")
                if target.get("kind") == "exercise":
                    target["st"].extend(lines)
                elif "md" in target:
                    target["md"].extend(lines)
                continue

            # --- 答案 ---
            if mode == "answers":
                m = EXERCISE_RE.match(head)
                if m:
                    pr = {"kind": "answer",
                          "label": "%s.%s（续）" % (m.group(1), m.group(2)),
                          "st": [], "ans": [head], "page": page}
                    page["exercises"].append(pr)
                    target = pr
                if target.get("kind") == "answer":
                    target["ans"].extend(lines)
                elif "md" in target:
                    target["md"].extend(lines)
                continue

            # --- 跨页例题：一律当解答续写（选项行除外） ---
            if target.get("kind") == "example" and target.get("_pg") != p["pdf_page"]:
                if not re.match(r"^[（(]\s*[A-D]\s*[）)]", head):
                    phase = "so"

            # --- 小节标题 ---
            if level == 2 and len(head) <= 40 and not SOLUTION_START.match(head):
                dest = target if target.get("kind") == "knowledge" else kn
                dest["md"].append("### " + head)
                dest["md"].extend(lines[1:])
                target = dest
                continue

            # --- 例题内：定理/注 说明例题结束 ---
            if target.get("kind") == "example" and KNEW_SECTION.match(head):
                target, phase = kn, "st"
            # --- 上一页的正文里出现新小节：切到本页正文 ---
            if target.get("kind") == "knowledge" and target.get("page") is not page \
                    and (KNEW_SECTION.match(head) or level == 2):
                target = kn

            # --- 块内按「证/解/分析」切开 ---
            if target.get("kind") == "example":
                if phase == "st" and target["st"] and SOLUTION_START.match(head):
                    phase = "so"
                idx = None
                if phase == "st":
                    for i, ln in enumerate(lines):
                        if i > 0 and SOLUTION_START.match(ln):
                            idx = i
                            break
                if idx is None:
                    (target["st"] if phase == "st" else target["so"]).extend(lines)
                else:
                    target["st"].extend(lines[:idx])
                    phase = "so"
                    target["so"].extend(lines[idx:])
                continue

            # --- 普通正文 ---
            if "md" not in target:
                target, phase = kn, "st"
            target["md"].extend(lines)

        prev_last = target

    # --- 收尾 ---
    for page in data:
        page["knowledge_md"] = apply_fixes("\n\n".join(page.pop("_kn")))
        page["examples"] = [{"label": e["label"],
                             "statement_md": apply_fixes("\n\n".join(e["st"]).strip()),
                             "solution_md": apply_fixes("\n\n".join(e["so"]).strip())}
                            for e in page["examples"]]
        page["exercises"] = [{"label": q["label"],
                              "statement_md": "\n\n".join(q.get("st") or []).strip(),
                              "answer_md": "\n\n".join(q.get("ans") or []).strip()}
                             for q in page["exercises"]]

    os.makedirs(a.out_dir, exist_ok=True)
    for i in range(0, len(data), a.batch_size):
        chunk = data[i:i + a.batch_size]
        n = i // a.batch_size + 1
        path = os.path.join(a.out_dir, "batch_%02d.json" % n)
        json.dump({"batch_id": "batch_%02d" % n,
                   "pdf_pages": [x["pdf_page"] for x in chunk], "pages": chunk},
                  open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("写出", path, "页", chunk[0]["pdf_page"], "-", chunk[-1]["pdf_page"])

    print("共 %d 页 / %d 条例题 / %d 条习题"
          % (len(data),
             sum(len(x["examples"]) for x in data),
             sum(len(x["exercises"]) for x in data)))


if __name__ == "__main__":
    main()
