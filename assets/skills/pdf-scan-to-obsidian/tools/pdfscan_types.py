# -*- coding: utf-8 -*-
"""教材类型（type）注册表 —— 列出 / 查看 / 校验 / 新建。

一个「类型」= 一处输出设计：**提什么（prompt.md）+ 存成什么字段（contract）+ 排成什么（layout.py）+ 怎么命名（files/tags）**。
类型存在 <skill>/types/<id>/ 下，运行时用 `build.py --type <id>` 选。

用法：
  pdfscan types list                     列出全部类型（id / 名称 / 产出文件 / 是否就绪）
  pdfscan types show math-textbook       看一个类型的完整定义与解析后的路径
  pdfscan types check math-textbook      校验（字段、layout 能否导入、文件名是否合法）
  pdfscan types check --all              校验全部
  pdfscan types new my-type --name "我的类型" [--from math-textbook]
  pdfscan types path math-textbook       打印类型目录（方便 cd 进去改）

环境变量 PDFSCAN_TYPES 可指向别的类型目录（默认 <skill>/types）。
"""
import argparse
import json
import os
import shutil
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
TYPES_DIR = os.environ.get("PDFSCAN_TYPES") or os.path.join(SKILL, "types")

TEMPLATE = "_template"
ID_RE = __import__("re").compile(r"^[a-z0-9][a-z0-9-]{0,40}$")


# ---------------------------------------------------------------- 读
class TypeError_(Exception):
    pass


def type_dir(type_id, types_dir=None):
    return os.path.join(types_dir or TYPES_DIR, type_id)


def load(type_id, types_dir=None):
    """读一个类型；返回 dict（附 _dir/_layout/_prompt 解析后的绝对路径）。"""
    d = type_dir(type_id, types_dir)
    p = os.path.join(d, "type.json")
    if not os.path.isfile(p):
        raise TypeError_("找不到类型 %r：%s 不存在" % (type_id, p))
    try:
        # utf-8-sig：Windows 编辑器常写 BOM，带 BOM 也能读
        t = json.load(open(p, encoding="utf-8-sig"))
    except Exception as e:
        raise TypeError_("type.json 不是合法 JSON：%s（%r）" % (p, e))
    if not isinstance(t, dict):
        raise TypeError_("type.json 顶层必须是对象：%s" % p)
    t["_dir"] = d
    t["_id"] = t.get("id") or type_id
    t["_layout"] = os.path.join(d, t["layout"]) if t.get("layout") else ""
    t["_prompt"] = os.path.join(d, t["prompt"]) if t.get("prompt") else ""
    t["_files"] = t.get("files") or {}
    t["_contract"] = t.get("contract") or {}
    return t


def list_types(types_dir=None):
    root = types_dir or TYPES_DIR
    if not os.path.isdir(root):
        return []
    out = []
    for name in sorted(os.listdir(root)):
        if name == TEMPLATE or name.startswith("."):
            continue
        if not os.path.isfile(os.path.join(root, name, "type.json")):
            continue
        try:
            out.append(load(name, root))
        except TypeError_ as e:
            out.append({"id": name, "_id": name, "_dir": os.path.join(root, name),
                        "_error": str(e)})
    return out


# ---------------------------------------------------------------- 校验
def validate(t):
    """返回 (errors, warnings)。errors 非空 = 这个类型不能用。"""
    err, warn = [], []
    tid = t.get("_id") or ""
    d = t.get("_dir") or ""

    if not ID_RE.match(tid):
        err.append("id 只能用小写字母/数字/连字符（≤41 字符）：%r" % tid)
    if os.path.basename(d) != tid:
        err.append("目录名（%s）必须与 id（%s）一致" % (os.path.basename(d), tid))
    if not (t.get("name") or "").strip():
        err.append("缺 name（中文/英文名，给「列表」和「报告」看）")
    if not (t.get("description") or "").strip():
        warn.append("缺 description（一句话说明这种书长什么样）")

    # layout
    lay = t.get("_layout") or ""
    if not lay:
        err.append("缺 layout（产出布局的 .py 文件名）")
    elif not os.path.isfile(lay):
        err.append("layout 文件不存在：%s" % lay)
    else:
        try:
            sys.path.insert(0, HERE)
            from layout_loader import load_layout  # noqa: WPS433
            load_layout(lay)
        except Exception as e:
            err.append("layout 装载失败：%s" % e)

    # prompt
    pr = t.get("_prompt") or ""
    if not pr:
        warn.append("缺 prompt（转写规格书）；只走脚本结构化可以不要，但要开子代理对图核对的类型必须有")
    elif not os.path.isfile(pr):
        err.append("prompt 文件不存在：%s" % pr)

    # files
    files = t.get("_files") or {}
    if not files:
        err.append("缺 files（至少要 report + 一个正文文件，名字里可用 {stem}）")
    for k, v in files.items():
        if not isinstance(v, str) or not v.strip():
            err.append("files.%s 不是非空字符串" % k)
            continue
        if os.path.basename(v) != v:
            err.append("files.%s 不能带目录：%r" % (k, v))
        if not v.lower().endswith((".md", ".canvas")):
            warn.append("files.%s 不是 .md/.canvas：%r（Obsidian 里可能打不开）" % (k, v))
    if "report" not in files:
        warn.append('files 里没有 "report"，提取报告会写到默认文件名')

    # contract
    c = t.get("_contract") or {}
    if not c:
        warn.append("缺 contract（build/check 就没法按字段验收）")
    for k in ("page_required", "at_least_one"):
        v = c.get(k)
        if v is not None and not (isinstance(v, list) and all(isinstance(x, str) for x in v)):
            err.append("contract.%s 必须是字符串数组" % k)
    for k, v in c.items():
        if k.endswith("_required") and not isinstance(v, list):
            err.append("contract.%s 必须是字符串数组" % k)

    if not isinstance(t.get("tags"), list):
        warn.append("tags 建议写成数组（会并进 frontmatter）")
    return err, warn


# ---------------------------------------------------------------- 命令
def cmd_list(args):
    rows = list_types()
    if not rows:
        print("（%s 下还没有任何类型）" % TYPES_DIR)
        return 0
    print("%-18s %-22s %-28s %s" % ("id", "名称", "产出", "状态"))
    print("-" * 96)
    bad = 0
    for t in rows:
        if t.get("_error"):
            print("%-18s %-22s %-28s ❌ %s" % (t["id"], "-", "-", t["_error"]))
            bad += 1
            continue
        err, warn = validate(t)
        files = list((t.get("_files") or {}).values())
        state = "✅ 就绪" if not err else "❌ " + err[0]
        if not err and warn:
            state += "（%d 条提示）" % len(warn)
        label = t.get("name") or "-"
        print("%-18s %-22s %-28s %s" % (t["id"], label, files[1] if len(files) > 1 else "-", state))
        bad += 1 if err else 0
    print("\n共 %d 个类型；%d 个有问题。用法：build.py --type <id>" % (len(rows), bad))
    return 1 if bad else 0


def cmd_show(args):
    t = load(args.type_id)
    err, warn = validate(t)
    print(json.dumps({k: v for k, v in t.items() if not k.startswith("_")},
                     ensure_ascii=False, indent=1))
    print("\n解析后的路径：")
    print("  目录  :", t["_dir"])
    print("  布局  :", t["_layout"] or "（无）")
    print("  规格书:", t["_prompt"] or "（无）")
    if err:
        print("\n❌ 有问题：")
        for e in err:
            print("  -", e)
    if warn:
        print("\n⚠️ 提示：")
        for w in warn:
            print("  -", w)
    return 1 if err else 0


def cmd_check(args):
    ids = [x for x in (args.type_id,) if x]
    if args.all or not ids:
        ids = [t.get("_id") or t["id"] for t in list_types()]
    rc = 0
    for tid in ids:
        try:
            t = load(tid)
        except TypeError_ as e:
            print("❌ %s：%s" % (tid, e))
            rc = 1
            continue
        err, warn = validate(t)
        if err:
            rc = 1
            print("❌ %s" % tid)
            for e in err:
                print("   -", e)
        else:
            print("✅ %s" % tid)
        for w in warn:
            print("   ⚠️", w)
    return rc


def cmd_new(args):
    dest = type_dir(args.type_id, args.types_dir)
    if os.path.exists(dest):
        print("已存在：%s（换一个 id，或先删掉它）" % dest)
        return 1
    if not ID_RE.match(args.type_id):
        print("id 只能用小写字母/数字/连字符：%r" % args.type_id)
        return 1
    src_id = args.from_type or TEMPLATE
    src = type_dir(src_id, args.types_dir)
    if not os.path.isdir(src):
        print("找不到模板：%s" % src)
        return 1
    shutil.copytree(src, dest)
    name = args.name or args.type_id
    tag = args.tag or args.type_id
    for fn in os.listdir(dest):
        p = os.path.join(dest, fn)
        if not os.path.isfile(p):
            continue
        try:
            s = open(p, encoding="utf-8").read()
        except UnicodeDecodeError:
            continue
        s = (s.replace("__TYPE_ID__", args.type_id)
              .replace("__TYPE_NAME__", name)
              .replace("__TYPE_TAG__", tag))
        open(p, "w", encoding="utf-8").write(s)
    # 从已有类型复制时，把 files 里的旧 id 也换掉
    print("已创建类型：%s\n  目录：%s" % (args.type_id, dest))
    print("\n下一步：")
    print("  1) 改 %s/prompt.md —— 先说清这种书由哪几种块组成，再把第 1 节的 JSON 字段定死" % dest)
    print("  2) 改 %s/type.json —— contract 的字段名必须和 prompt 里的一致" % dest)
    print("  3) 改 %s/layout.py —— 字段名不是 body_md/items 的话，必须自己组装" % dest)
    print("  4) pdfscan types check %s" % args.type_id)
    print("  5) 拿 2–3 页试跑：pdfscan build --type %s …" % args.type_id)
    return 0


def cmd_path(args):
    print(load(args.type_id)["_dir"])
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="教材类型注册表：列出 / 查看 / 校验 / 新建")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("list", help="列出全部类型")
    p.set_defaults(fn=cmd_list)

    p = sub.add_parser("show", help="看一个类型的完整定义")
    p.add_argument("type_id")
    p.set_defaults(fn=cmd_show)

    p = sub.add_parser("check", help="校验类型定义")
    p.add_argument("type_id", nargs="?")
    p.add_argument("--all", action="store_true", help="校验全部")
    p.set_defaults(fn=cmd_check)

    p = sub.add_parser("new", help="新建一个类型（复制模板）")
    p.add_argument("type_id")
    p.add_argument("--name", default="", help="类型中文名")
    p.add_argument("--tag", default="", help="默认 tag（不给就用 id）")
    p.add_argument("--from", dest="from_type", default="", help="从已有类型复制（如 math-textbook）")
    p.add_argument("--types-dir", default=None, help="类型根目录（默认 <skill>/types）")
    p.set_defaults(fn=cmd_new)

    p = sub.add_parser("path", help="打印类型目录")
    p.add_argument("type_id")
    p.set_defaults(fn=cmd_path)

    a = ap.parse_args(argv)
    if not getattr(a, "fn", None):
        ap.print_help()
        return 0
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
