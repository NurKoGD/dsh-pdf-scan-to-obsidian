# -*- coding: utf-8 -*-
"""把 work/fixed（或 work/out）里的逐页转写结果组装成 Obsidian 成品 + 图表清单 + 提取报告。

参数化版本：输出形态由「教材类型」（types/<id>/type.json + layout.py）决定，
默认（不给 --type）仍是历史上的五件套。
纯本地、确定性，不调用模型。

用法示例：
  python3 tools/build.py --title "第2讲 一元函数微分学的概念与计算" --pdf-range "PDF 82-140" \
      --printed-range "76-134" --tags "考研数学,高等数学,张宇30讲,第2讲" --out-dir output/第2讲-一元函数微分学
"""
import argparse
import collections
import datetime

# --- 让脚本在两个 Python（Windows Anaconda / WSL）下都能正常输出中文 ---
try:
    import sys as _sys
    _sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    _sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import glob
import json
import os
import re
import shutil

WATERMARK = re.compile(r"后续更新|公众号|永久联系|4550060|有机研")
NOTE_RE = re.compile(r"^[（(](本页|承上页|续下页|原书|水印)")
TODAY = datetime.date.today().isoformat()

ap = argparse.ArgumentParser(description="组装 Obsidian 成品（知识点/例题/课后题 + 图表清单 + 提取报告）")
ap.add_argument("--work-dir", default="work")
ap.add_argument("--out-dir", required=True, help="输出目录（vault 内的讲目录）")
ap.add_argument("--title", required=True, help='讲标题，如 "第2讲 一元函数微分学的概念与计算"')
ap.add_argument("--file-stem", default=None, help="文件名主干，默认由 title 去掉讲号生成")
ap.add_argument("--type", dest="type_id", default="",
                help="教材类型 id（types/<id>/type.json）。给了就按该类型的"
                     "布局 / 文件名 / 标签 / 字段契约产出；不给 = 旧的默认五件套")
ap.add_argument("--strict", action="store_true",
                help="类型契约不满足时报错退出（默认只警告）")
ap.add_argument("--tags", default=None,
                help="逗号分隔；不给则用 type.json 的 tags，再不给用旧默认值")
ap.add_argument("--source", default="27张宇基础30讲-高数.pdf（扫描版）")
ap.add_argument("--pdf-range", default="", help='如 "PDF 82-140"')
ap.add_argument("--printed-range", default="", help='如 "76-134"')
ap.add_argument("--attach-dir", default=None, help="附件目录名；不给则用 type.json 的 attach_dir")
ap.add_argument("--use", default="auto", choices=["auto", "fixed", "out"], help="数据来源目录")
ap.add_argument("--pages", default="", help='只组装这个 PDF 页范围，如 "82-104"（用于按讲拆多个成品）')
ap.add_argument("--min-figure-area", type=float, default=8000.0,
                help="无编号插图匹配时的最小 bbox 面积（排除二维码）")
ap.add_argument("--raw-img-dir", default="mineru_raw",
                help="裁片目录（相对 --work-dir）。切成 PaddleOCR/TextIn 后端时传 "
                     "paddle_raw/images 或 textin_raw/images")
ap.add_argument("--layout-file", default="",
                help="自定义输出布局（.py），优先于 --type 的 layout。文件里定义 "
                     "build(ctx) -> [(文件名, 内容), ...]；契约见 layouts/README.md")
ap.add_argument("--backend", default="MinerU 云",
                help="识别后端名称，写进提取报告（如 'PaddleOCR-VL'）")
ap.add_argument("--backend-cmd", default="read_pdf / async_parse_pdf",
                help="识别后端的调用方式，写进提取报告")
args = ap.parse_args()

# ---------------- 类型（type） ----------------
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
TYPE = None
if args.type_id:
    try:
        import pdfscan_types
        TYPE = pdfscan_types.load(args.type_id)
        _err, _warn = pdfscan_types.validate(TYPE)
        if _err:
            raise SystemExit("类型 %r 定义有问题：\n  - %s\n（跑 pdfscan types check %s 看全部）"
                             % (args.type_id, "\n  - ".join(_err), args.type_id))
        for _w in _warn:
            print("类型提示：%s" % _w)
    except ImportError as e:
        raise SystemExit("装载类型失败（%r）。检查 tools/pdfscan_types.py 是否在位。" % e)

WORK = args.work_dir
OUTDIR = args.out_dir
ATTACH_NAME = args.attach_dir or (TYPE or {}).get("attach_dir") or "附件"
ATTACH = os.path.join(OUTDIR, ATTACH_NAME)
STEM = args.file_stem or re.sub(r"^第\s*\d+\s*讲\s*", "", args.title).strip() or args.title
if args.tags is not None:
    TAGS = [t.strip() for t in args.tags.split(",") if t.strip()]
elif TYPE and TYPE.get("tags"):
    TAGS = [t for t in TYPE["tags"]] + [t.strip() for t in [args.title.split()[0]] if t.strip()]
else:
    TAGS = ["考研数学", "高等数学", "张宇30讲"]

# 文件名：来自 type.json 的 files（{stem} 占位），没给类型就用旧默认
_DEFAULT_FILES = {
    "report": "00-提取报告.md",
    "knowledge": "01-知识点-%s.md" % STEM,
    "examples": "02-例题-%s.md" % STEM,
    "exercises": "03-课后题-%s.md" % STEM,
    "figures": "04-图表清单.md",
}
FILES = dict(_DEFAULT_FILES)
if TYPE and TYPE.get("_files"):
    for _k, _v in TYPE["_files"].items():
        FILES[_k] = _v.replace("{stem}", STEM)
if args.layout_file:
    LAYOUT_FILE = args.layout_file
elif TYPE and TYPE.get("_layout"):
    LAYOUT_FILE = TYPE["_layout"]
else:
    LAYOUT_FILE = ""
# 附件目录是本工具的产物：重复组装若不先清空，会留下「图4-0(2).png」这类冗余副本
if os.path.isdir(ATTACH):
    for _f in os.listdir(ATTACH):
        _p = os.path.join(ATTACH, _f)
        if os.path.isfile(_p):
            os.remove(_p)
os.makedirs(ATTACH, exist_ok=True)


# ---------------- 文本规范化 ----------------
def html_table_to_gfm(s):
    """把 MinerU 的简单 HTML 表格转成 GFM 表格（含 rowspan/colspan 的保持 HTML 原样）"""
    def conv(m):
        block = m.group(0)
        if "rowspan" in block or "colspan" in block:
            return block
        rows = re.findall(r"<tr[^>]*>(.*?)</tr>", block, re.S)
        out = []
        for i, r in enumerate(rows):
            cells = [re.sub(r"<[^>]+>", "", c).strip()
                     for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, re.S)]
            if not cells:
                continue
            out.append("| " + " | ".join(c.replace("|", "\\|") for c in cells) + " |")
            if i == 0:
                out.append("|" + " --- |" * len(cells))
        return "\n".join(out) if out else block
    return re.sub(r"<table>.*?</table>", conv, s, flags=re.S)


def norm_text(s):
    if not s:
        return ""
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = html_table_to_gfm(s)
    out = []
    for line in s.split("\n"):
        line = line.rstrip()
        if WATERMARK.search(line) and len(line) < 60:
            continue
        if line.lstrip().startswith("|"):
            line = re.sub(r"\\\|([^|\\]*?)\\\|", r"\\lvert \1\\rvert", line)
        out.append(line)
    s = "\n".join(out)
    s = re.sub(r"\n{3,}", "\n\n", s)
    s = re.sub(r"(?<!\n)\n\$\$", "\n\n$$", s)
    s = re.sub(r"\$\$\n(?!\n)", "$$\n\n", s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def anchor(page):
    return "%%%% PDF p.%s · 书页 %s %%%%" % (page["pdf_page"], page.get("printed_page") or "?")


# ---------------- 读入转写结果 ----------------
src = args.use
if src == "auto":
    src = "fixed" if glob.glob(os.path.join(WORK, "fixed", "batch_*.json")) else "out"
pages = []
for f in sorted(glob.glob(os.path.join(WORK, src, "batch_*.json"))):
    pages += json.load(open(f, encoding="utf-8"))["pages"]
pages.sort(key=lambda p: p["pdf_page"])
if args.pages:
    _a, _b = (int(x) for x in args.pages.split("-"))
    pages = [p for p in pages if _a <= p["pdf_page"] <= _b]
    print("按 --pages %s 过滤后：%d 页" % (args.pages, len(pages)))
if not pages:
    raise SystemExit("没有找到转写结果：%s/%s/batch_*.json" % (WORK, src))

# 复核覆盖情况
verified = {}
for vf in sorted(glob.glob(os.path.join(WORK, "verify", "batch_*.json"))):
    for p in json.load(open(vf, encoding="utf-8")).get("pages", []):
        verified[p["pdf_page"]] = p.get("status", "?")

# ---------------- 插图归档 ----------------
caption2img, page2imgs = {}, {}
for bf in sorted(glob.glob(os.path.join(WORK, "batches", "batch_*.json"))):
    bd = json.load(open(bf, encoding="utf-8"))
    for p in bd["pages"]:
        lst = page2imgs.setdefault(p["pdf_page"], [])
        for it in p["items"]:
            if it["type"] != "image":
                continue
            cap = (it.get("caption") or [""])[0]
            bb = it.get("bbox") or [0, 0, 0, 0]
            area = max(0.0, bb[2] - bb[0]) * max(0.0, bb[3] - bb[1])
            lst.append({"img": it["img"], "area": area, "used": False})
            if cap:
                caption2img.setdefault(cap, it["img"])

raw_img_dir = os.path.join(WORK, args.raw_img_dir)
copied, missing_img = [], []
for p in pages:
    cands = page2imgs.get(p["pdf_page"], [])
    for i, fg in enumerate(p.get("figures") or [], 1):
        cap = (fg.get("caption") or fg.get("label") or "").strip()
        # 1) 转写时记下的裁片文件名最可靠，先用它（MinerU 路径形如 images/xxx.jpg）
        s = None
        _raw = (fg.get("img") or "").strip().replace("\\", "/")
        for _c in (_raw, os.path.basename(_raw), "images/" + os.path.basename(_raw) if _raw else ""):
            if _c and os.path.exists(os.path.join(raw_img_dir, _c)):
                s = _c
                break
        # 2) 退回按图题匹配
        if not s:
            s = caption2img.get(cap)
        # 3) 再退回该页未用过、面积够大的插图（按 MinerU 顺序）
        if not s:
            for c in cands:
                if not c["used"] and c["area"] > args.min_figure_area:
                    s, c["used"] = c["img"], True
                    break
        if not s:
            missing_img.append({"page": p["pdf_page"], "caption": cap})
            continue
        for c in cands:
            if c["img"] == s:
                c["used"] = True
        sp = os.path.join(raw_img_dir, s)
        if not os.path.exists(sp):
            missing_img.append({"page": p["pdf_page"], "caption": cap, "reason": "file gone"})
            continue
        ext = os.path.splitext(s)[1] or ".jpg"
        name = cap if re.match(r"^图\s*\d+-\d+$", cap) else "无编号-%s-%d" % (p["pdf_page"], i)
        dst = os.path.join(ATTACH, name + ext)
        k = 2
        while os.path.exists(dst):
            dst = os.path.join(ATTACH, "%s(%d)%s" % (name, k, ext))
            k += 1
        shutil.copyfile(sp, dst)
        copied.append(os.path.basename(dst))

# ---------------- 合并条目（跨页续写并入本体、去重、抽备注） ----------------
ex_map, pr_map, fig_rows = {}, {}, []


def slot(m, label):
    base = re.sub(r"（续）|\(续\)", "", label or "").strip() or "（无编号）"
    return m.setdefault(base, {"label": base, "pages": [], "st": [], "an": []})


for p in pages:
    for ex in p.get("examples") or []:
        st, so = norm_text(ex.get("statement_md")), norm_text(ex.get("solution_md"))
        if st or so:
            s = slot(ex_map, ex.get("label"))
            s["pages"].append(p)
            if st:
                s["st"].append(st)
            if so:
                s["an"].append(so)
    for pr in p.get("exercises") or []:
        st, an = norm_text(pr.get("statement_md")), norm_text(pr.get("answer_md"))
        if st or an:
            s = slot(pr_map, pr.get("label"))
            s["pages"].append(p)
            if st:
                s["st"].append(st)
            if an:
                s["an"].append(an)
    for fg in p.get("figures") or []:
        fig_rows.append("| %s | %s | %s | %s |" % (
            fg.get("label") or "（无编号）", p.get("printed_page") or "-",
            fg.get("desc") or "", fg.get("kind") or "figure"))


def render(merged, kind):
    out = []
    for base, s in merged.items():
        pg = s["pages"][0]
        plist = sorted({x["pdf_page"] for x in s["pages"]})
        pagetxt = "PDF p.%s · 书页 %s" % (pg["pdf_page"], pg.get("printed_page") or "?")
        if len(plist) > 1:
            pagetxt += "（跨页 " + "、".join("p.%s" % x for x in plist) + "）"
        lines, seen, notes = [], set(), []
        for ln in "\n\n".join(s["st"]).split("\n"):
            k = ln.strip()
            if NOTE_RE.match(k):
                notes.append(k.strip("（）()"))
                continue
            if k:
                # 图表占位两行式必须成对，锚点行可能在两处重复（同页两个"无编号"），不能去重
                pinned = ("%% FIG" in k) or ("[!figure]" in k)
                if k in seen and not pinned:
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
        out.append(block)
    return out


ex_parts, pr_parts = render(ex_map, "example"), render(pr_map, "exercise")
kn_parts = ["%s\n\n%s" % (anchor(p), norm_text(p.get("knowledge_md")))
            for p in pages if norm_text(p.get("knowledge_md"))]

FM = ["---", 'title: "%s · %s"']


def frontmatter(kind, extra=None):
    # 不给类型时保持旧行为（第二条别名用「张宇30讲」）；给了类型就按 type.json 的 alias_prefix
    _alias_prefix = "张宇30讲" if TYPE is None else ((TYPE.get("alias_prefix") or "").strip())
    _alias2 = ("%s %s" % (_alias_prefix, args.title.split()[0])).strip() if args.title else ""
    _aliases = ["%s %s" % (args.title, kind)] + ([_alias2] if _alias2 else [])
    L = ["---",
         'title: "%s · %s"' % (args.title, kind),
         "aliases: [%s]" % ", ".join(_aliases),
         "tags: [%s, %s]" % (", ".join(TAGS), kind),
         "source: %s" % ((TYPE or {}).get("source") or args.source)]
    if args.pdf_range:
        L.append('source_pages: "%s%s"' % (args.pdf_range,
                                           "（书页 %s）" % args.printed_range if args.printed_range else ""))
    L += ["created: %s" % TODAY, "status: 待校对", "---", ""]
    return "\n".join(L)


def build_note(kind, heading, intro, body, extra_head=""):
    return (frontmatter(kind) + "\n# %s · %s\n\n" % (args.title, heading) +
            "> [!info] 说明\n" + "\n".join("> " + l for l in intro) + "\n\n" + extra_head + body + "\n")


f_know = FILES["knowledge"]
f_ex = FILES["examples"]
f_pr = FILES["exercises"]
f_fig = FILES["figures"]
f_rep = FILES["report"]

cover = "%s%s" % (args.pdf_range, "（书页 %s）" % args.printed_range if args.printed_range else "")
knowledge = build_note(
    "知识点", "知识点",
    ["本笔记由扫描页转写生成（子代理对照页图核对 %s 底稿），覆盖 %s。" % (args.backend, cover),
     "⚠️ **未做独立复核**：逐页置信度与存疑点见 [[00-提取报告]]，medium 页建议人工过一眼。",
     "例题与课后题已拆到 [[%s|例题]] 和 [[%s|课后题]]。" % (f_ex[:-3], f_pr[:-3]),
     "图中的 “> [!figure] …（待补）” 是占位符：把图放进 `%s/` 后替换该行即可；图号与页码见 `%%%% FIG … %%%%` 注释（Obsidian 阅读视图不显示）。" % ATTACH_NAME,
     "每页开头有 `%%%% PDF p.NN · 书页 MM %%%%` 定位注释，便于回查原书。"],
    "\n\n---\n\n".join(kn_parts) if kn_parts else "（本范围内无知识点正文）")
examples = build_note(
    "例题", "例题",
    ["本册收 %s 范围内出现的例题（题干 + 解答），按原书顺序排列。" % cover,
     "跨页切开的题目已并入同一编号，并标注跨页页码。"],
    "\n\n---\n\n".join(ex_parts) if ex_parts else "（本范围内未出现例题）")
exercises = build_note(
    "课后题", "课后题",
    ["本册收 %s 范围内的章末习题及解答。" % cover,
     "答案默认折叠，点击「答案与解析」展开。"],
    "\n\n---\n\n".join(pr_parts) if pr_parts else "（本范围内未出现章末习题）")
figlist = build_note(
    "图表清单", "图表清单",
    ["已把 %s 裁出的插图复制到 `%s/`，文件名与图号一致。" % (args.backend, ATTACH_NAME),
     "占位符替换方式：把图放进 `%s/`，再把 `> [!figure] …（待补）` 与紧随的 `%%%% FIG … %%%%` 两行换成 `![[图X-Y.jpg]]`。" % ATTACH_NAME],
    "| 图号 | 书页 | 说明 | 类型 |\n| --- | --- | --- | --- |\n" + ("\n".join(fig_rows) if fig_rows else "| - | - | 未检出图表 | - |"))

# ---------------- 提取报告 ----------------
fixrep = json.load(open(os.path.join(WORK, "fix_report.json"), encoding="utf-8")) \
    if os.path.exists(os.path.join(WORK, "fix_report.json")) else {}
chk = json.load(open(os.path.join(WORK, "check_report.json"), encoding="utf-8")) \
    if os.path.exists(os.path.join(WORK, "check_report.json")) else {}
rows = []
for p in pages:
    v = verified.get(p["pdf_page"])
    rows.append("| %s | %s | %s | %s | %s | %s |" % (
        p["pdf_page"], p.get("printed_page") or "-", p.get("confidence") or "?",
        len(p.get("examples") or []), len(p.get("exercises") or []),
        {"ok": "✅ 通过", "fixed": "✅ 已修正", "suspect": "⚠️ 存疑"}.get(v, "— 未复核")))
nver = len(verified)
n_unver = len([p for p in pages if p["pdf_page"] not in verified])
chkline = "未运行" if not chk else ("✅ 全部通过" if not chk.get("issues") else
                                 "⚠️ " + "、".join("%s×%d" % (k, len(v)) for k, v in chk["issues"].items()))
suspects = ["- p.%s：%s" % (s.get("page"), (s.get("notes") or s.get("note") or "")[:200].replace("\n", " "))
            for s in fixrep.get("suspect_pages", [])]
# 转写代理自己标了 medium/low 的页 + 它写下的存疑点，必须进报告（不能报"无"）
for p in pages:
    c = (p.get("confidence") or "").lower()
    note = re.sub(r"\s+", " ", (p.get("notes") or "")).strip()
    if c in ("medium", "low") or note:
        suspects.append("- p.%s（书页 %s，置信度 %s）：%s"
                        % (p["pdf_page"], p.get("printed_page") or "-", c or "?", note or "（未写说明）"))
for m in missing_img:
    suspects.append("- p.%s：插图占位「%s」未找到对应裁片" % (m.get("page"), m.get("caption") or "无编号"))
ver_line = ("%d 页（另起上下文的子代理逐页对图复核）" % nver) if nver else "**0 页（本次未做独立复核，只有转写时的对图核对）**"

# ---------------- 类型契约校验 ----------------
def check_contract(pages, t):
    """按 type.json 的 contract 检查逐页数据，返回问题列表。"""
    c = (t or {}).get("_contract") or {}
    if not c:
        return []
    page_req = c.get("page_required") or []
    example_req = c.get("example_required") or []
    exercise_req = c.get("exercise_required") or []
    figure_req = c.get("figure_required") or []
    any_of = c.get("at_least_one") or []
    problems = []
    for p in pages:
        miss = [k for k in page_req if k not in p]
        if miss:
            problems.append("p.%s 缺页面字段：%s" % (p.get("pdf_page"), "、".join(miss)))
        if any_of and not any(p.get(k) for k in any_of):
            problems.append("p.%s 的 %s 全为空（疑似整页丢失）"
                            % (p.get("pdf_page"), "/".join(any_of)))
        for i, ex in enumerate(p.get("examples") or [], 1):
            miss = [k for k in example_req if k not in ex]
            if miss:
                problems.append("p.%s 第 %d 条例题缺字段：%s" % (p.get("pdf_page"), i, "、".join(miss)))
        for i, q in enumerate(p.get("exercises") or [], 1):
            miss = [k for k in exercise_req if k not in q]
            if miss:
                problems.append("p.%s 第 %d 条习题缺字段：%s" % (p.get("pdf_page"), i, "、".join(miss)))
        for i, fg in enumerate(p.get("figures") or [], 1):
            miss = [k for k in figure_req if k not in fg]
            if miss:
                problems.append("p.%s 第 %d 张图缺字段：%s" % (p.get("pdf_page"), i, "、".join(miss)))
    return problems


contract_problems = []
if TYPE:
    contract_problems = check_contract(pages, TYPE)
    if contract_problems:
        print("⚠️ 类型契约（%s）有 %d 处不满足："
              % (TYPE.get("name") or TYPE["_id"], len(contract_problems)))
        for s in contract_problems[:12]:
            print("   -", s)
        if len(contract_problems) > 12:
            print("   … 还有 %d 处" % (len(contract_problems) - 12))
        if args.strict:
            raise SystemExit("--strict：类型契约不满足，未写出任何文件。")
    else:
        print("类型契约（%s）：✅ 通过" % (TYPE.get("name") or TYPE["_id"]))

rep = ["---", 'title: "%s · 提取报告"' % args.title, "tags: [%s, 提取报告]" % ", ".join(TAGS),
       'source_pages: "%s"' % cover, "created: %s" % TODAY, "status: 待校对", "---", "",
       "# 提取报告 · %s（%s）" % (args.title, cover), ""]
if TYPE:
    rep += ["**产物类型**：%s（`%s`）%s" % (TYPE.get("name") or TYPE["_id"], TYPE["_id"],
                                        "—— " + TYPE["description"] if TYPE.get("description") else ""),
            ""]
    if TYPE.get("report_notes"):
        rep += ["> " + TYPE["report_notes"], ""]
    if contract_problems:
        rep += ["**类型契约**：⚠️ %d 处不满足（详见 `pdfscan types check %s`）" % (
            len(contract_problems), TYPE["_id"]), ""]
rep += [
       "## 1. 方法与链路",
       "1. 拆页 + 渲染页图（`tools/pdf_prep.py`）",
       "2. %s 解析（`%s`）→ Markdown + LaTeX + 逐条 page_idx/bbox + 插图裁片" % (args.backend, args.backend_cmd),
       "3. 按页归组、去页眉页脚水印（`tools/group_pages.py`）",
       "3b. 确定性修复（丢 `\\to`、页码误识等，逐条可审计）+ 页码回填（`tools/repair_mineru.py`）",
       "4. 逐页转写（子代理，对照页图核对 %s 底稿）→ 结构化 JSON" % args.backend,
       "5. 独立复核（另起上下文）：**本次未做**",
       "6. 回填（`tools/apply_fixes.py`）→ 确定性检查（`tools/check_batches.py`）→ 内容丢失对照（`tools/loss_check.py`）→ 组装（`tools/build.py`）", "",
       "## 2. 覆盖与复核强度", "",
       "| 项目 | 结果 |", "| --- | --- |",
       "| 覆盖页数 | %d 页（%s） |" % (len(pages), cover),
       "| 转写（子代理对图核对） | %d 页 |" % len(pages),
       "| 独立复核（另一上下文） | %s |" % ver_line,
       "| 确定性检查 | %s |" % chkline,
       "| 回填修正数 | %s |" % fixrep.get("applied", 0),
       "| 插图归档 | %d 张（缺 %d 条占位） |" % (len(copied), len(missing_img)),
       "| 置信度分布 | %s |" % "、".join(
           "%s %d 页" % (k, v) for k, v in sorted(
               collections.Counter((p.get("confidence") or "?") for p in pages).items())), "",
       "## 3. 每页情况", "",
       "| PDF 页 | 书页 | 转写置信度 | 例题 | 课后题 | 独立复核 |",
       "| --- | --- | --- | --- | --- | --- |"] + rows + [
       "", "## 4. 需要人工确认的存疑项"] + (suspects or ["- 无"]) + [
       "", "## 5. 已知限制",
       "- **本次未做独立复核**：转写代理看的是同一批页图、同一个上下文，字符级错误仍可能存在；"
       "置信度 medium 的页尤其需要人工过一眼。",
       "- 蓝色手写批注与公式重叠的位置无法由脚本修复，转写时已按页图重写，个别字仍可能误读。",
       "- 手写批注按「手写旁注」保留，个别字仍可能误读。",
       "- 插图只做占位与裁片归档，未插入正文；把图放进 `附件/` 后替换占位两行即可。"]
report = "\n".join(rep) + "\n"

# ---------------- 输出布局：默认五件套 / --layout-file / --type 的 layout ----------------
outputs = [(f_know, knowledge), (f_ex, examples), (f_pr, exercises),
           (f_fig, figlist), (f_rep, report)]

if LAYOUT_FILE:
    import layout_loader
    _ctx = {
        "args": args,
        "pages": pages,
        "type": {k: v for k, v in (TYPE or {}).items() if not k.startswith("_")},
        "files": FILES,
        "stem": STEM,
        "title": args.title,
        "tags": TAGS,
        "today": TODAY,
        "out_dir": OUTDIR,
        "cover": cover,
        # 已切好的片段：拼起来就是默认五件套的正文
        "parts": {"knowledge": kn_parts, "examples": ex_parts,
                  "exercises": pr_parts, "figures": fig_rows},
        # 默认五件套的成品全文，自定义布局可以直接改造它们
        "notes": {"knowledge": knowledge, "examples": examples,
                  "exercises": exercises, "figures": figlist, "report": report},
        "report_data": {"verified_pages": nver, "check_line": chkline,
                        "copied_images": len(copied), "missing_images": missing_img,
                        "check": chk, "fix_report": fixrep,
                        "contract_problems": contract_problems},
        "helpers": {"frontmatter": frontmatter, "build_note": build_note,
                    "anchor": anchor, "norm_text": norm_text},
    }
    try:
        outputs, _label = layout_loader.run_layout(LAYOUT_FILE, _ctx)
    except layout_loader.LayoutError as e:
        raise SystemExit("布局错误：%s" % e)
    print("布局：%s（%s）" % (_label, os.path.basename(LAYOUT_FILE)))

for name, content in outputs:
    open(os.path.join(OUTDIR, name), "w", encoding="utf-8").write(content)

print("页数 %d（PDF %d-%d）；知识点 %d 段；例题 %d；课后题 %d；图表 %d；插图 %d；缺图 %d"
      % (len(pages), pages[0]["pdf_page"], pages[-1]["pdf_page"], len(kn_parts),
         len(ex_parts), len(pr_parts), len(fig_rows), len(copied), len(missing_img)))
print("复核覆盖 %d/%d 页；确定性检查：%s" % (nver, len(pages), chkline))
print("输出：" + OUTDIR)
for n in sorted(os.listdir(OUTDIR)):
    p = os.path.join(OUTDIR, n)
    print("  ", n, os.path.getsize(p) if os.path.isfile(p) else "(dir)")
