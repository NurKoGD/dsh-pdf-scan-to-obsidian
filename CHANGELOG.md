# Changelog

## 0.4.3

- 发布到 npm（首个 registry 版本），此后可在插件页按包名安装、并享受「一键更新」
  - 去掉 `private: true`（它会阻止 `npm publish`）
  - 新增 `prepublishOnly`：发布前自动跑单测，测试不过就中止
  - 未加 `engines.dsh`：当前运行的 DSH 是 `0.2.2-rc.5`，写成 `>=0.2.2` 会把它自己判为不兼容（semver 里 rc 小于正式版）
- 代码与 0.4.2 相同，仅打包方式变化

## 0.4.2

- 按 DSH 插件规范修正打包与详情页：
  - `files` 补上 `icon.svg`（打 tgz / 发 npm 时图标不再丢失）
  - 删掉 `docs/DETAIL.md` 与两个 locale 的 `meta.detail`，详情页回退到本 README
    （规范要求 detail 文档只能是「一张图 + 说明写在 meta.description」；本插件不发预览图）
  - `repository` / `bugs` / `homepage` 换成真实地址（NurKoGD）
- 单测 31 项仍全绿

## 0.4.1

- 设置页新增 **Skill 模板** 一行：显示「模板 vX · 本地 vY」，不一致时标 **需刷新** 并提供一键「刷新」
  - 新增 `POST /api/pdfscan/refresh-skill`：按模板覆盖 skill 文件并写版本记录
  - 本地 skill 没有版本记录（手动装的/老插件装的）时，自动登记为 `adopted`，
    **仍然提示刷新**——不再静默地用着旧模板
- `/api/pdfscan/state` 增加 `skill` 字段（`plugin` / `local` / `adopted` / `needsRefresh`）
- 单测 28 → 31 项（刷新接口、版本登记、adopted 不被覆盖）

## 0.4.0

- skill 模板升级为**教材类型系统**：输出形态不再写死成「知识点 / 例题 / 课后题」
  - 新增 `types/`：`type.json`（字段契约 + 文件名 + 标签）、`prompt.md`（转写规格）、`layout.py`（排版）
  - 内置 `math-textbook`（= 原来的五件套，逐字节等价）+ `_template` 新建骨架
  - 新增 `tools/pdfscan_types.py`：`list` / `show` / `check` / `new` / `path`
  - `build.py` 新增 `--type <id>` 与 `--strict`；文件名、标签、别名、附件目录、契约验收都由类型驱动
  - `check_batches.py` 新增 `--type <id>`，按类型契约验收字段
  - 新增教程 `types/README.md`（单词书 / 试卷 / 代码教材三种配方 + 踩坑清单）
- 新增 `types/math-textbook/structure.example.py`：确定性结构化脚本的参考实现（改 CONFIG 即可换书）
- 清理：删掉第 1 讲时代的 `tools/assemble.py`、`tools/make_report.py`
- 补 `LICENSE`（MIT）到 skill 目录

> 升级提示：本版改了 `assets/skills/`，需要在设置里打开一次「刷新 skill 文件」并保存，
> 否则 `<DSH_HOME>/skills/` 下的旧模板仍然生效。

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
