#!/usr/bin/env bash
# 一键建立本工具箱所需的 Linux 侧 Python 环境（不需要 sudo）。
# 用法： bash tools/setup.sh
set -euo pipefail

cd "$(dirname "$0")/.."
echo "工作目录: $(pwd)"

# 1) uv（装到 ~/.local/bin）
export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  echo "--- 安装 uv ---"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
echo "uv: $(uv --version)"

# 2) venv + PyMuPDF
if [ ! -x .venv/bin/python ]; then
  echo "--- 创建 .venv ---"
  uv venv .venv --python 3.12
fi
echo "--- 安装/更新 PyMuPDF ---"
uv pip install --python .venv/bin/python pymupdf

# 3) 自检
.venv/bin/python - <<'PY'
import pymupdf, sys
print("PyMuPDF OK:", pymupdf.__doc__.strip().splitlines()[0])
print("解释器:", sys.executable)
PY

cat <<'EOF'

环境就绪。之后这样用（两种等价）：

  cd book
  source .venv/bin/activate
  python tools/pdf_prep.py --start 82 --end 140

  或直接：
  book/.venv/bin/python tools/pdf_prep.py --start 82 --end 140

（Windows 侧的 python.exe / Anaconda 也可作为备选，脚本已兼容两边。）
EOF
