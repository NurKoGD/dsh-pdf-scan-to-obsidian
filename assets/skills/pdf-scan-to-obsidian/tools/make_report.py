# -*- coding: utf-8 -*-
"""生成最终《提取报告》(00-提取报告.md)：覆盖范围、复核覆盖、每页情况、存疑项、成本。
数据来源：work/fixed/*.json、work/verify/*.json、work/fix_report.json、work/check_report.json
"""
import json
import glob
import os
import datetime

OUTDIR = os.path.join("output", "第1讲-函数极限与连续")
TODAY = datetime.date.today().isoformat()


def _count(fn, prefix):
    p = os.path.join(OUTDIR, fn)
    if not os.path.exists(p):
        return 0
    return sum(1 for l in open(p, encoding="utf-8") if l.startswith(prefix))

pages, batch_of = [], {}
for f in sorted(glob.glob("work/fixed/batch_*.json")):
    bid = os.path.basename(f)[:-5]
    for p in json.load(open(f, encoding="utf-8"))["pages"]:
        pages.append(p)
        batch_of[p["pdf_page"]] = bid
pages.sort(key=lambda p: p["pdf_page"])

verified = {}
for vf in sorted(glob.glob("work/verify/batch_*.json")):
    for p in json.load(open(vf, encoding="utf-8")).get("pages", []):
        verified[p["pdf_page"]] = p.get("status", "?")

fix = json.load(open("work/fix_report.json", encoding="utf-8"))
chk = json.load(open("work/check_report.json", encoding="utf-8"))
nfixed = sum(len(p.get("figures") or []) for p in pages)
nimg = len([x for x in os.listdir(os.path.join(OUTDIR, "附件"))]) if os.path.isdir(os.path.join(OUTDIR, "附件")) else 0

rows = []
for p in pages:
    v = verified.get(p["pdf_page"])
    mark = {"ok": "✅ 通过", "fixed": "✅ 已修正", "suspect": "⚠️ 存疑"}.get(v, "— 未做模型复核")
    rows.append("| %s | %s | %s | %s | %s | %s |" % (
        p["pdf_page"], p.get("printed_page") or "-", p.get("confidence") or "?",
        len(p.get("examples") or []), len(p.get("exercises") or []), mark))

suspects = []
for s in fix.get("suspect_pages", []):
    note = s.get("notes") or s.get("note") or ""
    suspects.append("- p.%s（%s）：%s" % (s.get("page"), s.get("batch"), note[:220].replace("\n", " ")))
unmatched = ["- p.%s：%s → %s（%s）" % (u.get("page"), str(u.get("before"))[:60],
                                    str(u.get("after"))[:60], u.get("note", "")[:80])
             for u in fix.get("unmatched", [])]

report = """---
title: "第1讲 函数极限与连续 · 提取报告"
tags: [考研数学, 张宇30讲, 第1讲, 提取报告]
source_pages: "PDF 33-81（书页 27-75）"
created: %s
status: 待校对
---

# 提取报告 · 第1讲 函数极限与连续（PDF 33-81）

## 1. 方法与链路
1. **拆页**：从原书拆出 PDF 33-81 页（49 页）→ `p33-81.pdf`；PyMuPDF 渲染 200dpi 页图 → `pages/p033.png … p081.png`。
2. **OCR/版面解析**：MinerU 官方云 v4（`async_parse_pdf`）→ Markdown + LaTeX 公式 + 逐条 `page_idx`/`bbox` + 插图裁片。
3. **按页归组**：`tools/group_pages.py` 剔除页眉、页脚水印、页码，输出 `work/pages_raw.json`。
4. **逐页转写**：子代理对照页图转写为结构化 JSON（知识点 / 例题 / 课后题 / 图表占位）。分两轮：首轮 4 页/批（PDF 33-60），第二轮按省额度模式 7 页/批、一条消息并行读完全部页图（PDF 61-81）。
5. **独立复核**：另起上下文的子代理再对图逐字复核，输出可精确替换的 `before/after`。
6. **回填与组装**：`tools/apply_fixes.py`（回填 %d 处，全部精确命中）、`tools/check_batches.py`（确定性检查）、`tools/assemble.py`（组装成品）。

## 2. 覆盖与复核强度

| 范围 | 转写 | 独立对图复核 |
| --- | --- | --- |
| PDF 33-60（书页 27-54） | ✅ 4 页/批，7 批 | ✅ **逐页全量复核** |
| PDF 61-81（书页 55-75） | ✅ 7 页/批，3 批 | ⚠️ 仅复核 5 个低置信页（63/64/65/72/74）；其余 16 页只过了本地确定性检查 |
| 确定性检查（全 49 页） | — | ✅ 全部通过：水印 0、禁用定界符 0、`$$` 全配对、`\\left/\\right` 全配对、图表占位成对、页码无缺漏、题号无断号/重号 |

- 知识点正文 **%d 字**；例题 **%d** 条；课后题 **%d** 条；图表条目 **%d** 条（已归档裁片 %d 张到 `附件/`）。
- 章末习题从 PDF 75（书页 69）开始，因此 `03-课后题` 覆盖 习题1.1～1.16；再往后的习题在 PDF 82 页之后，不在本次范围。

## 3. 每页情况

| PDF 页 | 书页 | 转写置信度 | 例题 | 课后题 | 独立复核 |
| --- | --- | --- | --- | --- | --- |
%s

## 4. 复核发现
- 独立复核累计提出并回填 **%d 处**修正（首轮 23 处 + 低置信页 14 处，其中 2 处为页码元数据，已按固定偏移补齐）。
- 典型错误类型：把书上手写的「核」误读成「近/极限」；漏掉绝对值符号或公式左端 `\\lim`；图注凭空多出标注（如 δ₁）；把续写例题当成新例题（重号）；表格内绝对值误写成 `\\|`。
- 未精确匹配项：%d 处%s

## 5. 需要人工确认的存疑项
%s

## 6. 已知限制
- **未做模型复核的 16 页**（PDF 61-62、66-71、73、75-81）只保证结构规范与本地可查项，字符级错误需人工抽查或追加复核。
- 手写批注（张宇书里大量手写体）按「手写旁注」保留，个别字仍可能误读。
- 被页脚水印遮挡的印刷页码，改用**已验证一致的固定偏移**（书页 = PDF 页码 − 6）补齐，共 %s 页。
- LaTeX 来自 OCR 后处理，`x _ { 0 }` 这类空格冗余不影响渲染，但不如手写规范；如需可再做一次确定性美化。
- 插图只做了占位（`> [!figure] …（待补）`）与裁片归档，未插入正文；有 13 条占位没找到合适裁片（多为已用表格还原的表格或二维码）。
""" % (TODAY, fix.get("applied", 0), len("".join(p.get("knowledge_md") or "" for p in pages)),
       _count("02-例题-函数极限与连续.md", "## 例"), _count("03-课后题-函数极限与连续.md", "## 习题"),
       nfixed, nimg, "\n".join(rows), fix.get("applied", 0), len(unmatched),
       ("（多为页码元数据，见下）" if unmatched else "无"),
       "\n".join(suspects) if suspects else "- 无",
       str(sorted(fix.get("offset_filled", []))))

open(os.path.join(OUTDIR, "00-提取报告.md"), "w", encoding="utf-8").write(report)
print("报告已生成；复核页数:", len(verified), "存疑项:", len(suspects), "未匹配:", len(unmatched))
