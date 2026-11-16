# -*- coding: utf-8 -*-
"""输出布局（layout）装载器 —— build.py 的扩展口子。

默认情况下 `build.py` 输出固定的五件套（提取报告 / 知识点 / 例题 / 课后题 / 图表清单）。
想换形态（合并成一篇、改成问答卡、只出速查表……）时，**不要改 build.py**，
写一个独立的 .py 文件传给 `--layout-file` 即可。

布局文件约定：

    def build(ctx):                      # 必选
        return [("文件名.md", "内容"), ...]   # 或 [{"name": ..., "content": ...}, ...]

    LAYOUT_NAME = "单篇全文"              # 可选：打印用
    LAYOUT_DESC = "..."                  # 可选：一句话说明

`ctx` 里有什么、怎么用，见同目录 `layouts/README.md`。
"""
import importlib.util
import os


class LayoutError(Exception):
    pass


def load_layout(path):
    """按路径装载布局模块，返回它的 build 函数。"""
    p = os.path.abspath(path)
    if not os.path.isfile(p):
        raise LayoutError("找不到布局文件：%s" % p)
    spec = importlib.util.spec_from_file_location("pdfscan_layout", p)
    if spec is None or spec.loader is None:
        raise LayoutError("无法装载布局文件：%s" % p)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception as e:
        raise LayoutError("布局文件导入失败：%s（%r）" % (p, e))
    fn = getattr(mod, "build", None)
    if not callable(fn):
        raise LayoutError("布局文件没有定义 build(ctx)：%s" % p)
    return fn, getattr(mod, "LAYOUT_NAME", os.path.basename(p))


def normalize(result):
    """把布局的返回值统一成 [(name, content)]，并做基本校验。"""
    if result is None:
        raise LayoutError("build(ctx) 返回了 None；应返回 [(文件名, 内容), ...]")
    out = []
    for i, item in enumerate(result):
        if isinstance(item, dict):
            name, content = item.get("name"), item.get("content")
        elif isinstance(item, (tuple, list)) and len(item) == 2:
            name, content = item
        else:
            raise LayoutError("第 %d 项不是 (文件名, 内容) 或 {name, content}：%r" % (i, item))
        if not isinstance(name, str) or not name.strip():
            raise LayoutError("第 %d 项的文件名为空或不是字符串：%r" % (i, name))
        if not isinstance(content, str):
            raise LayoutError("第 %d 项（%s）的内容不是字符串" % (i, name))
        if os.path.basename(name) != name:
            raise LayoutError("文件名不能带目录：%r（附件请写进 --attach-dir）" % name)
        out.append((name, content))
    if not out:
        raise LayoutError("build(ctx) 没有产出任何文件")
    return out


def run_layout(path, ctx):
    """装载并执行布局，返回 [(name, content)]。"""
    fn, label = load_layout(path)
    try:
        raw = fn(ctx)
    except Exception as e:
        raise LayoutError("布局 build(ctx) 执行失败：%r" % (e,))
    return normalize(raw), label
