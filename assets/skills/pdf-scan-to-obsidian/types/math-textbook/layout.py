# -*- coding: utf-8 -*-
"""类型 math-textbook 的产出布局：默认五件套（报告 / 知识点 / 例题 / 课后题 / 图表清单）。

build.py 已经把这五份成品正文算好放进 ctx["notes"]，这里只负责「按类型定的文件名落盘」。
文件名来自 type.json 的 files 字段（build.py 已把 {stem} 替换好，放在 ctx["files"]）。
"""

LAYOUT_NAME = "数学教材·五件套"
LAYOUT_DESC = "报告 + 知识点 + 例题 + 课后题 + 图表清单（跨页合并、答案折叠）"


def build(ctx):
    notes = ctx["notes"]
    files = ctx["files"]
    return [
        (files["report"], notes["report"]),
        (files["knowledge"], notes["knowledge"]),
        (files["examples"], notes["examples"]),
        (files["exercises"], notes["exercises"]),
        (files["figures"], notes["figures"]),
    ]
