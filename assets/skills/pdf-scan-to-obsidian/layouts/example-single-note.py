# -*- coding: utf-8 -*-
"""示例布局：把知识点 / 例题 / 课后题合并成一篇 —— 不再是五件套。

用法：
  python tools/build.py ...（其余参数照旧） \
      --layout-file layouts/example-single-note.py

只写自己需要的东西：本文件是独立模块，不需要 import build.py，
所有素材都从 ctx 里取（见 layouts/README.md）。
"""

LAYOUT_NAME = "单篇全文"
LAYOUT_DESC = "知识点+例题+课后题合成一篇，另留图表清单与提取报告"


def build(ctx):
    h = ctx["helpers"]          # frontmatter / build_note / anchor / norm_text
    parts = ctx["parts"]        # 已切好的片段（字符串列表）
    notes = ctx["notes"]        # 默认五件套的成品全文
    stem = ctx["stem"]

    body = []
    if parts["knowledge"]:
        body += ["## 一、知识点", "", "\n\n---\n\n".join(parts["knowledge"]), ""]
    if parts["examples"]:
        body += ["## 二、例题", "", "\n\n---\n\n".join(parts["examples"]), ""]
    if parts["exercises"]:
        body += ["## 三、课后题", "", "\n\n---\n\n".join(parts["exercises"]), ""]

    single = h["build_note"](
        "全文", "全文",
        ["本笔记由扫描页转写生成，覆盖 %s。" % ctx["cover"],
         "知识点、例题、课后题合并在同一篇内，按章节顺序排列。"],
        "\n".join(body) if body else "（本范围内没有正文）")

    return [
        ("00-%s-全文.md" % stem, single),
        ("图表清单.md", notes["figures"]),
        ("提取报告.md", notes["report"]),
    ]
