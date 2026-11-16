# -*- coding: utf-8 -*-
"""把 pages_raw.json 切成小批次，每个批次一个 JSON 文件，供子代理逐页转写+复核。
批次文件里同时给出：该批 PDF 页码、书页码、页图路径、MinerU 原始条目。
"""
import argparse
import json

# --- 让脚本在两个 Python（Windows Anaconda / WSL）下都能正常输出中文 ---
try:
    import sys as _sys
    _sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    _sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import os

_ap = argparse.ArgumentParser(description="把逐页原始条目切成子代理任务批次")
_ap.add_argument("--pages", default="work/pages_raw.json")
_ap.add_argument("--batch-dir", default="work/batches")
_ap.add_argument("--out-dir", default="work/out")
_ap.add_argument("--verify-dir", default="work/verify")
_ap.add_argument("--batch-size", type=int, default=7, help="每批页数；越大代理越少但单批前缀越大（见 README 成本规则）")
_ap.add_argument("--mineru-dir", default="work/mineru_raw/images", help="MinerU 裁片目录（写进批次文件给子代理用）")
_ap.add_argument("--index", default="work/batch_index.json", help="批次索引输出路径")
_ap.add_argument("--balance", action="store_true", help="尽量均匀分块（避免最后一两页单独一个代理，省固定前缀）")
_a = _ap.parse_args()

PAGES = _a.pages
BATCH_DIR = _a.batch_dir
OUT_DIR = _a.out_dir
VERIFY_DIR = _a.verify_dir
BATCH_SIZE = _a.batch_size
MINERU_DIR = _a.mineru_dir
INDEX = _a.index

for d in (BATCH_DIR, OUT_DIR, VERIFY_DIR):
    os.makedirs(d, exist_ok=True)

pages = json.load(open(PAGES, encoding="utf-8"))

if _a.balance and len(pages) % BATCH_SIZE:
    # 均匀分块：43 页 / 7 = 7 批 → 7,6,6,6,6,6,6（而不是 7,7,7,7,7,7,1）
    import math
    nb = max(1, math.ceil(len(pages) / BATCH_SIZE))
    base, extra = divmod(len(pages), nb)
    chunks, i = [], 0
    for k in range(nb):
        size = base + (1 if k < extra else 0)
        chunks.append(pages[i:i + size])
        i += size
else:
    chunks = [pages[i:i + BATCH_SIZE] for i in range(0, len(pages), BATCH_SIZE)]

batches = []
for chunk in chunks:
    n = len(batches) + 1
    bid = "batch_%02d" % n
    payload = {
        "batch_id": bid,
        "pdf_pages": [p["pdf_page"] for p in chunk],
        "source_pdf": "27张宇基础30讲-高数.pdf (本书 586 页，扫描版)",
        "page_images": {str(p["pdf_page"]): "pages/p%03d.png" % p["pdf_page"] for p in chunk},
        "mineru_items_dir": MINERU_DIR,
        "book_headers": {str(p["pdf_page"]): (p["header"] or "") for p in chunk},
        "printed_pages": {str(p["pdf_page"]): (p["printed_page"] or "") for p in chunk},
        "pages": chunk,
    }
    path = os.path.join(BATCH_DIR, bid + ".json")
    json.dump(payload, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    batches.append({"batch_id": bid, "file": path, "pages": [p["pdf_page"] for p in chunk]})

json.dump(batches, open(INDEX, "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("batches:", len(batches))
for b in batches:
    print(" ", b["batch_id"], b["pages"])
