#!/usr/bin/env bash
# pdf-scan-to-obsidian —— 一次性安装脚本（不需要 sudo）
#
# 用法：
#   bash setup.sh                 # 只装核心依赖（PyMuPDF）
#   bash setup.sh --with-paddle   # 额外装 PaddleOCR 官方 API 客户端（推荐）
#   bash setup.sh --with-textin   # TextIn 后端不需要额外包（纯标准库）
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
echo "skill 目录: $HERE"

# ---- 0) uv cache 兜底 ----
# 有些环境 ~/.cache 不可写（沙箱 / 只读 home / 权限损坏的残留），uv 会直接失败。
# 这里探测一次，不可写就退到 skill 目录下的 .uv-cache。
if [ -z "${UV_CACHE_DIR:-}" ]; then
  mkdir -p "$HOME/.cache/uv" 2>/dev/null || true
  if touch "$HOME/.cache/uv/.wtest" 2>/dev/null; then
    rm -f "$HOME/.cache/uv/.wtest" 2>/dev/null || true
  else
    export UV_CACHE_DIR="$HERE/.uv-cache"
    mkdir -p "$UV_CACHE_DIR"
    echo "注意：~/.cache/uv 不可写，改用 UV_CACHE_DIR=$UV_CACHE_DIR"
  fi
fi

# ---- 1) uv ----
export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  echo "--- 安装 uv ---"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
echo "uv: $(uv --version)"

# ---- 2) venv ----
if [ ! -x "$HERE/.venv/bin/python" ]; then
  echo "--- 创建 .venv ---"
  uv venv "$HERE/.venv" --python 3.12
fi

# ---- 3) 核心依赖：PyMuPDF（pdf_prep / adapt_* / loss_check 都要）----
echo "--- 安装 PyMuPDF ---"
uv pip install --python "$HERE/.venv/bin/python" pymupdf

# ---- 4) 可选：PaddleOCR-VL 官方 API 客户端 ----
if [ "${1:-}" = "--with-paddle" ]; then
  echo "--- 安装 paddleocr（官方 API 客户端，不装 paddlepaddle）---"
  uv pip install --python "$HERE/.venv/bin/python" paddleocr
fi

# ---- 5) 自检 ----
"$HERE/.venv/bin/python" - <<'PY'
import sys
print("Python:", sys.executable)
try:
    import pymupdf
    print("PyMuPDF OK:", pymupdf.__version__)
except Exception as e:
    print("PyMuPDF 失败:", e); sys.exit(1)
try:
    import paddleocr
    print("paddleocr OK:", getattr(paddleocr, "__version__", "?"))
except Exception:
    print("paddleocr: 未安装（只用 MinerU / TextIn 后端时可忽略）")
PY

cat <<EOF

环境就绪。

之后所有命令都用这个 Python：
  $HERE/.venv/bin/python $HERE/tools/pdf_prep.py --pdf <你的.pdf> --start 1 --end 10

或者把 pdfscan 加进 PATH 后直接用：
  export PATH="$HERE/tools:\$PATH"
  pdfscan help

凭据（按需，三选一或都配）：
  # MinerU（默认后端，DSH 插件自动读 ~/.dsh/.credentials.yaml 里的 MINERU_API_KEY）
  # TextIn 备用后端：
  echo 'TI_APP_ID=xxx' > $HERE/.secrets.textin
  echo 'TI_SECRET_CODE=xxx' >> $HERE/.secrets.textin
  # PaddleOCR-VL 备用后端：
  echo 'PADDLEOCR_ACCESS_TOKEN=xxx' > $HERE/.secrets.paddleocr
  chmod 600 $HERE/.secrets.*

详细见 INSTALL.md。
EOF
