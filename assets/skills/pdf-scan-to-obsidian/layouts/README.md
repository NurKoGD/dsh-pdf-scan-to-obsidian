# 输出布局（layout）—— 改「成品长什么样」的扩展口子

> **先看 `../types/README.md`。** 现在推荐的用法是「教材类型」：`types/<id>/` 把
> 转写规格（`prompt.md`）+ 字段契约（`type.json`）+ 布局（`layout.py`）打包，
> `build.py --type <id>` 一次选好。本文件讲的 `--layout-file` 是**更底层、更轻量**的口子：
> 只换排版、不动字段契约时用它做试验；要长期复用就升级成类型。

`build.py` 默认输出五件套：提取报告 / 知识点 / 例题 / 课后题 / 图表清单。
**想换形态不要改 `build.py`**，写一个独立的 `.py` 文件，用 `--layout-file` 传进去。

```bash
python tools/build.py --title "第2讲 …" --out-dir output/第2讲 … \
    --layout-file layouts/my-layout.py
```

写坏了只会报 `布局错误：…` 并退出，不会破坏已生成的文件。

## 布局文件长什么样

只需要一个函数：

```python
def build(ctx):
    return [
        ("00-全文.md", "..."),
        ("图表清单.md", "..."),
    ]

LAYOUT_NAME = "单篇全文"   # 可选，打印用
LAYOUT_DESC = "..."       # 可选
```

返回值可以是 `[(文件名, 内容), ...]`，也可以是 `[{"name": ..., "content": ...}, ...]`。

## ctx 里有什么

| key | 类型 | 说明 |
|---|---|---|
| `args` | argparse.Namespace | 本次 `build.py` 的全部参数（title / pdf_range / attach_dir …） |
| `pages` | list[dict] | 逐页数据：`pdf_page` / `printed_page` / `confidence` / `knowledge_md` / `examples` / `exercises` / `figures` / `notes` |
| `parts` | dict[str, list[str]] | 已切好的片段：`knowledge` / `examples` / `exercises` / `figures`（`figures` 是表格行） |
| `notes` | dict[str, str] | 默认五件套的**成品全文**（含 frontmatter），可以直接改造后复用 |
| `report_data` | dict | `verified_pages` / `check_line` / `copied_images` / `missing_images` / `check` / `fix_report` |
| `helpers` | dict[str, callable] | `frontmatter(kind)` / `build_note(kind, heading, intro, body)` / `anchor(page)` / `norm_text(text)` |
| `stem` / `title` / `tags` / `today` / `cover` / `out_dir` | — | 常用元信息 |

## 三条约束

1. **文件名不能带目录**（`os.path.basename(name) == name`）。附件仍然写进 `--attach-dir`。
2. 返回值不能是空列表。
3. 布局文件是普通 Python，跑在 `build.py` 的进程里 —— 它能读你的磁盘，所以只放你自己写的文件。

## 已有的示例

- `example-single-note.py`：把三册合成一篇，另留图表清单与报告。

## 改分册依据（不只是改名）怎么办

上面的口子解决「怎么组装、出几个文件」。如果你的新形态需要**另一种数据模型**
（比如每页要出「定义 / 定理 / 公式编号」而不是「知识点 / 例题 / 课后题」），
那要同时改转写契约，不只是布局：

1. 转写规格：`SKILL.md` 第 6 步的 JSON 契约（`knowledge_md` / `examples` / `exercises` / `figures`）
2. 归一化：`tools/normalize_transcripts.py`、`tools/make_batches.py`
3. 组装：写一个新的 `--layout-file`（`ctx["pages"]` 里就能拿到你新增的字段）

第 1、2 步是流程契约，第 3 步是本目录的口子 —— 三者分开改，互不牵连。
