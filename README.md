# dsh-pdf-scan-to-obsidian

> 把**扫描版 PDF** 变成 Obsidian 笔记的 DSH 插件。识别交给 PaddleOCR-VL，格式交给本地脚本，
> 模型只在可疑处看图核对。

装完之后你不用碰命令行：插件自己建 Python 环境、自己配 Token、自己把 skill 放进
`<DSH_HOME>/skills/`。

## 安装

**方式一：npm（推荐）**

插件页 → 安装 → 输入包名：

```
dsh-pdf-scan-to-obsidian
```

从 npm 装的版本，**在插件列表里点「更新」就能升级**，不用重新配。

**方式二：本地目录**

1. 下载或 clone 本仓库
2. 先在仓库目录里跑一次 `npm install`（只为装 `@deepseek-ai/schemastery` 这一个依赖；
   从 GitHub / tarball 安装时 pnpm 会自动处理，这一步只在「添加本地目录」时需要）
3. DSH → 设置 → 插件 → 添加插件 → 选本目录
4. 打开本插件的设置，粘贴 PaddleOCR Token（[AI Studio 账号页](https://aistudio.baidu.com/account/accessToken)获取）
5. 等状态从「安装中」变成「已就绪」（约 8–12 分钟，后台进行）

**方式三：命令行**

```bash
dsh plugin --profile desktop add dsh-pdf-scan-to-obsidian        # 从 npm
dsh plugin --profile desktop add link:/path/to/dsh-pdf-scan-to-obsidian   # 本地目录
```

## 用法

在一个会话里说：

> 用 pdf-scan-to-obsidian 处理 `E:\book\高数.pdf` 第 82–140 页，输出到 `E:\vault\第2讲`，标题「第2讲 …」

产出：

```
output/<讲名>/
  00-提取报告.md       方法 / 覆盖 / 复核强度 / 存疑项
  01-知识点-<主干>.md
  02-例题-<主干>.md
  03-课后题-<主干>.md
  04-图表清单.md
  附件/                插图裁片，文件名=图号
```

想换产出形态：用「教材类型」（`types/<id>/`）。插件里的 skill 自带 `math-textbook`，
另有 `_template` 骨架和单词书 / 试卷 / 代码教材三种配方（见 `assets/skills/pdf-scan-to-obsidian/types/README.md`）：

```bash
pdfscan types list                    # 有哪些类型
pdfscan types new vocab-book --name "英语单词书"
pdfscan build --type vocab-book …
```

只想临时换排版，仍可用 `build.py --layout-file layouts/xxx.py`（轻量试验口子）。

## 配置

设置页在 **设置 → PDF 转 Obsidian**（左侧导航新增的一项，由插件的浏览器半端注册）：

| 字段 | 默认 | 说明 |
|---|---|---|
| PaddleOCR Token | 空 | AI Studio 账号页获取。只写进 skill 的 `.secrets.paddleocr`，界面不回显 |
| 自动安装环境 | 开 | 首次加载时后台建 venv 并装依赖（约 600MB） |
| pip 镜像 | 清华 | 直连 PyPI 在国内常超时 |
| Python 路径 | 留空 | 优先 DSH 自带的 Python，其次 PATH |
| 刷新 skill 文件 | 关 | 用插件里的模板覆盖本地 skill 文件（丢弃你的修改） |

同一页还显示环境状态（未安装 / 安装中 / 已就绪 / 失败）、解释器路径、日志位置，带「重新检查」按钮。

> 兜底：设置页打不开时也可以直接编辑
> `<DSH_HOME>/skills/pdf-scan-to-obsidian/.secrets.paddleocr`（一行 `PADDLEOCR_ACCESS_TOKEN=…`）。
> 设置页保存的值存在 `<DSH_HOME>/cache/pdfscan/settings.json`，优先生效。

## 工作原理

```
插件（本仓库）
  ├─ 投放 skill 文件 → <DSH_HOME>/skills/pdf-scan-to-obsidian/
  ├─ 建 venv          → <DSH_HOME>/cache/pdfscan/venv（PyMuPDF + paddleocr）
  ├─ 写 Token         → <skill>/.secrets.paddleocr
  └─ 写解释器路径     → <skill>/.runtime/python.txt
                ↓
skill（识别流程）
  pdf_prep → pdfscan_ocr → group_pages → repair → 转写 → 抽查 → build
```

识别后端是可插拔的：`tools/providers/<id>/provider.json` 声明每家的命令模板，
`tools/pdfscan_ocr.py` 负责调度，`tools/validate_content_list.py` 负责验收「同构契约」。
新增一家 = 加一个目录，不改下游代码。

## 科普：教材类型是什么

一个类型 = 一处输出设计，存在 `assets/skills/pdf-scan-to-obsidian/types/<id>/`：

| 文件 | 决定 |
|---|---|
| `type.json` | 字段契约（验收什么）、产物文件名、附件目录、标签 |
| `prompt.md` | 逐页转写要提取什么（只在需要开子代理看图核对时读） |
| `layout.py` | 排成几册、每册怎么组织 |

`build.py --type <id>` 会同时接管排版、命名、标签和**字段验收**（缺字段会逐页列出，`--strict` 时拒绝写文件）。
不给 `--type` 时行为与旧版一致。

## 目录结构

```
├─ lib/index.js            插件逻辑（投放 skill / 建环境 / 写凭据）
├─ cordis.patch.yml        挂载声明
├─ assets/skills/          skill 模板（SKILL.md + tools/ + types/ + layouts/）
├─ locale/                 中英文显示元数据（详情页文案在 meta.description，回退到本 README）
└─ icon.svg
```

## 更新

1. `git pull`（或替换目录）
2. 打开设置页看 **Skill 模板** 那一行：
   - 显示「已同步」→ 什么都不用做
   - 显示「本地 v0.3.0 · 需刷新」→ 点旁边「刷新」（会用插件里的模板覆盖 skill 文件，
     丢弃你对 skill 文件的本地修改）
3. 高级里的「刷新 skill 文件」开关仍然保留，效果一样（保存时覆盖）

## 卸载

插件列表里移除。`<DSH_HOME>/skills/pdf-scan-to-obsidian` 和 `<DSH_HOME>/cache/pdfscan`
需手工删除。

## 限制

- **平台：目前只在 Windows 上实测过**。macOS / Linux 的解释器发现逻辑有单测覆盖，但没有真机验证；
  不保证能用（`pdfscan` 的 bash 入口方向是按 POSIX 写的，Windows 上用 Git Bash 验证过）
- 首次安装必须联网（约 600MB 依赖）
- 识别走第三方云服务，PDF 切片会上传到 PaddleOCR
- 插件本身不做识别、不写笔记、不常驻进程

## 发版

升版本号、打 tag、推 tag、建 Release 的完整流程与检查清单见 **[RELEASING.md](RELEASING.md)**。
（要点：GitHub Desktop 不推 tag，打完 tag 要 `git push origin --tags`。）

## License

MIT
