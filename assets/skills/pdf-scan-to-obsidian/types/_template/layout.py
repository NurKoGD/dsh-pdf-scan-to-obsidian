# -*- coding: utf-8 -*-
"""类型 __TYPE_ID__ 的产出布局（脚手架）。

build.py 只有在 **字段名与本模板一致**（body_md / items）时才走默认组装；
一旦你改了字段名（比如单词书用 `entries`），就必须在这个文件里自己组装 ——
`ctx["pages"]` 里是逐页原始 dict，字段名是什么就取什么。

ctx 里可用的东西（详见 layouts/README.md）：
  pages        逐页数据（原始 dict，含你 type.json 里声明的字段）
  type         本类型的 type.json 内容
  files        已替换好 {stem} 的文件名表
  notes        默认五件套成品全文（仅当字段名是 knowledge_md/examples/exercises 时有内容）
  parts        切好的片段：knowledge / examples / exercises / figures
  helpers      frontmatter / build_note / anchor / norm_text
  stem title tags today cover out_dir args
"""

LAYOUT_NAME = "__TYPE_NAME__"
LAYOUT_DESC = "__TODO__ 一句话说明产出形态"


def _join(blocks):
    return "\n\n---\n\n".join(b for b in blocks if b and b.strip())


def build(ctx):
    h = ctx["helpers"]
    files = ctx["files"]
    pages = ctx["pages"]

    body = []
    items = []
    for p in pages:
        anchor = h["anchor"](p)
        if (p.get("body_md") or "").strip():
            body.append("%s\n\n%s" % (anchor, h["norm_text"](p["body_md"])))
        for it in p.get("items") or []:
            label = it.get("label") or "（无编号）"
            txt = h["norm_text"](it.get("body_md") or it.get("title_md") or "")
            if txt:
                items.append("## %s\n\n%%%% %s %%%%\n\n%s" % (label, anchor.strip("% "), txt))

    notes = ctx["notes"]
    return [
        (files["report"], notes["report"]),
        (files["body"], h["build_note"]("正文", "正文",
                                        ["本册收 %s 的正文部分。" % ctx["cover"]],
                                        _join(body) or "（本范围内无正文）")),
        (files["items"], h["build_note"]("条目", "条目",
                                         ["按原书顺序排列的条目。"],
                                         _join(items) or "（本范围内无条目）")),
        (files["figures"], notes["figures"]),
    ]
