# -*- coding: utf-8 -*-
"""校验 content_list.json —— 多商家后端的"同构契约"验收入口。

    python tools/validate_content_list.py --raw work/paddle_raw/content_list.json
    python tools/validate_content_list.py --raw … --first-page 82 --expect-pages 82-140
    python tools/validate_content_list.py --raw … --strict --json

为什么要它：所有识别后端（MinerU / PaddleOCR-VL / TextIn / 以后新增的）都必须产出
同构的 content_list.json，下游 group_pages → repair → build 才不用认厂商。
新写一个 adapt_*.py 时，跑通这个校验就算对上了靶子。

退出码：0 = 无错误（警告不算），1 = 有错误（--strict 下警告也算错误），2 = 文件/参数问题。
"""
import argparse
import collections
import json
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

KNOWN_TYPES = {"text", "equation", "image", "chart", "table",
               "header", "footer", "page_number"}
TEXT_TYPES = {"text", "equation", "header", "footer", "page_number"}
IMG_TYPES = {"image", "chart", "table"}
WATERMARK = re.compile(r"后续更新|公众号|永久联系|4550060|有机研")
BAD_DELIMS = [("\\[", "\\]"), ("\\(", "\\)")]

ap = argparse.ArgumentParser(description="校验 content_list.json 是否满足内部契约")
ap.add_argument("--raw", required=True, help="content_list.json 路径")
ap.add_argument("--first-page", type=int, default=0,
                help="page_idx 0 对应的真实 PDF 页码（用于页码范围检查）")
ap.add_argument("--expect-pages", default="", help='期望覆盖的真实页码范围，如 "82-140"')
ap.add_argument("--images-dir", default="", help="裁片目录；默认取 content_list.json 所在目录")
ap.add_argument("--strict", action="store_true", help="把警告也当错误")
ap.add_argument("--json", action="store_true", help="输出机器可读报告")
a = ap.parse_args()

errors, warnings = [], []
report = {"raw": a.raw, "errors": errors, "warnings": warnings}


def err(msg):
    errors.append(msg)


def warn(msg):
    warnings.append(msg)


if not os.path.isfile(a.raw):
    print("找不到文件：%s" % a.raw)
    sys.exit(2)
try:
    # utf-8-sig：容忍 Windows 工具写出的 BOM
    data = json.load(open(a.raw, encoding="utf-8-sig"))
except Exception as e:
    print("JSON 解析失败：%r" % (e,))
    sys.exit(2)

if not isinstance(data, list):
    print("顶层必须是列表（MinerU 同构），实际是 %s" % type(data).__name__)
    sys.exit(2)
if not data:
    print("列表是空的：这份识别结果没有任何条目")
    sys.exit(1)

base_dir = a.images_dir or os.path.dirname(os.path.abspath(a.raw))
type_counts = collections.Counter()
by_page = collections.Counter()
unknown_types = collections.Counter()
missing_img = []
empty_text = 0

for i, it in enumerate(data):
    where = "第 %d 条" % i
    if not isinstance(it, dict):
        err("%s 不是对象" % where)
        continue
    t = it.get("type")
    if not t:
        err("%s 缺 type" % where)
        continue
    type_counts[t] += 1
    if t not in KNOWN_TYPES:
        unknown_types[t] += 1

    idx = it.get("page_idx")
    if idx is None:
        err("%s（type=%s）缺 page_idx" % (where, t))
    elif not isinstance(idx, int) or idx < 0:
        err("%s（type=%s）page_idx 非法：%r" % (where, t, idx))
    else:
        by_page[idx] += 1

    if t in TEXT_TYPES:
        txt = it.get("text")
        if not isinstance(txt, str) or not txt.strip():
            empty_text += 1
            warn("%s（type=%s）text 为空" % (where, t))
        else:
            for op, cl in BAD_DELIMS:
                if op in txt or cl in txt:
                    warn("%s（type=%s）含禁用定界符 %s…%s（Obsidian 不渲染，应改 $…$）"
                         % (where, t, op, cl))
            if txt.count("$$") % 2:
                warn("%s（type=%s）$$ 未配对" % (where, t))
            if WATERMARK.search(txt):
                warn("%s（type=%s）疑似水印未清理：%s" % (where, t, txt[:40]))

    if t in IMG_TYPES:
        img = it.get("img_path")
        if not img:
            if t == "table" and it.get("table_body"):
                pass          # 纯文本表格可以没有裁片
            else:
                warn("%s（type=%s）缺 img_path" % (where, t))
        elif not re.match(r"^(https?:|data:)", str(img)):
            if not os.path.isfile(os.path.join(base_dir, img)):
                missing_img.append(img)

    bbox = it.get("bbox")
    if bbox is not None:
        ok = (isinstance(bbox, (list, tuple)) and len(bbox) == 4
              and all(isinstance(v, (int, float)) for v in bbox))
        if not ok:
            err("%s（type=%s）bbox 应为 4 个数字：%r" % (where, t, bbox))

if unknown_types:
    warn("未知 type：%s（group_pages 会忽略这些条目）"
         % "、".join("%s×%d" % (k, v) for k, v in unknown_types.items()))
if missing_img:
    warn("%d 个 img_path 指向的文件不存在（裁片目录：%s），举例：%s"
         % (len(missing_img), base_dir, "、".join(sorted(set(missing_img))[:3])))

# ---- 页码连续性 ----
pages = sorted(by_page)
gaps = []
if pages:
    for x in range(pages[0], pages[-1] + 1):
        if x not in by_page:
            gaps.append(x)
    if gaps:
        warn("page_idx 不连续，缺 %d 页：%s"
             % (len(gaps), "、".join(str(g) for g in gaps[:10]) +
                ("…" if len(gaps) > 10 else "")))
    if a.first_page:
        first_real = a.first_page + pages[0]
        last_real = a.first_page + pages[-1]
        report["real_page_range"] = [first_real, last_real]
        if a.expect_pages:
            m = re.match(r"^\s*(\d+)\s*-\s*(\d+)\s*$", a.expect_pages)
            if m:
                lo, hi = int(m.group(1)), int(m.group(2))
                if first_real > lo:
                    warn("起始页不对：期望从 %d 开始，实际第 1 条是 PDF p%d"
                         % (lo, first_real))
                if last_real < hi:
                    warn("覆盖不足：期望到 %d，实际只到 PDF p%d" % (hi, last_real))
                if last_real > hi:
                    warn("超出范围：期望到 %d，实际到 PDF p%d" % (hi, last_real))
            else:
                warn("--expect-pages 格式应为 A-B，已忽略：%s" % a.expect_pages)

report.update({
    "items": len(data),
    "pages": len(pages),
    "page_idx_range": [pages[0], pages[-1]] if pages else None,
    "types": dict(type_counts),
    "unknown_types": dict(unknown_types),
    "empty_text_items": empty_text,
    "missing_images": sorted(set(missing_img)),
    "page_gaps": gaps,
})

if a.json:
    print(json.dumps(report, ensure_ascii=False, indent=1))
else:
    print("文件：%s（%.1f KB）" % (a.raw, os.path.getsize(a.raw) / 1024))
    print("条目 %d；页 %d；page_idx %s；类型 %s"
          % (len(data), len(pages),
             "%s" % (report["page_idx_range"],) if pages else "-",
             dict(type_counts)))
    if report.get("real_page_range"):
        print("真实页码：PDF p%d - p%d"
              % (report["real_page_range"][0], report["real_page_range"][1]))
    if warnings:
        print("\n⚠️  警告 %d 条：" % len(warnings))
        for w in warnings:
            print("   - " + w)
    if errors:
        print("\n❌ 错误 %d 条：" % len(errors))
        for e in errors:
            print("   - " + e)
    if not warnings and not errors:
        print("\n✅ 契约检查通过（无警告、无错误）")
    elif not errors:
        print("\n✅ 无结构性错误（有 %d 条警告，看上面）" % len(warnings))

if errors or (a.strict and warnings):
    sys.exit(1)
print("\n下一步：python tools/group_pages.py --raw \"%s\" --first-page %d"
      % (a.raw, a.first_page or 1))
sys.exit(0)
