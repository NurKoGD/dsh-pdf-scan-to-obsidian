---
name: pdf-scan-to-obsidian
description: 把图片型（扫描版）PDF 准确提取为 Obsidian 友好笔记——多后端云识别（MinerU / PaddleOCR-VL / TextIn）+ 本地脚本格式化 + 只在可疑处看图核对；输出形态按「教材类型」（types/）可插拔，内置数学教材（知识点/例题/课后题），支持用脚手架新建单词书、试卷、代码教材等类型，公式 LaTeX 规范、图表留占位符。
---

# pdf-scan-to-obsidian —— 扫描版 PDF → Obsidian 笔记

**一句话**：MinerU / PaddleOCR 负责识别，脚本负责格式，模型只在被点名的地方看图；
**输出形态按「教材类型」选**，选一次存下来，下次直接 `--type` 调用。

## 核心原则（先读，能省 100 倍额度）

1. **识别与排版分开。** 云识别已经给出 Markdown、LaTeX、逐条 `page_idx`/`bbox`、插图裁片。
   **不要**再用子代理把整本重读一遍——那是重复劳动。
2. **成本 ≈ 代理数 × 步数**，不是图片清晰度：
   - 单图视觉 token ≈ **357**，与 DPI 无关 → **降 DPI 省不了钱**；要看清就裁小块送。
   - 一张图在它之后的**每一步**都会被重新计入前缀 → **晚读、集中读、读完就收尾**。
   - 固定前缀 ≈ **11k token/步**。实测：25 代理 / 120 张裁图 = 49 页 ¥24；按本流程 ≈ **¥0.05–0.2**。
3. 没有明确需要时**默认不开子代理**：先跑 0 额度步骤，给用户看结果，再决定要不要看图核对。
4. **换书先选类型**（见下）。类型决定「提什么 / 存成什么字段 / 排成什么」，别每次重写规格书。

---

## 教材类型（types）—— 输出的可插拔设计

一个类型 = `types/<id>/` 下的三件套：

| 文件 | 决定 |
|---|---|
| `type.json` | 字段契约、产物文件名、附件目录、frontmatter 标签 |
| `prompt.md` | 逐页转写要提取什么（开子代理核对时才用） |
| `layout.py` | 排成几册、每册怎么组织 |

```bash
pdfscan types list                     # 有哪些类型、哪个就绪（⭐ 每轮任务的第一步）
pdfscan types show math-textbook       # 看完整定义
pdfscan types check --all              # 校验（字段 / layout 能否导入 / 文件名合法性）
pdfscan types new <id> --name "…"      # 新建类型（复制 _template，或 --from 抄已有类型）
```

内置 `math-textbook`（数学教材：知识点 / 例题 / 课后题）。**写新类型的完整教程**：
`types/README.md`（含单词书 / 试卷 / 代码教材三种配方与踩坑清单）。

---

## 环境（统一为一个 Python）

**插件安装时会自动建好环境**，解释器路径记在本目录的 `.runtime/python.txt`：

```bash
SKILL="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"   # = 本 skill 目录
PY="$(tr -d '\r\n' < "$SKILL/.runtime/python.txt")"          # 由插件写入
"$PY" -c "import pymupdf; print('ok')"                       # 自检
```

- 读不到 `.runtime/python.txt`：看 `.runtime/status.json`（`installing` 就等，`failed` 看 `message`），
  **不要自己重装**；实在要用再按 `INSTALL.md` 手动建环境。
- 手动安装：`bash setup.sh --with-paddle`，然后 `PY="$SKILL/.venv/bin/python"`。

---

## 工具箱

在本 skill 的 **`tools/`** 下（细则见同目录 `README.md`）：

| 脚本 | 作用 |
|---|---|
| `pdfscan_types.py` | **类型注册表**：list / show / check / new / path |
| `pdf_prep.py` | 拆页段 + 渲染页图（PyMuPDF） |
| `pdfscan_ocr.py` | **多后端统一入口**：`list` 看凭据，`run --provider <id\|auto>` 跑 parse+adapt |
| `group_pages.py` | 识别产物 → 逐页条目（去页眉页脚水印） |
| `make_batches.py` / `apply_fixes.py` / `check_batches.py` | 切批次 / 回填修正 / 确定性检查（`--type` 可按契约验收） |
| `build.py` | 组装成品（`--type` 选类型；`--layout-file` 临时试验布局） |
| `loss_check.py` | 内容丢失对照（逐级差分） |
| `validate_content_list.py` | 识别产物同构契约校验 |
| `paddleocr_parse.py` / `adapt_paddleocr.py` / `textin_parse.py` / `adapt_textin.py` | 备用识别后端 |
| `repair_mineru.py` / `normalize_transcripts.py` | 系统性缺陷修复 / 转写归一化 |
| `providers/<id>/provider.json` | 每家的元数据 + 命令模板 |
| `setup.sh` | 一键重建 Python 环境 |

---

## 执行步骤

0. **选类型**：`pdfscan types list` → 与用户确认用哪个（没有合适的就按 `types/README.md` 新建，
   并先 `types check`）。类型定了，后面的「提什么、排成什么」都跟着它走。
1. **问清 3 件事**：PDF 路径、页码范围、输出目录（vault 内目录）+ 讲/章标题。
2. **拆页 + 渲染**：`python tools/pdf_prep.py --pdf X.pdf --start A --end B`（0 额度）。
   源文件 >200MB（MinerU 单文件上限）必须先切片。
3. **云端识别**（0 DeepSeek 额度）：
   - `python tools/pdfscan_ocr.py list` 看哪家就绪，再
     `run --provider <id|auto> --pdf pA-B.pdf --first-page A --out work/<id>_raw/content_list.json`
   - 产物先过 `validate_content_list.py --raw … --first-page A`
4. **归组**：`python tools/group_pages.py --first-page A`（0 额度）。
5. **结构化**（0 额度，二选一）：
   - 用该类型的确定性脚本（如 `types/math-textbook/structure.example.py`，改 CONFIG 即可）；
   - 或者开子代理逐页转写，规格书用 `types/<id>/prompt.md`。
   开子代理前先报「批次数 × 步数」的估算，别一上来铺满。
6. **质量抽查（廉价但关键）**：随机 2–3 页，把识别 md 与 `pages/pNNN.png` 并排看一遍。
   **够用就跳到第 9 步**；只有抽查发现问题才定点看图。
7. **（可选，仅在抽查发现问题时）定点看图**：
   - 只读**可疑处裁好的小图**，一条消息里**并行**发完所有 `read_image`；
   - 一个代理处理 7–10 页；规格书 ≤500 字；
   - **禁止**为「再看清一点」反复裁切放大；
   - 让代理输出结构化 JSON（字段按 `types/<id>/type.json` 的 contract），不要回传正文。
8. **（可选）独立复核**：只在用户明确要求或公式极密时另起上下文，产出 `{"before","after"}`。
9. **回填 + 检查 + 组装**（0 额度）：
   ```bash
   python tools/apply_fixes.py --offset <书页=PDF页-offset>
   python tools/check_batches.py --sub fixed --type <id>
   python tools/build.py --type <id> --title "第N讲 …" --pdf-range "PDF A-B" \
       --printed-range "…" --out-dir <vault 内目录> --work-dir work
   ```
   标签/附件名/文件名都由类型给；要临时改就显式传 `--tags` / `--attach-dir` / `--layout-file`。
10. **内容丢失对照**（0 额度，必做）：列出「识别有、成品没有」的公式与数字串，交用户扫一眼。
11. **交付报告**：说明哪些页是「独立复核过」、哪些只是「本地检查过」、存疑项清单；
    **不要**把未复核的页说成「已核对」。

---

## 新增一种教材类型（摘要，细节见 `types/README.md`）

1. `pdfscan types new <id> --name "中文名"` 复制骨架；
2. 改 `prompt.md`：**先定第 1 节的 JSON**，再写「什么进哪个字段」的规则；
3. 改 `type.json` 的 `contract`（字段名必须与 prompt 一致）、`files`（文件名，`{stem}` 占位）、`tags`；
4. 改 `layout.py`：字段名若不再是 `knowledge_md/examples/exercises`，必须自己从 `ctx["pages"]` 组装；
5. `pdfscan types check <id>` → 拿 **2–3 页**试跑 → `build --type <id>` 看产物 → 再全量。

**判断要不要新建类型**：产物结构（几册、什么字段）或提取规则变了 → 新建；
只是想换个排版试验 → 用 `--layout-file` 临时布局，别动类型。

---

## Obsidian 渲染规范（`build.py` 已强制，`prompt.md` 里也要写清）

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

---

## 交付结构（由类型决定，以下是 `math-textbook` 的形态）

```
output/<讲名>/
  00-提取报告.md      方法/覆盖/复核强度/存疑项
  01-知识点-<主干>.md
  02-例题-<主干>.md    跨页续写已合并、不重号
  03-课后题-<主干>.md  题干与答案区已合并，答案折叠
  04-图表清单.md
  附件/                识别后端裁片，文件名=图号
```

换类型时这套文件名/册数由 `types/<id>/type.json` 的 `files` 与 `layout.py` 决定，**不要改 `build.py`**。

---

## 禁止事项

- ❌ 用子代理把已识别好的页**整页重写一遍**（这是本流程存在的原因）。
- ❌ 为省 token 降低页图 DPI（无效），或让模型反复放大裁图（极贵）。
- ❌ 把未经复核的页标注为「已核对」。
- ❌ 未与用户确认就大批量开跑子代理；先报「批次数 × 步数」的估算。
- ❌ 为了改排版去改 `build.py`（用 `--type` 的 `layout.py`，或临时 `--layout-file`）。
