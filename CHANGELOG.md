# Changelog

## 0.1.2

- 文档：明确当前**只在 Windows 上实测过**，macOS / Linux 未验证（README + 详情页）

## 0.1.1

- 解释器发现逻辑抽成可测的纯函数 `resolveBasePython`（按目标平台选 `path.win32` / `path.posix`），
  新增 `test/resolve-python.test.mjs` 覆盖 win32 / darwin / linux 三条分支（8 项）
- `npm test` 可跑

## 0.1.0（初版）

- 插件加载时把 `pdf-scan-to-obsidian` skill 投放到 `<DSH_HOME>/skills/`（已存在则不覆盖）
- 后台自动建 venv（`<DSH_HOME>/cache/pdfscan/venv`）并安装 `pymupdf<2` + `paddleocr==3.7.0`
- 状态写入 `status.json`，日志写入 `install.log`，失败可见
- 设置页：PaddleOCR Token / 自动安装 / pip 镜像 / Python 路径 / 刷新 skill 文件
- skill 内置多后端 registry：`pdfscan_ocr.py`（list / run / auto）+ `validate_content_list.py`
- skill 内置输出布局口子：`build.py --layout-file`（示例 `layouts/example-single-note.py`）
