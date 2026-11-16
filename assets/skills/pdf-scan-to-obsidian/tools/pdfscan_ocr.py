# -*- coding: utf-8 -*-
"""多商家识别后端的统一入口（provider registry 的执行器）。

    python tools/pdfscan_ocr.py list
    python tools/pdfscan_ocr.py run --provider paddleocr --pdf p82-140.pdf --first-page 82 \
        --out work/paddle_raw/content_list.json
    python tools/pdfscan_ocr.py run --provider auto --pdf p82-140.pdf --first-page 82 \
        --out work/ocr_raw/content_list.json
    python tools/pdfscan_ocr.py run --provider mineru --import <已有的 content_list.json>

设计约定：
  * 每家 = tools/providers/<id>/provider.json（元数据 + parse/adapt 的命令模板）。
  * 所有后端最终都产出**同构的 content_list.json**，下游 group_pages / repair / build 不认识厂商。
  * 新增一家 = 加一个目录 + 两个脚本（parse / adapt），本文件不用改。
  * 凭据：环境变量优先，其次 skill 根目录的 .secrets.<id>；值永不打印。
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # skill 根目录
TOOLS = os.path.join(HERE, "tools")
PROVIDERS_DIR = os.path.join(TOOLS, "providers")

PLACEHOLDER = re.compile(r"^\{(.+?)(\?)?\}$")


# ---------------------------------------------------------------- registry
def load_providers():
    out = []
    if not os.path.isdir(PROVIDERS_DIR):
        raise SystemExit("找不到 providers 目录：%s" % PROVIDERS_DIR)
    for name in sorted(os.listdir(PROVIDERS_DIR)):
        p = os.path.join(PROVIDERS_DIR, name, "provider.json")
        if not os.path.isfile(p):
            continue
        try:
            meta = json.load(open(p, encoding="utf-8-sig"))
        except Exception as e:
            print("⚠️  跳过 %s：provider.json 解析失败（%r）" % (name, e))
            continue
        meta.setdefault("id", name)
        meta["_dir"] = os.path.join(PROVIDERS_DIR, name)
        out.append(meta)
    out.sort(key=lambda m: (m.get("priority", 999), m["id"]))
    return out


def read_secrets(filename):
    """读 .secrets.<id>，返回 dict；不打印值。"""
    p = os.path.join(HERE, filename)
    if not filename or not os.path.isfile(p):
        return {}
    d = {}
    try:
        for line in open(p, encoding="utf-8"):
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            d[k.strip()] = v.strip().strip('"').strip("'")
    except Exception:
        return {}
    return d


def credential_state(meta):
    """返回 (ready, 明细列表)。明细：(env, label, 来源或缺失原因)。"""
    details = []
    ready = True
    for cred in meta.get("credentials") or []:
        env = cred.get("env", "")
        val = os.environ.get(env)
        src = "环境变量"
        if not val:
            val = read_secrets(cred.get("secrets_file", "")).get(env)
            src = cred.get("secrets_file") or ""
        if not val:
            ready = False
            details.append((env, cred.get("label", ""), "缺失"))
        else:
            details.append((env, cred.get("label", ""), src + "（已配置）"))
    return ready, details


def cmd_list(as_json=False):
    providers = load_providers()
    rows = []
    for m in providers:
        ready, details = credential_state(m)
        rows.append({
            "id": m["id"], "name": m.get("name", ""), "vendor": m.get("vendor", ""),
            "priority": m.get("priority", 999), "mode": m.get("mode", "script"),
            "ready": ready, "credentials": details,
            "cost_unit": m.get("cost_unit", ""), "max_file_mb": m.get("max_file_mb"),
            "capabilities": m.get("capabilities") or [], "notes": m.get("notes", ""),
        })
    if as_json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return 0
    print("%-10s %-16s %-6s %-8s %s" % ("id", "名称", "优先", "就绪", "凭据"))
    print("-" * 78)
    for r in rows:
        print("%-10s %-16s %-6s %-8s %s" % (
            r["id"], r["name"], r["priority"], "✅" if r["ready"] else "—",
            "；".join("%s=%s" % (c[0], c[2]) for c in r["credentials"]) or "无需凭据"))
    print()
    for r in rows:
        if r["ready"]:
            continue
        for env, label, state in r["credentials"]:
            if state == "缺失":
                print("· %s 缺少 %s（%s）" % (r["id"], env, label))
    print("\n用法：pdfscan_ocr.py run --provider <id|auto> --pdf X.pdf --first-page N --out <content_list.json>")
    return 0


# ---------------------------------------------------------------- 命令行拼装
def build_args(template, values):
    out = []
    for tok in template or []:
        m = PLACEHOLDER.match(tok)
        if not m:
            out.append(tok)
            continue
        key, optional = m.group(1), bool(m.group(2))
        val = values.get(key)
        if val in (None, ""):
            if optional:
                # 丢掉紧邻的 flag（"--model" "{model?}" → 两个都不出现）
                if out and out[-1].startswith("--"):
                    out.pop()
                continue
            raise SystemExit("命令模板缺少必需参数：{%s}" % key)
        out.append(str(val))
    return out


def provider_command(meta, stage, values):
    spec = meta.get(stage)
    if not spec:
        return None
    script = os.path.join(HERE, spec["script"])
    if not os.path.isfile(script):
        raise SystemExit("provider %s 的 %s 脚本不存在：%s" % (meta["id"], stage, script))
    return [sys.executable, script] + build_args(spec.get("args"), values)


# ---------------------------------------------------------------- 运行
def pdf_page_count(path):
    try:
        import pymupdf as fitz
    except ImportError:
        try:
            import fitz
        except ImportError:
            return None
    try:
        d = fitz.open(path)
        n = d.page_count
        d.close()
        return n
    except Exception:
        return None


def run_one(meta, a):
    if a.raw_dir:
        raw_dir = a.raw_dir
    elif a.out:
        raw_dir = os.path.dirname(os.path.abspath(a.out))
    else:
        raw_dir = os.path.join("work", "%s_raw" % meta["id"])
    out = a.out or os.path.join(raw_dir, "content_list.json")
    images_dir = a.images_dir or os.path.join(raw_dir, "images")
    os.makedirs(raw_dir, exist_ok=True)
    os.makedirs(images_dir, exist_ok=True)

    if meta.get("mode") == "dsh-tool":
        if not a.import_from:
            print("❌ %s 不由脚本发起（%s 模式）。" % (meta["id"], meta.get("mode")))
            print("   " + (meta.get("notes") or "").strip())
            print("   已有产物时用：--import <content_list.json> 登记进来。")
            return 1
        if not os.path.isfile(a.import_from):
            print("❌ --import 指向的文件不存在：%s" % a.import_from)
            return 1
        data = json.load(open(a.import_from, encoding="utf-8-sig"))
        os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
        json.dump(data, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        write_ledger(raw_dir, meta, a, out, 0.0, {"import": a.import_from})
        print("✅ 已登记 %s → %s（%d 条）" % (meta["id"], out, len(data)))
        return 0

    values = {
        "pdf": a.pdf, "result": os.path.join(raw_dir, "result.json"), "out": out,
        "first_page": a.first_page, "images_dir": images_dir,
        "pages_dir": a.pages_dir, "model": a.model or meta.get("default_model") or "",
        "page_ranges": a.page_ranges or "",
    }
    started = time.time()
    for stage in ("parse", "adapt"):
        cmd = provider_command(meta, stage, values)
        if cmd is None:
            print("⚠️  %s 没有 %s 阶段，跳过" % (meta["id"], stage))
            continue
        print("▶ %s / %s" % (meta["id"], stage))
        print("  " + " ".join('"%s"' % c if " " in c else c for c in cmd))
        if a.dry_run:
            continue
        rc = subprocess.call(cmd)
        if rc != 0:
            print("❌ %s 阶段失败（exit %d）" % (stage, rc))
            return rc
    if a.dry_run:
        print("（--dry-run：未真正执行）")
        return 0
    elapsed = time.time() - started
    write_ledger(raw_dir, meta, a, out, elapsed, values)
    print("✅ %s 完成，%.1fs → %s" % (meta["id"], elapsed, out))
    return 0


def write_ledger(raw_dir, meta, a, out, elapsed, values):
    ledger = {
        "provider": meta["id"], "provider_name": meta.get("name", ""),
        "pdf": a.pdf, "first_page": a.first_page, "page_ranges": a.page_ranges or "",
        "model": values.get("model") or "", "out": out, "raw_dir": raw_dir,
        "elapsed_sec": round(elapsed, 1),
        "cost_unit": meta.get("cost_unit", ""), "finished_at":
            datetime.datetime.now().isoformat(timespec="seconds"),
    }
    try:
        json.dump(ledger, open(os.path.join(raw_dir, "ocr_run.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
    except Exception as e:
        print("⚠️  记账文件写失败：%r" % (e,))


def preflight(a, meta):
    if not a.pdf or not os.path.isfile(a.pdf):
        raise SystemExit("找不到 PDF：%s" % a.pdf)
    if not a.first_page:
        raise SystemExit("缺少 --first-page（切片第 1 页对应的真实 PDF 页码）")
    limit = meta.get("max_file_mb")
    size_mb = os.path.getsize(a.pdf) / 1e6
    if limit and size_mb > limit and not a.force:
        raise SystemExit("%s 上限 %s MB，当前 %.1f MB；先切片，或加 --force" %
                         (meta["id"], limit, size_mb))
    if a.max_pages:
        n = pdf_page_count(a.pdf)
        if n is None:
            print("⚠️  没有 PyMuPDF，跳过 --max-pages 预检")
        elif n > a.max_pages and not a.force:
            raise SystemExit("本片 %d 页，超过 --max-pages %d；确认后加 --force" % (n, a.max_pages))


def cmd_run(a):
    providers = load_providers()
    by_id = {m["id"]: m for m in providers}

    if a.provider == "auto":
        ready = []
        for m in providers:
            ok, details = credential_state(m)
            if ok:
                ready.append(m)
            else:
                print("· 跳过 %s：凭据缺失（%s）" % (
                    m["id"], "、".join(c[0] for c in details if c[2] == "缺失")))
        if not ready:
            print("❌ 没有一家就绪；先配置凭据（pdfscan_ocr.py list 可看状态）")
            return 1
        last = 1
        for i, m in enumerate(ready):
            print("\n=== 尝试 %s（%d/%d）===" % (m["id"], i + 1, len(ready)))
            rc = run_one(m, a)
            if rc == 0:
                return 0
            last = rc
            print("⚠️  %s 失败，尝试下一家" % m["id"])
        print("❌ 全部后端失败")
        return last

    if a.provider not in by_id:
        raise SystemExit("未知 provider：%s（可用：%s）" %
                         (a.provider, "、".join(m["id"] for m in providers)))
    meta = by_id[a.provider]
    if a.import_from:
        return run_one(meta, a)
    preflight(a, meta)
    return run_one(meta, a)


def main():
    ap = argparse.ArgumentParser(description="多商家识别后端统一入口")
    sub = ap.add_subparsers(dest="cmd")

    p_list = sub.add_parser("list", help="列出已注册的后端与凭据状态")
    p_list.add_argument("--json", action="store_true")

    p_run = sub.add_parser("run", help="跑一家后端（parse + adapt）")
    p_run.add_argument("--provider", default="auto", help="后端 id，或 auto")
    p_run.add_argument("--pdf", default="", help="输入 PDF（通常是 pdf_prep 切好的小 PDF）")
    p_run.add_argument("--first-page", type=int, default=0, help="切片第 1 页 = 真实 PDF 第几页")
    p_run.add_argument("--out", default="", help="输出 content_list.json 路径")
    p_run.add_argument("--raw-dir", default="", help="原始结果目录，默认 work/<provider>_raw")
    p_run.add_argument("--images-dir", default="", help="裁片目录，默认 <raw-dir>/images")
    p_run.add_argument("--pages-dir", default="pages", help="渲染好的页图目录（裁片用）")
    p_run.add_argument("--model", default="", help="覆盖 provider 的默认模型")
    p_run.add_argument("--page-ranges", default="", help='只解析某段，如 "1-10"（相对切片）')
    p_run.add_argument("--max-pages", type=int, default=0, help="页数预检上限（超了要 --force）")
    p_run.add_argument("--force", action="store_true", help="跳过体积/页数预检")
    p_run.add_argument("--dry-run", action="store_true", help="只打印将执行的命令")
    p_run.add_argument("--import", dest="import_from", default="",
                       help="导入已有 content_list.json（mineru 等 dsh-tool 模式）")

    a = ap.parse_args()
    if a.cmd == "list" or a.cmd is None:
        return cmd_list(getattr(a, "json", False))
    if a.cmd == "run":
        return cmd_run(a)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
