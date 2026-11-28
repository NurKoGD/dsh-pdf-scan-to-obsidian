# pdf-scan-to-obsidian

把**图片型（扫描版）PDF** 变成 Obsidian 友好笔记的工具箱：云端 OCR 负责识别，本地脚本负责格式化，
模型只在可疑处看图核对。输出形态按**教材类型（types）**可插拔。

这是一个 [DeepSeek Harness](https://github.com/deepseek-ai) 的 **skill**（`SKILL.md` + `tools/` + `types/`），
也可以脱离 DSH，直接当一组命令行脚本用。

```
扫描版 PDF
   │  pdf_prep.py            拆页 + 渲染页图
   │  pdfscan_ocr.py         云识别（MinerU / PaddleOCR-VL / TextIn，可插拔）
   │  group_pages.py         按页归组、去页眉页脚水印
   │  structure.py           确定性结构化（0 额度、可重跑）
   │  check/loss_check.py    确定性检查 + 内容丢失对照
   ▼  build.py --type <id>   按类型组装
笔记（知识点 / 例题 / 课后题 / 图表清单 …）
```

## 特性

- **识别后端可插拔**：`tools/providers/` 里每个 JSON 一家，加一家不改代码
- **输出类型可插拔**：`types/<id>/` = 转写规格 `prompt.md` + 字段契约 `type.json` + 排版 `layout.py`
- **成本可控**：默认不开子代理；单页识别 ≈ 0 模型成本，看图核对应「晚读、集中读、裁小块」
- **结果可审计**：确定性检查、内容丢失对照、逐页 `%% PDF p.N … %%` 锚点

## 安装

**方式一：插件（推荐）** —— 装 `dsh-pdf-scan-to-obsidian`：它会把本 skill 投放到
`<DSH_HOME>/skills/pdf-scan-to-obsidian`、建好独立 Python 环境、把 PaddleOCR Token 写进
`.secrets.paddleocr`，设置页里有环境状态。

**方式二：手动** —— 把本目录放到 `~/.dsh/skills/pdf-scan-to-obsidian`
（目录名必须与 `SKILL.md` 的 `name` 一致，DSH 才认），然后：

```bash
cd ~/.dsh/skills/pdf-scan-to-obsidian
bash setup.sh --with-paddle        # 建 venv + 装 PyMuPDF/paddleocr
chmod +x tools/pdfscan             # Linux/macOS；Windows 直接用 python tools\xxx.py
```

> 注意：`.runtime/python.txt` 记录解释器路径，`.venv/` 是手动安装的产物——两者都不进仓库。

### 依赖与凭据

需要 Python ≥ 3.10 与 PyMuPDF。云端识别至少配一家：

| 后端 | 凭据文件 | 环境变量 | 备注 |
|---|---|---|---|
| PaddleOCR-VL | `.secrets.paddleocr` | `PADDLEOCR_ACCESS_TOKEN` | 公式结构最好，免费额度 |
| MinerU 云 | `MINERU_API_KEY` | — | DSH 插件模式；单文件 ≤200 MB |
| TextIn xParse | `.secrets.textin` | `TI_APP_ID` / `TI_SECRET_CODE` | 快，公式常全内联 |

> ⚠️ 凭据文件已在 `.gitignore` 里。**不要提交**；万一提交过，请到控制台重新生成 token。

## 快速开始

```bash
# 1) 拆页（>200MB 的 PDF 必须先切片）
python tools/pdf_prep.py --pdf book.pdf --start 170 --end 191

# 2) 云识别（先看哪家就绪）
python tools/pdfscan_ocr.py list
python tools/pdfscan_ocr.py run --provider auto --pdf p170-191.pdf --first-page 170 \
    --out work/paddle_raw/content_list.json

# 3) 归组
python tools/group_pages.py --raw work/paddle_raw/content_list.json --first-page 170

# 4) 结构化（该类型的确定性脚本；或者按 types/<id>/prompt.md 开子代理转写）
python types/math-textbook/structure.example.py --pages-raw work/pages_raw.json \
    --out-dir work/out --offset 6

# 5) 检查 + 组装
python tools/check_batches.py --work-dir work --sub out --type math-textbook
python tools/build.py --type math-textbook --title "第6讲 …" --pdf-range "PDF 170-191" \
    --printed-range "164-185" --out-dir "第6讲-…" --work-dir work
```

## 类型（types）

```bash
python tools/pdfscan_types.py list        # 有哪些类型
python tools/pdfscan_types.py new my-type --name "我的类型"   # 新建（复制 _template）
python tools/pdfscan_types.py check --all
```

一个类型 = 一处输出设计：**提什么**（`prompt.md`）+ **存成什么字段**（`type.json` 的 `contract`）+ **排成什么**（`layout.py`）。
换书就换类型，不用重写规格书和排版。内置 `math-textbook`（知识点 / 例题 / 课后题 / 图表清单）。

写新类型的完整教程：[`types/README.md`](types/README.md)（含单词书 / 试卷 / 代码教材三种配方）。
只想临时换排版：[`layouts/README.md`](layouts/README.md) 的 `--layout-file`。

## 成本原则（实测）

| 事实 | 结论 |
|---|---|
| 单图视觉 token ≈ 357，与 DPI 无关 | 降 DPI 省不了钱；要看清就裁小块 |
| 图片会在后续每一步重计入前缀 | 晚读、集中读、读完就收尾 |
| 固定前缀 ≈ 11k token/步 | 账单 ≈ 代理数 × 步数 |

反面教材：25 个代理 / 120 张重复裁图 → 49 页 ¥24；按本流程同量 ≈ ¥0.05–0.2。

## 目录

```
SKILL.md                skill 说明（DSH 读这个）
INSTALL.md              手动安装细节
setup.sh                建 Python 环境
tools/                  全部脚本（见 tools/README.md）
  providers/            识别后端 registry
types/                  教材类型（见 types/README.md）
  math-textbook/        内置：数学教材
  _template/            新建类型时的骨架
layouts/                轻量布局示例（--layout-file）
```

## 许可

未指定。要开源的话建议加一个 `LICENSE`（MIT 或 Apache-2.0 都合适）；不加则默认保留所有权利。
