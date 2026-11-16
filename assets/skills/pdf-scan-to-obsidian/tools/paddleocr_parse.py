# -*- coding: utf-8 -*-
"""PaddleOCR 官方 API 解析（PaddleOCR-VL）—— MinerU 的另一个替代识别后端。

与 TextIn 版并列：产出 result.json，交给 adapt_paddleocr.py 转成 MinerU 兼容的
content_list.json，下游 group_pages / repair_mineru / loss_check / build 全部不用改。

为什么选 PaddleOCR-VL：
  - parsing_res_list 逐块给 block_label / block_content / block_bbox / block_order（阅读顺序）
  - display_formula 是独立的行间公式类型（TextIn 没有，公式会内联碎片化）
  - 免费额度大
  - 实测速度约 6 秒/页（首次调用有冷启动，约 90 秒量级）

用法：
  python tools/paddleocr_parse.py --pdf p125-169.pdf --out work/xxx/paddle_raw/result.json

凭据：环境变量 PADDLEOCR_ACCESS_TOKEN，或 book/.secrets.paddleocr（一行 PADDLEOCR_ACCESS_TOKEN=xxx）
注意：paddleocr 导入时会建 ~/.paddlex，这里强制指到工作区内（PADDLE_PDX_CACHE_HOME）。
"""
import argparse
import json
import os
import sys
import time

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

_ap = argparse.ArgumentParser(description="PaddleOCR 官方 API（PaddleOCR-VL）解析")
_ap.add_argument("--pdf", required=True)
_ap.add_argument("--out", required=True, help="结果 JSON 输出路径")
_ap.add_argument("--model", default="PaddleOCR-VL-1.6",
                 help="PaddleOCR-VL-1.6 / PaddleOCR-VL-1.5 / PaddleOCR-VL / PP-StructureV3")
_ap.add_argument("--page-ranges", default=None, help="如 1-10（相对上传文件）")
_ap.add_argument("--cache-home", default=None,
                 help="PaddleX 缓存目录，默认 <out 所在目录>/../paddlex-cache")
_ap.add_argument("--no-prettify", action="store_true")
_a = _ap.parse_args()

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = _a.cache_home or os.path.join(os.path.dirname(os.path.abspath(_a.out)), "paddlex-cache")
os.makedirs(CACHE, exist_ok=True)
os.environ["PADDLE_PDX_CACHE_HOME"] = CACHE


def load_token():
    t = os.environ.get("PADDLEOCR_ACCESS_TOKEN")
    if t:
        return t.strip()
    for p in (os.path.join(HERE, ".secrets.paddleocr"), ".secrets.paddleocr"):
        if os.path.exists(p):
            for line in open(p, encoding="utf-8"):
                line = line.strip()
                if line.startswith("PADDLEOCR_ACCESS_TOKEN") and "=" in line:
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    sys.exit("缺少凭据：请把 PADDLEOCR_ACCESS_TOKEN 写进 book/.secrets.paddleocr，或设为环境变量")


TOKEN = load_token()
os.environ["PADDLEOCR_ACCESS_TOKEN"] = TOKEN

try:
    from paddleocr import PaddleOCRClient, Model, PaddleOCRVLOptions
except ImportError as e:
    sys.exit("需要 paddleocr：\n"
             "  UV_CACHE_DIR=/tmp/uvcache uv pip install --python book/.venv/bin/python paddleocr\n"
             "原始错误：%r" % (e,))

pdf = _a.pdf
print("上传 %s（%.1f MB）→ PaddleOCR-VL（model=%s）"
      % (os.path.basename(pdf), os.path.getsize(pdf) / 1e6, _a.model))

opts = PaddleOCRVLOptions(
    use_layout_detection=True,
    use_chart_recognition=True,
    show_formula_number=True,     # 公式编号
    relevel_titles=True,          # 标题层级重排
    merge_tables=True,            # 跨页表格合并
    return_markdown_images=True,  # 返回图片，便于归档
    prettify_markdown=not _a.no_prettify,
)

client = PaddleOCRClient(request_timeout=600.0, poll_timeout=3600.0)
kwargs = dict(file_path=pdf, model=_a.model, options=opts)
if _a.page_ranges:
    kwargs["page_ranges"] = _a.page_ranges

t0 = time.time()
res = client.parse_document(**kwargs)
dt = time.time() - t0
print("✅ 解析完成，端到端 %.1fs（%d 页，%.1f s/页）"
      % (dt, len(res.pages), dt / max(1, len(res.pages))))

pages = []
for i, p in enumerate(res.pages):
    md = p.markdown or {}
    pr = p.pruned_result if isinstance(p.pruned_result, dict) else {}
    pages.append({
        "page_index": i,                       # 0 起，相对切片
        "markdown_text": p.markdown_text,
        "markdown_images": p.markdown_images or {},
        "width": pr.get("width"),
        "height": pr.get("height"),
        "parsing_res_list": pr.get("parsing_res_list") or [],
        "layout_det_res": pr.get("layout_det_res") or {},
        "input_image_url": p.input_image_url,
    })

out = {
    "schema": "paddleocr-vl-v1",
    "job_id": getattr(res, "job_id", None),
    "data_info": res.data_info,
    "model": _a.model,
    "elapsed_sec": round(dt, 1),
    "pages": pages,
}
os.makedirs(os.path.dirname(os.path.abspath(_a.out)), exist_ok=True)
json.dump(out, open(_a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

import collections
labels = collections.Counter(b.get("block_label") for pg in pages for b in pg["parsing_res_list"])
n_img = sum(len(pg["markdown_images"]) for pg in pages)
print("  写出 %s（%.1f MB）" % (_a.out, os.path.getsize(_a.out) / 1e6))
print("  页数 %d；block 类型分布 %s" % (len(pages), dict(labels)))
print("  markdown 引用的图片 %d 张（URL，需另存）" % n_img)
