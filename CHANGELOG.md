# Changelog

## 0.3.0

- 设置页重做：去掉卡片堆叠、解释性长句和路径信息，文案减少约 56%（434 → 193 字）
  - Token：只读行 + 「更换／填写」按钮，点开才出现输入框（不再有假值在可编辑框里）
  - 环境：一个状态圆点 + 四个字 + 「重新检查」，失败时才显示原因
  - 路径、日志、pip 镜像、自动安装收进默认收起的「高级」
  - 保存按钮只在有改动时可用
- 新增浏览器半端装载测试（假 ModuleLoader/React，验证注册与渲染不抛错），共 28 项单测

## 0.2.3

- Token 输入框改成**掩码常驻**：已配置时框里始终显示一排圆点（假值，真 token 从不进页面），
  点一下即清空、可直接粘新的；失焦且没输入时圆点自动回来
- 标题补充「点框可覆盖」，保存后恢复成圆点状态

## 0.2.2

- 修复「保存后看不出存没存」：保存后输入框仍会清空（不回显），但标题变成
  「已配置：…末4位，40 位」，保存提示也带末 4 位；下方加了一行说明
- 新增 `effectiveToken()`（设置页/行配置优先，其次 `.secrets.paddleocr`），
  与 `tokenConfigured()` 共用同一份判定
- 单测 25 项

## 0.2.1

- 修复：设置页显示「还没配置 Token」，即使 skill 的 `.secrets.paddleocr` 里已经有值
  （现在三处任一有值都算已配置：设置页 / 行配置 / `.secrets.paddleocr`）
- 单测 24 项（新增 token 判定 4 项）

## 0.2.0

- **新增设置页**（浏览器半端 `client.js`）：注册 `settings.section`，左侧导航出现
  「PDF 转 Obsidian」，可直接填 PaddleOCR Token、改 pip 镜像、开关自动安装、看环境状态
- 宿主新增 `/api/pdfscan/{state,config,retry}` 路由（本机同源校验 + DSH 信任栅栏）
- 设置存 `<DSH_HOME>/cache/pdfscan/settings.json`，**文件优先于行配置**，保存即生效、不用重启
- 响应体从不回显 token；token 只落到 skill 的 `.secrets.paddleocr`
- 单测 20 项（解释器发现 / 设置合并 / HTTP handler 与鉴权）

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
