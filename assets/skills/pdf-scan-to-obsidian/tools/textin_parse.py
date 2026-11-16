# -*- coding: utf-8 -*-
"""调用 TextIn xParse（合合信息）同步解析接口，把一个 PDF 切片解析成 JSON。

用途：MinerU 官方 API 排队/故障时的替代识别后端。产物交给 adapt_textin.py
转成 MinerU 兼容的 content_list.json，下游 group_pages / repair_mineru /
check_batches / loss_check / build 全部不用改。

用法：
  python tools/textin_parse.py --pdf p125-169.pdf --out work/textin_raw/125-169/result.json
  python tools/textin_parse.py --pdf p125-169.pdf --out ... --no-watermark --page-range 1-10

凭据（二选一）：
  环境变量 TI_APP_ID / TI_SECRET_CODE
  或文件 book/.secrets.textin，内容两行：
      TI_APP_ID=xxxx
      TI_SECRET_CODE=xxxx
"""
import argparse
import json
import os
import sys
import time
import uuid

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import urllib.request
import urllib.error

API = "https://api.textin.com/api/v1/xparse/parse/sync"

_ap = argparse.ArgumentParser(description="TextIn xParse 同步解析（MinerU 的替代后端）")
_ap.add_argument("--pdf", required=True, help="要解析的 PDF（建议是切片小 PDF）")
_ap.add_argument("--out", required=True, help="结果 JSON 输出路径")
_ap.add_argument("--page-range", default=None, help="只解析某段，如 1-10（相对切片，从 1 开始）")
_ap.add_argument("--no-watermark", action="store_true", help="关闭去水印预处理（默认开启）")
_ap.add_argument("--dewarp", action="store_true", help="开启切边矫正（默认关闭）")
_ap.add_argument("--timeout", type=int, default=1800, help="HTTP 超时秒数")
_a = _ap.parse_args()


def load_creds():
    app = os.environ.get("TI_APP_ID")
    sec = os.environ.get("TI_SECRET_CODE")
    if app and sec:
        return app, sec
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for p in (os.path.join(here, ".secrets.textin"), ".secrets.textin"):
        if os.path.exists(p):
            d = {}
            for line in open(p, encoding="utf-8"):
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                d[k.strip()] = v.strip().strip('"').strip("'")
            app = app or d.get("TI_APP_ID")
            sec = sec or d.get("TI_SECRET_CODE")
    if not app or not sec:
        sys.exit("缺少凭据：请把 TI_APP_ID / TI_SECRET_CODE 写进 book/.secrets.textin，或设为环境变量")
    return app, sec


APP_ID, SECRET = load_creds()

# 解析配置：把我们流程需要的能力全开
config = {
    "capabilities": {
        "include_hierarchy": True,        # parent_id/children_ids/ref_element_id（图题关联）
        "include_inline_objects": True,   # 行内公式 / 手写批注（objects 字段）
        "include_char_details": False,    # 字符级坐标，用不上，省流量
        "include_image_data": True,       # Image 元素的图片数据
        "include_table_structure": True,  # 表格行列结构
        "pages": True,                    # 每页宽高 + 渲染图，裁片要用
        "title_tree": True,               # 目录树
        "table_view": "html",             # 表格输出 HTML
        "remove_watermark": not _a.no_watermark,
        "crop_dewarp": bool(_a.dewarp),
        "element_merge_mode": "separate",  # 跨页表格按页拆开，和 MinerU 行为一致
    },
    "config": {
        "force_engine": "textin",
        "engine_params": {
            "parse_mode": "scan",         # 扫描件模式
            "formula_level": 0,
            "image_output_type": "url",
        },
    },
}
if _a.page_range:
    config["scope"] = {"page_range": _a.page_range}

pdf_path = _a.pdf
pdf_name = os.path.basename(pdf_path)
pdf_bytes = open(pdf_path, "rb").read()
print("上传 %s（%.1f MB）到 TextIn xParse" % (pdf_name, len(pdf_bytes) / 1e6))
print("配置：去水印=%s  切边矫正=%s  页码范围=%s"
      % (not _a.no_watermark, bool(_a.dewarp), _a.page_range or "全部"))

# 手搓 multipart/form-data（不依赖 requests）
boundary = "----dsh" + uuid.uuid4().hex
parts = []
parts.append(("--%s\r\n" % boundary).encode())
parts.append(b'Content-Disposition: form-data; name="config"\r\n')
parts.append(b"Content-Type: application/json\r\n\r\n")
parts.append(json.dumps(config, ensure_ascii=False).encode("utf-8"))
parts.append(b"\r\n")
parts.append(("--%s\r\n" % boundary).encode())
parts.append(('Content-Disposition: form-data; name="file"; filename="%s"\r\n' % pdf_name).encode("utf-8"))
parts.append(b"Content-Type: application/pdf\r\n\r\n")
parts.append(pdf_bytes)
parts.append(b"\r\n")
parts.append(("--%s--\r\n" % boundary).encode())
body = b"".join(parts)

req = urllib.request.Request(API, data=body, method="POST")
req.add_header("Content-Type", "multipart/form-data; boundary=%s" % boundary)
req.add_header("x-ti-app-id", APP_ID)
req.add_header("x-ti-secret-code", SECRET)

t0 = time.time()
print("请求中（同步接口，耐心等）…")
try:
    with urllib.request.urlopen(req, timeout=_a.timeout) as resp:
        raw = resp.read()
        hdrs = dict(resp.headers)
except urllib.error.HTTPError as e:
    print("HTTP 错误 %s" % e.code)
    print(e.read()[:2000].decode("utf-8", "replace"))
    sys.exit(1)
except Exception as e:
    print("请求失败：%r" % (e,))
    sys.exit(1)

dt = time.time() - t0
try:
    out = json.loads(raw.decode("utf-8"))
except Exception:
    print("返回不是 JSON，前 2000 字节：")
    print(raw[:2000].decode("utf-8", "replace"))
    sys.exit(1)

code = out.get("code")
if code != 200:
    print("❌ 解析失败 code=%s message=%s" % (code, out.get("message")))
    print(json.dumps(out.get("location", {}), ensure_ascii=False))
    sys.exit(1)

data = out["data"]
os.makedirs(os.path.dirname(os.path.abspath(_a.out)), exist_ok=True)
json.dump(data, open(_a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

els = data.get("elements") or []
import collections
print("✅ 完成，耗时 %.1fs" % dt)
print("  计费页数 success_count=%s / 文档页数 %s"
      % (data.get("success_count"), (data.get("metadata") or {}).get("page_count")))
print("  elements=%d  类型分布=%s"
      % (len(els), dict(collections.Counter(e.get("type") for e in els))))
print("  pages=%d  title_tree=%d"
      % (len(data.get("pages") or []), len(data.get("title_tree") or [])))
print("  写出 %s（%.1f MB）" % (_a.out, os.path.getsize(_a.out) / 1e6))
print("  x-request-id=%s" % hdrs.get("x-request-id", "?"))
