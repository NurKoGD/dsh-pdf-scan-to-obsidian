# -*- coding: utf-8 -*-
"""从大 PDF 拆出指定页段（给 MinerU 云解析），并渲染页图（给看图核对用）。

用法：
  cd /home/nurkogd/NurKoGD/book
  python.exe tools/pdf_prep.py --pdf X.pdf --start 82 --end 140 [--dpi 200]

注意：必须用 Windows 侧的 python.exe（PyMuPDF 在 Anaconda 里，Linux 侧没有）。
"""
import argparse
import os

# --- 让脚本在两个 Python（Windows Anaconda / WSL）下都能正常输出中文 ---
try:
    import sys as _sys
    _sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    _sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


try:                                  # 新版包名
    import pymupdf as fitz
except ImportError:
    try:                              # 旧版包名
        import fitz
    except ImportError:
        import sys
        sys.exit("需要 PyMuPDF。请用本目录下的 venv：\n"
                 "  cd /home/nurkogd/NurKoGD/book && source .venv/bin/activate\n"
                 "  python tools/pdf_prep.py --start 82 --end 140\n"
                 "（首次使用先跑 tools/setup.sh 建环境；也可以用 Windows 侧的 python.exe）")


_ap = argparse.ArgumentParser(description="从大 PDF 拆出指定页段，并渲染页图（供 MinerU 解析与看图核对）")
_ap.add_argument("--pdf", default="27张宇基础30讲-高数.pdf", help="源 PDF")
_ap.add_argument("--start", type=int, required=True, help="起始页（1-based，含）")
_ap.add_argument("--end", type=int, required=True, help="结束页（1-based，含）")
_ap.add_argument("--out-pdf", default=None, help="输出小 PDF，默认 p<start>-<end>.pdf")
_ap.add_argument("--pages-dir", default="pages", help="页图输出目录")
_ap.add_argument("--dpi", type=int, default=200, help="页图 DPI（>=100 对模型清晰度无差别，见 README）")
_a = _ap.parse_args()

SRC = _a.pdf
START, END = _a.start, _a.end
OUT_PDF = _a.out_pdf or ("p%d-%d.pdf" % (START, END))
PAGES_DIR = _a.pages_dir
DPI = _a.dpi

d = fitz.open(SRC)
print("src pages:", d.page_count)

# 1) 拆分
new = fitz.open()
new.insert_pdf(d, from_page=START - 1, to_page=END - 1)
new.save(OUT_PDF, garbage=4, deflate=True)
print("saved %s  %.1f MB  pages=%d" % (OUT_PDF, os.path.getsize(OUT_PDF) / 1e6, new.page_count))

# 2) 渲染页图
os.makedirs(PAGES_DIR, exist_ok=True)
for i in range(START - 1, END):
    pix = d[i].get_pixmap(dpi=DPI)
    fn = os.path.join(PAGES_DIR, "p%03d.png" % (i + 1))
    pix.save(fn)
print("rendered %d png -> %s/" % (END - START + 1, PAGES_DIR))

# 3) 目录抽样（看结构边界）
toc = d.get_toc()
print("toc len:", len(toc))
for t in toc[28:40]:
    print("toc", t)
