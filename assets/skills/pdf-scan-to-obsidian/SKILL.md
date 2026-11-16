---
name: pdf-scan-to-obsidian
description: 把图片型（扫描版）PDF 准确提取为 Obsidian 友好笔记——MinerU 云识别 + 本地脚本格式化 + 只在可疑处看图核对；知识点/例题/课后题分离、公式 LaTeX 规范、图表留占位符
whenToUse: 用户给出扫描版/图片型 PDF（教材、讲义、真题册等），要求准确提取内容、做合理性检查、整理成能在 Obsidian 里正常渲染的 Markdown（含数学公式），并把知识点与题目（例题、课后题）分开、图表留占位符时
---

# pdf-scan-to-obsidian —— 扫描版 PDF → Obsidian 笔记

## 核心原则（先读，能省 100 倍额度）

1. **MinerU 负责识别，脚本负责格式，模型只在被点名的地方看图。**
   MinerU 官方云（`read_pdf` / `async_parse_pdf`，凭据 `MINERU_API_KEY`）已经给出：Markdown、LaTeX 公式、逐条 `page_idx`/`bbox`、插图裁片。**不要**再用子代理把整本重读一遍——那是重复劳动。
2. **成本 ≈ 代理数 × 步数**，不是图片清晰度：
   - 单图视觉 token ≈ **357**，与 DPI 无关（单图 640k 像素上限 + 网格计费，小图下限 117）→ **降 DPI 省不了钱**；要看清就**裁小块**送。
   - 一张图在它之后的**每一步**都会被重新计入前缀 → **晚读、集中读、读完就收尾**。
   - 固定前缀（系统提示 + 工具 schema）≈ **11k token/步**，与内容无关。
   - 实测：25 个代理、120 张重复裁图 = 49 页花 ¥24；按本流程 ≈ **¥0.05–0.2**。
3. 没有明确需要时，**默认不开子代理**。先跑 0 额度的步骤，把结果给用户看，再决定是否看图核对。

## 环境（统一为一个 Python）

**插件安装时会自动建好环境**，解释器路径记在本目录的 `.runtime/python.txt`：

```bash
SKILL="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"   # = 本 skill 目录
PY="$(tr -d '\r\n' < "$SKILL/.runtime/python.txt")"          # 由插件写入
"$PY" -c "import pymupdf; print('ok')"                       # 自检
```

- 读不到 `.runtime/python.txt`：看 `.runtime/status.json`（`state` = `installing` 就等，
  `failed` 看 `message`），**不要自己重装**；实在要用再按 `INSTALL.md` 手动建环境。
- 手动安装（没装插件的机器）：`bash setup.sh --with-paddle`，然后 `PY="$SKILL/.venv/bin/python"`。
- 详细安装步骤见同目录 **`INSTALL.md`**。

## 工具箱

在本 skill 目录的 **`tools/`** 下（`<skill>/tools/`），细则见同目录 `README.md`：

| 脚本 | 作用 |
|---|---|
| `pdf_prep.py` | 拆页段 + 渲染页图（PyMuPDF） |
| `group_pages.py` | MinerU `content_list.json` → 逐页条目（去页眉页脚水印） |
| `make_batches.py` | 切子代理批次 |
| `apply_fixes.py` | 复核 `before/after` 精确回填（`--offset` 补被遮挡的印刷页码） |
| `check_batches.py` | 确定性检查 |
| `build.py` | 组装三册 + 图表清单 + 提取报告（参数化） |
| `paddleocr_parse.py` / `adapt_paddleocr.py` | **备用识别后端**：PaddleOCR-VL（实测公式结构最好） |
| `textin_parse.py` / `adapt_textin.py` | 备用识别后端：TextIn xParse |
| `pdfscan_ocr.py` | **多后端统一入口**：`list` 看各家凭据状态；`run --provider <id\|auto>` 跑 parse+adapt，产物统一到 `content_list.json` |
| `validate_content_list.py` | 校验识别产物是否符合**同构契约**（新后端适配器的验收靶子） |
| `providers/<id>/provider.json` | 每家的元数据 + 命令模板；新增一家只加目录，不改代码（见 `tools/providers/README.md`） |
| `normalize_transcripts.py` | 归一化转写产出（字段名 / 占位文字） |
| `setup.sh` | 一键重建 Python 环境（uv + venv + PyMuPDF） |

## 执行步骤

1. **问清 3 件事**：PDF 路径、页码范围、输出目录（vault 内讲目录）+ 讲标题。
2. **拆页 + 渲染**：`python tools/pdf_prep.py --pdf X.pdf --start A --end B`（0 额度）。
   若源文件 >200MB（MinerU 插件单文件上限），必须先切片。
3. **云端识别（三选一）**：
   - 推荐用统一入口：`python tools/pdfscan_ocr.py list` 看哪家就绪，再
     `python tools/pdfscan_ocr.py run --provider <id|auto> --pdf pA-B.pdf --first-page A --out work/<id>_raw/content_list.json`
   - MinerU：在 DSH 里用 `async_parse_pdf` 提交小 PDF，产物在
     `~/.dsh/cache/pdf-mineru/results/<hash>/files/*/`，把 `full.md` / `content_list.json` / `images`
     拷到 `work/mineru_raw/`，再用 `pdfscan_ocr.py run --provider mineru --import work/mineru_raw/content_list.json` 登记
   - 产物先用 `python tools/validate_content_list.py --raw <content_list.json> --first-page A` 过一遍契约
4. **归组**：`python tools/group_pages.py --first-page A`。
5. **质量抽查（廉价但关键）**：随机抽 2–3 页，把 MinerU 的 md 与 `pages/pNNN.png` 并排看一遍，判断"够不够用"。**够用就跳到第 8 步**，直接组装 —— 大多数页不需要模型。
6. **（可选，仅在抽查发现问题时）定点看图**：
   - 只读**可疑处裁好的小图**，一条消息里**并行**发完全部 `read_image`；
   - 一个代理处理 7–10 页；规格书控制在 500 字内；
   - **禁止**为"再看清一点"反复裁切放大（每张图都会在后续每一步重复计费）；
   - 让代理把结果写成结构化 JSON（`knowledge_md` / `examples` / `exercises` / `figures`），不要回传正文。
7. **（可选）独立复核**：只在用户明确要求"再检查一遍"或该页公式极密时，另起上下文复核，产出 `{"before","after"}` 精确子串。
8. **回填 + 检查 + 组装**（0 额度）：
   ```bash
   python tools/apply_fixes.py --offset <书页=PDF页-offset>
   python tools/check_batches.py --sub fixed
   python tools/build.py --title "第N讲 …" --pdf-range "PDF A-B" --printed-range "…" \
       --tags "考研数学,高等数学,张宇30讲,第N讲" --out-dir output/第N讲-… --work-dir work
   ```
9. **内容丢失对照**（0 额度，必做）：列出「MinerU 有、成品没有」的公式与数字串，交用户扫一眼。
10. **交付报告**：说明哪些页是"独立复核过"、哪些只是"本地检查过"、存疑项清单；**不要**把未复核的页说成"已核对"。

## Obsidian 渲染规范（`build.py` 已强制，转写提示词也要写清）

- 行内 `$...$`；行间 `$$` **单独成行、前后空行、顶格不缩进**。
- **禁用 `\[ \]` 与 `\( \)`**（Obsidian 默认不渲染）；多行推导用 `\begin{aligned}`。
- 公式内中文用 `\text{}`；不用 `\label`/`\ref`，编号写成正文文字（如 `（式1-2）`）。
- GFM 表格单元格里的绝对值写 `\lvert x \rvert`，**不要**写两个竖线。
- 图表占位两行式：
  ```
  > [!figure] 图 1-21　说明（待补）
  > %% FIG p.27 图1-21 %%
  ```
- 页眉、页脚水印、页码一律丢弃；手写批注保留为 `> [!note] 手写旁注：…`。

## 交付结构

```
output/<讲名>/
  00-提取报告.md      方法/覆盖/复核强度/存疑项
  01-知识点-<主干>.md
  02-例题-<主干>.md    跨页续写已合并、不重号
  03-课后题-<主干>.md  题干与答案区已合并，答案折叠
  04-图表清单.md
  附件/                MinerU 裁片，文件名=图号
```

**换产出形态时不要改 `build.py`**：写一个独立布局文件，用
`python tools/build.py … --layout-file layouts/xxx.py`。
布局契约（`build(ctx)` 的入参与返回）、可用素材、三个负例行为见 `layouts/README.md`，
现成示例是 `layouts/example-single-note.py`（三册合并成一篇）。

## 禁止事项

- ❌ 用子代理把 MinerU 已识别好的页**整页重写一遍**（这是本流程存在的原因）。
- ❌ 为省 token 降低页图 DPI（无效），或让模型反复放大裁图（极贵）。
- ❌ 把未经复核的页标注为"已核对"。
- ❌ 未与用户确认就大批量开跑子代理；先报"批次数 × 步数"的估算。
