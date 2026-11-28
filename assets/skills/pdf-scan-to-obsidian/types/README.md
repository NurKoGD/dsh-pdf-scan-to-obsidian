# 教材类型（types）—— 一处「输出设计」，存一次，以后按需选

同一套识别链路（拆页 → 云识别 → 归组 → 检查 → 组装）可以服务很多种书：
考研数学讲义、试卷册、英语单词书、计算机教材、法条汇编……它们的差别不在识别，而在**三点**：

1. **提什么**：哪些块算正文、哪些算例题、哪些算答案（→ `prompt.md`）
2. **存成什么字段**：转写 JSON 里有哪些键（→ `type.json` 的 `contract`）
3. **排成什么**：产出几册、叫什么名、答案折不折（→ `layout.py`）

把这三点打包成一个类型，放在 `types/<id>/`，以后 `build.py --type <id>` 直接用，
不用每次重写规格书和排版。

```
types/
  README.md            ← 本文件（怎么写新类型）
  math-textbook/       ← 内置类型：数学教材（讲/章制）
    type.json          ← 元数据 + 字段契约 + 文件名 + 标签
    prompt.md          ← 逐页转写规格书（开子代理时才用）
    layout.py          ← 产出布局
    structure.example.py  ← 可选：确定性结构化脚本的参考实现
  _template/           ← 新建类型时的骨架（pdfscan types new 会复制它）
```

---

## 1. 三步跑通一个类型

```bash
pdfscan types list                     # 有哪些类型、哪个就绪
pdfscan types new vocab-book --name "英语单词书"
pdfscan types check vocab-book         # 改完随时校验
pdfscan build --type vocab-book --title "Unit 1" --out-dir … --work-dir …
```

`build.py --type` 会做四件事：**用该类型的 layout 排版**、**用它的 files 命名**、
**用它的 tags 填 frontmatter**、**按它的 contract 验收逐页数据**（缺字段会列出来，
`--strict` 时直接拒绝写文件）。

---

## 2. `type.json`：一个类型的全部定义

```jsonc
{
  "id": "math-textbook",              // 必填；= 目录名；小写字母/数字/连字符
  "name": "数学教材（讲/章制）",        // 必填；列表和报告里显示的中文名
  "version": 1,
  "description": "一句话说清这种书长什么样、产出给谁看",
  "applies_to": ["考研数学讲义", "章末带习题的教材"],   // 帮以后挑类型用

  "layout": "layout.py",              // 必填；相对本目录
  "prompt": "prompt.md",              // 转写规格书；只走脚本结构化可省

  "attach_dir": "附件",               // 附件目录名（build 会清空重建）
  "tags": ["教材", "扫描版"],          // 不给 --tags 时用；--tags 优先

  "files": {                          // 产物文件名，{stem} 会被替换成讲名主干
    "report": "00-提取报告.md",
    "knowledge": "01-知识点-{stem}.md",
    "examples": "02-例题-{stem}.md",
    "exercises": "03-课后题-{stem}.md",
    "figures": "04-图表清单.md"
  },

  "contract": {                       // 字段验收：名称必须和 prompt / 结构化脚本产出的一致
    "page_required": ["pdf_page", "printed_page", "knowledge_md", "examples", "exercises", "figures"],
    "example_required": ["label", "statement_md", "solution_md"],
    "exercise_required": ["label", "statement_md", "answer_md"],
    "figure_required": ["desc"],
    "at_least_one": ["knowledge_md", "examples", "exercises"]   // 全空 = 疑似整页丢失
  },

  "report_notes": "会写进 00-提取报告 的一行说明"
}
```

字段对照：

| 键 | 作用 | 不给会怎样 |
|---|---|---|
| `id` / `name` | 选类型、列表显示 | `types check` 直接报错 |
| `layout` | 产出布局（见第 4 节） | 报错 |
| `prompt` | 转写规格书 | 只警告；但开子代理的类型必须有 |
| `files` | 产物文件名（`.md` / `.canvas`，不能带目录） | 用旧默认五件套名 |
| `tags` / `attach_dir` | frontmatter 标签、附件目录 | 用旧默认值 |
| `alias_prefix` | frontmatter 的第二条别名前缀（如「张宇30讲」+「第6讲」） | 不生成第二条别名 |
| `source` | frontmatter 的 `source:` 字段 | 用 build 的 `--source` 默认值 |
| `contract` | 验收字段 | 只警告；`build`/`check` 不验收 |
| `report_notes` | 报告里的一句话说明 | 不写 |

> `contract` 里 `xxx_required` 的复数映射是固定的：`example→examples`、`exercise→exercises`、
> `figure→figures`、`item→items`。自定义条目字段请用 `item_required` + 页面字段 `items`。

---

## 3. `prompt.md`：转写规格书怎么写

它是给「逐页转写」那一步的模型看的。先写第 1 节（输出 JSON），再写规则。
一份能用的规格书至少包含：

1. **输出 JSON 形状**（页面对象有哪些键，条目对象有哪些键）——字段名要和 `contract` 一模一样
2. **归属规则**：哪块进哪个字段；跨页续写怎么标（约定：`label` 加「（续）」）
3. **必须丢什么**：页眉、页码、水印、二维码、装饰图
4. **排版规范**：数学用 `$…$` / `$$`，代码用围栏代码块，禁 `\[ \]`
5. **禁止**：改写原文、猜符号、把没核对的页标 `high`

写作要点：

- 用**祈使句**和**表格**，不要长篇散文；模型会照抄表格。
- 给出**一个完整示例页**（哪怕是短的），比十条形容词管用。
- 明确「看不懂怎么办」：原样保留 + 在 `notes` 标位置，**不要猜**。
- 如果这个类型的条目有内部结构（单词的释义分多条），就在 JSON 里显式列数组，
  不要塞进一个字符串——后面排版要用。

---

## 4. `layout.py`：只决定「排成什么」

```python
def build(ctx):                       # 必选
    return [("文件名.md", "内容"), ...]

LAYOUT_NAME = "数学教材·五件套"        # 可选
LAYOUT_DESC = "…"                    # 可选
```

`ctx` 里和类型相关的新东西：

| key | 内容 |
|---|---|
| `type` | 本类型的 `type.json`（不含内部 `_` 字段） |
| `files` | 已替换 `{stem}` 的文件名表 |
| `pages` | 逐页原始 dict —— **自定义字段就从这里取** |
| `notes` | 默认五件套成品全文（仅当字段名是 knowledge_md/examples/exercises 时才有内容） |
| `parts` | 切好的片段（knowledge/examples/exercises/figures） |
| `helpers` | `frontmatter` / `build_note` / `anchor` / `norm_text` |
| `report_data` | 含 `contract_problems`（类型契约不满足的列表） |

**关键判断**：如果你的字段名就是 `knowledge_md` / `examples` / `exercises` / `figures`，
直接在 `layout.py` 里返回 `ctx["notes"]` 里的五份成品即可（见 `math-textbook/layout.py`，10 行）。
一旦字段名变了（比如单词书用 `entries`），`notes` 就是空的，必须自己从 `ctx["pages"]` 组装
（见 `_template/layout.py`）。

布局契约的完整说明（三条约束、负例行为）在 `../layouts/README.md`。

---

## 5. 可选：`structure.example.py`（确定性结构化）

不开子代理时，识别底稿（`content_list.json` → `pages_raw.json`）要靠一段脚本切成
`work/out/batch_*.json`。这段脚本每个类型几乎都要一份，放在 `types/<id>/structure.py`（或参考实现
`structure.example.py`）里，约定：

```bash
python types/<id>/structure.py --pages-raw work/pages_raw.json --out-dir work/out \
    --offset 6 --batch-size 8
```

它只做机械搬运：认标题/编号、切块、丢页眉水印、写契约字段。**不要**在里面改写正文。

---

## 6. 新建一个类型的完整流程

```bash
# 1) 复制骨架（--from 可以抄一个已有类型再改）
pdfscan types new vocab-book --name "英语单词书" --from math-textbook

# 2) 改 prompt.md —— 先定第 1 节的 JSON，再写规则
# 3) 改 type.json 的 contract，字段名与 prompt 一致；改 files / tags
# 4) 改 layout.py —— 字段名变了就必须自己组装
pdfscan types check vocab-book

# 5) 先拿 1–2 页试跑（别一上来跑 40 页）
pdfscan prep --pdf X.pdf --start 12 --end 13
…（识别 → group → 结构化）
pdfscan check --work-dir work --sub out --type vocab-book
pdfscan build --type vocab-book --title "Unit 1" --out-dir trial --work-dir work

# 6) 肉眼比一次产物与页图；没问题再全量
```

试跑阶段建议把 `--out-dir` 指到临时目录（如 `work/trial`），别污染 vault。

---

## 7. 三种常见书的配方（照抄改）

### 7.1 单词书 / 语言教材

```jsonc
// type.json 片段
"files": {"report": "00-提取报告.md", "body": "01-讲解-{stem}.md",
          "entries": "02-词条-{stem}.md", "figures": "03-图表清单.md"},
"contract": {
  "page_required": ["pdf_page", "printed_page", "body_md", "entries", "figures"],
  "item_required": ["label", "term", "phonetic", "senses", "examples"],
  "at_least_one": ["body_md", "entries"]
}
```

```jsonc
// 单页
{"pdf_page": 12, "printed_page": "8", "body_md": "…单元导语…",
 "entries": [{"label": "abandon",
              "term": "abandon", "phonetic": "/əˈbændən/",
              "senses": ["v. 放弃；抛弃", "n. 放纵"],
              "examples": [{"en": "…", "zh": "…"}],
              "notes_md": "辨析：abandon / desert / forsake"}],
 "figures": []}
```

排版要点：词条按首字母分组、释义列表化、例句 `en`/`zh` 两行、辨析折叠。

### 7.2 试卷 / 习题册

```jsonc
"files": {"report": "00-提取报告.md", "questions": "01-题目-{stem}.md",
          "answers": "02-答案-{stem}.md", "figures": "03-图表清单.md"},
"contract": {
  "page_required": ["pdf_page", "printed_page", "questions", "answers", "figures"],
  "item_required": ["label", "stem_md", "options", "answer_md", "solution_md"],
  "at_least_one": ["questions", "answers"]
}
```

排版要点：题号连续（跨页的用 `label` 加「（续）」合并）、选项 A–D 一行、
答案册默认折叠（`> [!success]- 答案`）、主观题保留解题步骤。

### 7.3 计算机 / 代码教材

```jsonc
"contract": {
  "page_required": ["pdf_page", "printed_page", "body_md", "examples", "figures"],
  "example_required": ["label", "desc_md", "code", "language", "output"],
  "figure_required": ["desc"]
}
```

排版要点：`code` 单独字段 = 围栏代码块（别让模型把代码塞进散文）、
`language` 决定高亮、命令与输出分块（`output` 折叠）、正文里的 API 名用行内代码。

---

## 8. 验收清单（新类型上线前）

- [ ] `pdfscan types check <id>` 全绿
- [ ] 拿 2–3 页试跑：产物与页图并排看过
- [ ] `pdfscan check --type <id>` 契约全通过（不是"只警告"）
- [ ] 文件命名与目标 vault 现有命名一致（编号前缀、`-{stem}` 后缀）
- [ ] 若开子代理：`prompt.md` 里的 JSON 示例能被直接照抄（字段名零歧义）
- [ ] 报告里写了这个类型的复核强度（哪些页对图核对过、哪些只是本地检查）

## 9. 常见坑

| 坑 | 后果 | 怎么躲 |
|---|---|---|
| `contract` 用了 `solutions_md` 这类自创复数 | 字段永远对不上，验收形同虚设 | 只认 `example_required` / `exercise_required` / `figure_required` / `item_required` |
| 改了字段名却没改 `layout.py` | 产出一堆空笔记 | 字段名一变，`notes` 就是空的 → 必须自己组装 |
| `files` 里写了 `sub/xx.md` | 布局期直接报错 | 文件名不能带目录（`layout_loader.normalize` 会拦） |
| 忘了 `{stem}` | 所有讲都写同一个文件、互相覆盖 | 需要按讲区分的文件名一律带 `{stem}` |
| 类型 `tags` 覆盖掉了领域标签 | vault 里检索不到 | 要么在 `tags` 里写全，要么 `build` 时显式 `--tags` |
| 跨页条目不标「（续）」 | 编号重复、两段分开 | 规格书里把「（续）」写成硬约定 |
| 先跑全量再改类型 | 返工全量 | 永远先 2–3 页试跑 |

---

## 附：现有类型

| id | 名称 | 适用 | 产物 |
|---|---|---|---|
| `math-textbook` | 数学教材（讲/章制） | 分讲/分章、正文=定理+例题、章末有习题 | 报告 / 知识点 / 例题 / 课后题 / 图表清单 |
