# -*- coding: utf-8 -*-
"""把 PaddleOCR 官方 API（PaddleOCR-VL）的结果转成 MinerU 兼容的 content_list.json。

和 adapt_textin.py 并列的第二个适配器，下游 group_pages / repair_mineru /
loss_check / build 全部不用改。

PaddleOCR 的 parsing_res_list 每个 block：
  block_label   text / paragraph_title / display_formula / inline_formula / image / table / header / ...
  block_content 内容（行内公式用 $...$，行间公式自带 $$...$$）
  block_bbox    像素 bbox [x1,y1,x2,y2]（坐标系是 pruned_result 的 width/height）
  block_order   页内阅读顺序 —— 只对文字类块有值，image/table/header 是 None

排序策略：文字块按 block_order，图/表按 bbox 的 y 插入到相邻文字块之间
（纯按 y 排序会把横向并排的选项打乱，这是 TextIn 那轮踩过的坑）。

用法：
  python tools/adapt_paddleocr.py --result <paddle_raw>/result.json \
      --out <paddle_raw>/content_list.json --first-page 125 \
      --images-dir <paddle_raw>/images --pages-dir pages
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

try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz
    except ImportError:
        sys.exit("需要 PyMuPDF")

_ap = argparse.ArgumentParser(description="PaddleOCR result.json → MinerU 兼容 content_list.json")
_ap.add_argument("--result", required=True)
_ap.add_argument("--out", required=True)
_ap.add_argument("--first-page", type=int, required=True)
_ap.add_argument("--images-dir", required=True)
_ap.add_argument("--pages-dir", default="pages")
_a = _ap.parse_args()

data = json.load(open(_a.result, encoding="utf-8"))
pages = data.get("pages") or []
os.makedirs(_a.images_dir, exist_ok=True)

# block_label → MinerU content_list 的 type
LABEL2TYPE = {
    "text": "text", "paragraph_title": "text", "doc_title": "text",
    "abstract": "text", "content": "text", "footnote": "text",
    "aside_text": "text", "vision_footnote": "text", "formula_number": "text",
    "figure_title": "text",          # 会被挂成 image 的 caption（见下）
    "display_formula": "equation", "formula": "equation", "inline_formula": "equation",
    "image": "image", "figure": "image", "chart": "image",
    "table": "table",
    "header": "header", "footer": "footer",
    "page_number": "page_number", "number": "page_number",
}
DROP_LABELS = {"seal", "stamp", "qrcode", "barcode"}
TITLE_LABELS = {"paragraph_title", "doc_title"}

# 预先按页收集图题，用来挂到 image 的 caption 上（build.py 靠它生成图号）
_fig_titles = collections.defaultdict(list)
for _pg in pages:
    for _b in (_pg.get("parsing_res_list") or []):
        if (_b.get("block_label") or "").lower() == "figure_title":
            _fig_titles[_pg.get("page_index", 0)].append(_b)
_used_fig_titles = set()

# 该丢弃的样板文字（真页眉/页脚/水印）；其余 header/footer 一律救援回正文
HEADER_LINE = re.compile(r"^(第\d+讲|考研数学基础30讲|高等数学分册)")
WM_CLEAN = re.compile(r"后续更新|公众号|永久联系|4550060|有机研|微信")

_page_dim = {}
_open_pages = {}


def page_png(pdf_page):
    return os.path.join(_a.pages_dir, "p%03d.png" % pdf_page)


def page_info(pdf_page):
    """→ (px_W, px_H)（页图真实像素，裁片用）"""
    if pdf_page in _page_dim:
        return _page_dim[pdf_page]
    p = page_png(pdf_page)
    if not os.path.exists(p):
        _page_dim[pdf_page] = None
        return None
    d = fitz.open(p)
    _open_pages[pdf_page] = d
    px = fitz.Pixmap(p)
    info = (px.width, px.height)
    _page_dim[pdf_page] = info
    return info


def scale_bbox(bb, src_w, src_h, pdf_page):
    """PaddleOCR 的 bbox（src_w×src_h 坐标系）→ 页图像素坐标"""
    info = page_info(pdf_page)
    if bb is None or not info or not src_w or not src_h:
        return None
    sx, sy = info[0] / src_w, info[1] / src_h
    x1, y1, x2, y2 = bb[:4]
    return [round(x1 * sx, 1), round(y1 * sy, 1), round(x2 * sx, 1), round(y2 * sy, 1)]


def crop(bb_px, pdf_page, name):
    """按页图像素 bbox 裁片。

    坑：fitz 的 get_pixmap(clip=...) 用的是页面的 **pt** 坐标系（例如 516x754），
    而 bbox 是 **像素** 坐标系（例如 1434x2095）。直接传像素坐标会让 clip 落在页面之外：
    轻则裁错位置，重则 MuPDF 报 bandwriter 错误。这里做换算，并用 matrix 把输出
    还原到页图的像素分辨率（否则默认 72dpi，裁片会糊）。
    """
    if not bb_px:
        return None
    info = page_info(pdf_page)
    d = _open_pages.get(pdf_page)
    if not info or d is None:
        return None
    px_W, px_H = info
    r = d[0].rect
    if r.width <= 0 or r.height <= 0:
        return None
    zx, zy = px_W / r.width, px_H / r.height
    # 像素坐标 → pt 坐标是「除以」zoom（zx = px_W / pt_W），别再乘一次
    x1 = max(0.0, min(float(bb_px[0]) / zx, r.width - 1.0))
    y1 = max(0.0, min(float(bb_px[1]) / zy, r.height - 1.0))
    x2 = max(0.0, min(float(bb_px[2]) / zx, r.width))
    y2 = max(0.0, min(float(bb_px[3]) / zy, r.height))
    if x2 - x1 < 1 or y2 - y1 < 1:
        return None
    out = os.path.join(_a.images_dir, name + ".png")
    try:
        pix = d[0].get_pixmap(clip=fitz.Rect(x1, y1, x2, y2),
                              matrix=fitz.Matrix(zx, zy))
        pix.save(out)
    except Exception:
        return None
    return os.path.join(os.path.basename(_a.images_dir), name + ".png")


def order_blocks(blocks):
    """文字块按 block_order；image/table 等按 bbox y 插到相邻文字块之间"""
    with_order = [b for b in blocks if b.get("block_order") is not None]
    without = [b for b in blocks if b.get("block_order") is None]
    with_order.sort(key=lambda b: b["block_order"])
    for o in sorted(without, key=lambda b: ((b.get("block_bbox") or [0, 0])[1],
                                            (b.get("block_bbox") or [0, 0])[0])):
        oy = (o.get("block_bbox") or [0, 0, 0, 0])[1]
        idx = len(with_order)
        for i, b in enumerate(with_order):
            if (b.get("block_bbox") or [0, 0, 0, 0])[1] > oy:
                idx = i
                break
        with_order.insert(idx, o)
    return with_order


items = []
stats = collections.Counter()
cache_dims = {}

for pg in pages:
    pidx = pg.get("page_index", 0)
    pdf_page = _a.first_page + pidx
    src_w, src_h = pg.get("width"), pg.get("height")
    blocks = order_blocks(pg.get("parsing_res_list") or [])

    for bi, b in enumerate(blocks):
        label = (b.get("block_label") or "").lower()
        content = b.get("block_content") or ""
        bb = scale_bbox(b.get("block_bbox"), src_w, src_h, pdf_page)

        if label in DROP_LABELS:
            stats["dropped:" + label] += 1
            continue
        mtype = LABEL2TYPE.get(label)
        if mtype is None:
            stats["dropped:unknown_" + label] += 1
            continue

        if mtype == "text":
            t = content.strip()
            if not t:
                stats["dropped:empty_text"] += 1
                continue
            # 图题已挂到 image 的 caption 上，不再单独出条目（避免重复）
            if label == "figure_title":
                stats["figure_title_attached"] += 1
                continue
            item = {"type": "text", "text": content, "page_idx": pidx, "bbox": bb}
            # PaddleOCR 偶尔把页眉漏标成普通 text（实测 3 页）。
            # 位置能干净区分：真页眉 y/H ≤ 0.007，讲首页大标题 y/H ≈ 0.12，
            # 所以只对贴顶的短文本下手，避免误删讲标题。
            if len(t) < 40 and HEADER_LINE.match(t):
                y1 = (b.get("block_bbox") or [0, 0])[1]
                if src_h and y1 / src_h < 0.03:
                    stats["dropped:header_as_text"] += 1
                    continue
            if label in TITLE_LABELS:
                item["text_level"] = 2 if label == "paragraph_title" else 1
            items.append(item)
            stats["text"] += 1

        elif mtype == "equation":
            latex = content.strip()
            if not latex:
                stats["dropped:empty_formula"] += 1
                continue
            if not latex.startswith("$"):
                latex = "$$\n%s\n$$" % latex
            img = crop(bb, pdf_page, "%d_%d_eq" % (pdf_page, bi))
            item = {"type": "equation", "text": latex, "page_idx": pidx,
                    "bbox": bb, "text_format": "latex"}
            if img:
                item["img_path"] = img
            items.append(item)
            stats["equation"] += 1

        elif mtype == "image":
            img = crop(bb, pdf_page, "%d_%d_img" % (pdf_page, bi))
            caps = []
            for ft in _fig_titles.get(pidx, []):
                if id(ft) in _used_fig_titles:
                    continue
                ftbb = scale_bbox(ft.get("block_bbox"), src_w, src_h, pdf_page)
                if not ftbb or not bb:
                    continue
                gap = ftbb[1] - bb[3]           # 图题一般在图片下方
                if -30 <= gap <= 90:
                    cap = (ft.get("block_content") or "").strip()
                    if cap:
                        caps.append(cap)
                        _used_fig_titles.add(id(ft))
            items.append({"type": "image", "img_path": img, "page_idx": pidx,
                          "bbox": bb, "image_caption": caps, "image_footnote": []})
            stats["image"] += 1

        elif mtype == "table":
            img = crop(bb, pdf_page, "%d_%d_tbl" % (pdf_page, bi))
            items.append({"type": "table", "img_path": img, "page_idx": pidx,
                          "bbox": bb, "table_body": content, "table_caption": [],
                          "table_footnote": []})
            stats["table"] += 1

        elif mtype in ("header", "footer"):
            t = content.strip()
            if not t:
                stats["dropped:empty_" + mtype] += 1
                continue
            if re.fullmatch(r"\d{1,3}", t) and 1 <= int(t) <= 999:
                items.append({"type": "page_number", "text": t, "page_idx": pidx, "bbox": bb})
                stats["page_number"] += 1
            elif HEADER_LINE.match(t) or WM_CLEAN.search(t):
                items.append({"type": mtype, "text": content, "page_idx": pidx, "bbox": bb})
                stats[mtype] += 1
            else:
                # 既不是讲名/书名，也不含水印 → 版面误判，救援回正文
                items.append({"type": "text", "text": content, "page_idx": pidx, "bbox": bb})
                stats["rescued_from_" + mtype] += 1

        else:  # page_number / number
            # PaddleOCR 在小字页码上识别率一般，常吐出 '10€' '1A5' '4 e4' 这类噪声。
            # 只接受纯数字，其余直接丢（缺失的页码由 repair_mineru --offset 回填）。
            t = content.strip()
            if re.fullmatch(r"\d{1,3}", t) and 1 <= int(t) <= 999:
                items.append({"type": "page_number", "text": t, "page_idx": pidx, "bbox": bb})
                stats["page_number"] += 1
            else:
                stats["dropped:bad_number"] += 1

for d in _open_pages.values():
    d.close()

# 统一清理水印碎片（覆盖所有来源）
_keep = []
for it in items:
    if it["type"] == "text" and WM_CLEAN.search(it["text"]):
        resid = WM_CLEAN.sub("", it["text"]).strip()
        if len(resid) < 8:
            stats["dropped:watermark_fragment"] += 1
            continue
    _keep.append(it)
items = _keep

# 页码序列校验：异类降级为 footer，交给 repair_mineru --offset 回填
_pns = [it for it in items if it["type"] == "page_number"]
if len(_pns) >= 4:
    offs = collections.Counter(_a.first_page + it["page_idx"] - int(it["text"])
                               for it in _pns if re.fullmatch(r"\d{1,3}", it["text"]))
    if offs:
        mode_off, mode_n = offs.most_common(1)[0]
        # 阈值放宽到 50%：PaddleOCR 页码噪声较多（15 个里仅 8 个正确），
        # 按 60% 卡会导致校验整段不触发，噪声页码就漏进成品了。
        if mode_n >= max(3, len(_pns) * 0.5):
            for it in _pns:
                if not re.fullmatch(r"\d{1,3}", it["text"]) or \
                   _a.first_page + it["page_idx"] - int(it["text"]) != mode_off:
                    it["type"] = "footer"
                    stats["page_number_rejected"] += 1
            print("  页码众数 offset=%d（%d/%d 吻合），异类已降级待回填" % (mode_off, mode_n, len(_pns)))

# 没挂上图的图题补回正文，避免丢内容
for _pg in pages:
    for _b in (_pg.get("parsing_res_list") or []):
        if (_b.get("block_label") or "").lower() == "figure_title" and id(_b) not in _used_fig_titles:
            _c = (_b.get("block_content") or "").strip()
            if _c:
                items.append({"type": "text", "text": _c, "page_idx": _pg.get("page_index", 0),
                              "bbox": None})
                stats["figure_title_orphan"] += 1

json.dump(items, open(_a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

print("写出 %s" % _a.out)
print("  条目 %d，覆盖 %d 页" % (len(items), len({it["page_idx"] for it in items})))
print("  类型分布：%s" % dict(collections.Counter(it["type"] for it in items)))
print("  裁片：%d 张 → %s" % (len(os.listdir(_a.images_dir)), _a.images_dir))
print("  处理统计：%s" % {k: v for k, v in sorted(stats.items())
                       if k.startswith(("dropped", "rescued", "page_number_rejected"))})
nb = len([1 for it in items if not it.get("bbox")])
if nb:
    print("  ⚠️ %d 条拿不到 bbox" % nb)
