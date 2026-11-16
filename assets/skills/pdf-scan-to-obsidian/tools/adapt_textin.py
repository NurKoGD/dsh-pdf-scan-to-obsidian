# -*- coding: utf-8 -*-
"""把 TextIn xParse 的解析结果（result.json）转成 MinerU 兼容的 content_list.json。

为什么这样做：下游 group_pages / repair_mineru / check_batches / loss_check / build
全部按 MinerU 的 content_list schema 写。只要把 TextIn 的结果"翻译"成同一个形状，
换识别后端就不需要动下游一行代码。

类型映射：
  Title / NarrativeText / ListItem / UncategorizedText / CodeSnippet  -> text
  Formula / Chemical                                                  -> equation
  Image                                                               -> image（裁片）
  Table                                                               -> table（裁片 + HTML）
  Header / Footer / PageNumber                                        -> header / footer / page_number
  FigureCaption / TableCaption                                        -> 作为 caption 挂到图/表上，不单独出条目
  PageBreak                                                           -> 丢弃
  Image(sub_type=stamp/qrcode/barcode)                                -> 丢弃（印章/二维码）

裁片：用 TextIn 的归一化四点坐标 × 我们自己的 pages/pNNN.png 尺寸，本地裁剪，
      不依赖云端临时 URL（URL 会过期）。

用法：
  python tools/adapt_textin.py \
      --result work/textin_raw/125-169/result.json \
      --out    work/textin_raw/125-169/content_list.json \
      --first-page 125 \
      --images-dir work/textin_raw/125-169/images \
      --pages-dir  pages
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
        sys.exit("需要 PyMuPDF：book/.venv/bin/python tools/adapt_textin.py ...")

_ap = argparse.ArgumentParser(description="TextIn result.json → MinerU 兼容 content_list.json")
_ap.add_argument("--result", required=True)
_ap.add_argument("--out", required=True)
_ap.add_argument("--first-page", type=int, required=True, help="切片第 1 页对应的真实 PDF 页码")
_ap.add_argument("--images-dir", required=True, help="裁片输出目录")
_ap.add_argument("--pages-dir", default="pages", help="渲染好的页图目录")
_ap.add_argument("--crop-dpi-hint", type=int, default=200, help="仅用于日志")
_a = _ap.parse_args()

data = json.load(open(_a.result, encoding="utf-8"))
els = data.get("elements") or []
pages_meta = {p["page_number"]: p for p in (data.get("pages") or [])}
by_id = {e["element_id"]: e for e in els}
os.makedirs(_a.images_dir, exist_ok=True)

TEXT_TYPES = {"title", "narrativetext", "listitem", "uncategorizedtext", "codesnippet"}
DROP_IMAGE_SUBTYPES = {"stamp", "qrcode", "barcode"}
CAPTION_TYPES = {"figurecaption", "tablecaption"}
# 真正该丢弃的页眉/页脚：讲名、书名、水印（其余 header/footer 一律当"版面误判"救援回正文）
HEADER_LINE = re.compile(r"^(第\d+讲|考研数学基础30讲|高等数学分册)")
WATERMARK = re.compile(r"后续|公众号|微信|永久联系|有机研|4550060")

# 页图尺寸缓存 + 打开的文档句柄
# 注意：fitz.open(png).rect 给的是 pt（例如 516x754），不是真实像素（1433x2094）。
# MinerU 的 bbox 是像素单位，content_list 里必须也用像素，否则 build.py 的
# --min-figure-area 会把所有插图按面积误判成小碎片而丢弃。
_page_dim = {}
_open_pages = {}


def page_png(pdf_page):
    return os.path.join(_a.pages_dir, "p%03d.png" % pdf_page)


def page_info(pdf_page):
    """→ (pt_W, pt_H, px_W, px_H)；页图不存在返回 None"""
    if pdf_page in _page_dim:
        return _page_dim[pdf_page]
    p = page_png(pdf_page)
    if not os.path.exists(p):
        _page_dim[pdf_page] = None
        return None
    d = fitz.open(p)
    _open_pages[pdf_page] = d
    r = d[0].rect
    px = fitz.Pixmap(p)
    info = (r.width, r.height, px.width, px.height)
    _page_dim[pdf_page] = info
    return info


def to_pdf_page(page_number):
    """TextIn 的 page_number（切片内，从 1 起）→ 真实 PDF 页码"""
    return _a.first_page + (page_number or 1) - 1


def _bbox(coords, pdf_page, idx):
    if not coords or len(coords) < 8:
        return None
    info = page_info(pdf_page)
    if not info:
        return None
    W, H = info[idx], info[idx + 1]
    xs = coords[0::2]
    ys = coords[1::2]
    return [round(min(xs) * W, 1), round(min(ys) * H, 1),
            round(max(xs) * W, 1), round(max(ys) * H, 1)]


def bbox_pt(coords, pdf_page):
    """pt 坐标系（给 get_pixmap(clip=...) 裁片用）"""
    return _bbox(coords, pdf_page, 0)


def bbox_px(coords, pdf_page):
    """像素坐标系（写进 content_list，与 MinerU 对齐）"""
    return _bbox(coords, pdf_page, 2)


def crop(coords, pdf_page, name):
    """按归一化坐标从页图裁一小块，返回 (相对 img_path, 像素 bbox)。

    注意 get_pixmap(clip=...) 用的是 pt 坐标系，默认 72dpi 渲染，
    直接用会把裁片渲染成 pt 尺度的小糊图；这里用 matrix 还原到页图的像素分辨率。
    """
    bb_pt = bbox_pt(coords, pdf_page)
    bb_px = bbox_px(coords, pdf_page)
    if not bb_pt or bb_pt[2] - bb_pt[0] < 1 or bb_pt[3] - bb_pt[1] < 1:
        return None, bb_px
    d = _open_pages.get(pdf_page)
    info = page_info(pdf_page)
    if d is None or not info:
        return None, bb_px
    r = d[0].rect
    if r.width <= 0 or r.height <= 0:
        return None, bb_px
    zx, zy = info[2] / r.width, info[3] / r.height
    out = os.path.join(_a.images_dir, name + ".png")
    try:
        pix = d[0].get_pixmap(clip=fitz.Rect(*bb_pt), matrix=fitz.Matrix(zx, zy))
        pix.save(out)
    except Exception:
        return None, bb_px
    return os.path.join(os.path.basename(_a.images_dir), name + ".png"), bb_px


def find_caption(e):
    """图/表的题注：优先 metadata.ref_element_id，其次同页紧随其后的 *Caption 元素"""
    md = e.get("metadata") or {}
    ref = md.get("ref_element_id")
    caps = []
    if ref and ref in by_id:
        t = (by_id[ref].get("text") or "").strip()
        if t:
            caps.append(t)
    if caps:
        return caps
    # 兜底：同页、y 在元素下方不远处的 caption
    pdf_page = to_pdf_page(e.get("page_number"))
    mybb = bbox_pt(e.get("coordinates"), pdf_page)
    if not mybb:
        return []
    for other in els:
        if other.get("page_number") != e.get("page_number"):
            continue
        if (other.get("type") or "").lower() not in CAPTION_TYPES:
            continue
        obb = bbox_pt(other.get("coordinates"), pdf_page)
        if not obb:
            continue
        gap = obb[1] - mybb[3]
        if -5 <= gap <= 60 and abs(obb[0] - mybb[0]) < 200:
            t = (other.get("text") or "").strip()
            if t:
                caps.append(t)
    return caps


items = []
stats = collections.Counter()
skipped = []

for e in els:
    etype = (e.get("type") or "").lower()
    page_no = e.get("page_number") or 1
    pdf_page = to_pdf_page(page_no)
    page_idx = page_no - 1
    coords = e.get("coordinates")
    text = (e.get("text") or "")

    if etype in CAPTION_TYPES or etype == "pagebreak":
        stats["dropped:" + etype] += 1
        continue

    if etype in TEXT_TYPES:
        if not text.strip():
            stats["dropped:empty_text"] += 1
            continue
        item = {"type": "text", "text": text, "page_idx": page_idx,
                "bbox": bbox_px(coords, pdf_page)}
        if etype == "title":
            depth = (e.get("metadata") or {}).get("category_depth")
            if isinstance(depth, int):
                item["text_level"] = depth + 1
        items.append(item)
        stats["text"] += 1

    elif etype in ("formula", "chemical"):
        latex = text.strip()
        if not latex:
            stats["dropped:empty_formula"] += 1
            continue
        if not latex.startswith("$"):
            latex = "$$\n%s\n$$" % latex
        name = "%s_%s" % (e["element_id"], "eq")
        img, bb = crop(coords, pdf_page, name)
        item = {"type": "equation", "text": latex, "page_idx": page_idx,
                "bbox": bb, "text_format": "latex"}
        if img:
            item["img_path"] = img
        items.append(item)
        stats["equation"] += 1

    elif etype == "image":
        sub = (e.get("sub_type") or "").lower()
        if sub in DROP_IMAGE_SUBTYPES:
            skipped.append((pdf_page, "image/" + sub))
            stats["dropped:image_" + sub] += 1
            continue
        name = "%s_img" % e["element_id"]
        img, bb = crop(coords, pdf_page, name)
        item = {"type": "image", "img_path": img, "page_idx": page_idx,
                "bbox": bb, "image_caption": find_caption(e), "image_footnote": []}
        if sub:
            item["kind"] = sub
        items.append(item)
        stats["image"] += 1
        # TextIn 常把「公式块 / 基础知识结构图」整块判成 Image，却把 OCR 出来的文字
        # 放在 text 字段里。直接丢弃 text 会静默丢掉成段公式和知识点
        # （本轮实测 66 处、6304 字符，含泰勒展开、高阶导数公式等），必须补回正文。
        if text.strip():
            items.append({"type": "text", "text": text, "page_idx": page_idx,
                          "bbox": bb, "from_image": e["element_id"]})
            stats["text_from_image"] += 1

    elif etype == "table":
        name = "%s_tbl" % e["element_id"]
        img, bb = crop(coords, pdf_page, name)
        body = text if "<table" in text.lower() else ""
        item = {"type": "table", "img_path": img, "page_idx": page_idx,
                "bbox": bb, "table_body": body,
                "table_caption": find_caption(e), "table_footnote": []}
        if (e.get("metadata") or {}).get("is_continuation"):
            item["is_continuation"] = True
        items.append(item)
        stats["table"] += 1

    elif etype in ("header", "footer"):
        # TextIn 时不时把「页码」和「正文行」塞进 Header/Footer 类型。
        # 直接透传成 header/footer 会被 group_pages 整条丢弃 → 真实内容丢失。
        # 策略：只丢弃「确定是页眉/页脚/水印」的，其余一律救援回正文。
        t = text.strip()
        if re.fullmatch(r"\d{1,3}", t):
            if 1 <= int(t) <= 999:
                items.append({"type": "page_number", "text": t, "page_idx": page_idx,
                              "bbox": bbox_px(coords, pdf_page)})
                stats["page_number"] += 1
            else:
                # 纯数字但不像页码（实测有把页码误读成 "0" 的），丢弃而不是当正文
                stats["dropped:bad_page_number"] += 1
        elif HEADER_LINE.match(t) or WATERMARK.search(t):
            items.append({"type": etype, "text": text, "page_idx": page_idx,
                          "bbox": bbox_px(coords, pdf_page)})
            stats[etype] += 1
        else:
            # 既不是讲名/书名，也不含水印 → 版面误判，内容其实是正文
            items.append({"type": "text", "text": text, "page_idx": page_idx,
                          "bbox": bbox_px(coords, pdf_page)})
            stats["rescued_from_" + etype] += 1

    elif etype == "pagenumber":
        items.append({"type": "page_number", "text": text, "page_idx": page_idx,
                      "bbox": bbox_px(coords, pdf_page)})
        stats["page_number"] += 1

    else:
        skipped.append((pdf_page, etype))
        stats["dropped:unknown_" + etype] += 1

for d in _open_pages.values():
    d.close()

# 统一清理水印碎片：TextIn 会把页脚水印切成小碎片（"微信"、"去公众］微信"、"后续区新去［］"…），
# group_pages 只认完整水印串，这些碎片会漏进正文。放在这里统一处理，
# 是为了把 TEXT_TYPES 分支和 Image.text 补回分支的来源一起覆盖。
_WM_CLEAN = re.compile(r"后续更新|公众号|永久联系|4550060|有机研|微信")
_keep = []
for it in items:
    if it["type"] == "text" and _WM_CLEAN.search(it["text"]):
        # 把已知水印子串抽掉，剩下的若几乎为空，说明整条其实就是水印
        # （长度判据不行：完整水印串有 22~27 字符，短正文也可能只有几个字）
        resid = _WM_CLEAN.sub("", it["text"]).strip()
        if len(resid) < 8:
            stats["dropped:watermark_fragment"] += 1
            continue
    _keep.append(it)
items = _keep

# 页码序列校验：切片是连续页，识别出的页码应构成等差数列（书页 = PDF 页 − offset）。
# 实测有个别页被 OCR 误读（PDF141 的 135 → 130，PDF136 的 130 → 0）；
# 不剔除的话成品里会出现错误页码。按众数 offset 判定，异类降级为 footer（下游丢弃，
# 随后由 repair_mineru.py --offset 正确回填）。
_pns = [it for it in items if it["type"] == "page_number"]
if len(_pns) >= 4:
    offs = collections.Counter(_a.first_page + it["page_idx"] - int(it["text"]) for it in _pns)
    mode_off, mode_n = offs.most_common(1)[0]
    if mode_n >= max(3, len(_pns) * 0.6):
        for it in _pns:
            if _a.first_page + it["page_idx"] - int(it["text"]) != mode_off:
                it["type"] = "footer"
                stats["page_number_rejected"] += 1
        print("  页码众数 offset=%d（%d/%d 页吻合），异类已降级待回填" % (mode_off, mode_n, len(_pns)))

# 按页、再按 bbox 的阅读顺序排（与 MinerU 的 content_list 一致：页内有序）
def sortkey(it):
    bb = it.get("bbox") or [0, 0, 0, 0]
    return (it.get("page_idx", 0), bb[1], bb[0])

items.sort(key=sortkey)

json.dump(items, open(_a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

n_pages = len({it["page_idx"] for it in items})
n_img = len([1 for it in items if it.get("img_path") and os.path.exists(os.path.join(_a.images_dir, os.path.basename(it["img_path"])))])
print("写出 %s" % _a.out)
print("  条目 %d，覆盖 %d 页" % (len(items), n_pages))
print("  类型分布：%s" % dict(collections.Counter(it["type"] for it in items)))
print("  裁片：%d 张 → %s" % (len(os.listdir(_a.images_dir)), _a.images_dir))
if stats:
    shown = {k: v for k, v in sorted(stats.items()) if k.startswith("dropped") or k.startswith("rescued") or k.startswith("page_number_rejected")}
    print("  处理统计：%s" % shown)
if skipped:
    print("  被丢弃的点（抽样 20）：%s" % skipped[:20])
missing_bbox = len([1 for it in items if not it.get("bbox")])
if missing_bbox:
    print("  ⚠️ 有 %d 条拿不到 bbox（页图缺失？）" % missing_bbox)
