# -*- coding: utf-8 -*-
"""归一化转写产出（0 额度，确定性，幂等）—— 在 apply_fixes.py 之前跑。

修两类会让内容静默丢失/污染的问题：

1) 字段名：build.py 读课后题的解答用 `answer_md`（不是 `solution_md`）。
   转写规格书一度写错，若 exercises 里用了 `solution_md`，解答会在组装时被整条丢掉。
   → 把 `solution_md` 归并进 `answer_md`。

2) 占位文字：跨页条目在"没有内容的那一页"可能被写成「（见 p.167 续写）」之类。
   build.py 的合并逻辑不会删它，会直接印进成品。
   → 删掉这类纯占位串（匹配后整字段置空串）。

用法：
  python tools/normalize_transcripts.py --work-dir work/第4-5讲-125-169
  python tools/normalize_transcripts.py --work-dir <dir> --in-sub out --out-sub out
"""
import argparse
import glob
import json
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

_ap = argparse.ArgumentParser(description="归一化转写产出（字段名 + 占位文字）")
_ap.add_argument("--work-dir", required=True)
_ap.add_argument("--in-sub", default="out", help="输入子目录（默认 out）")
_ap.add_argument("--out-sub", default=None, help="输出子目录（默认原地覆盖）")
_a = _ap.parse_args()

SRC = os.path.join(_a.work_dir, _a.in_sub)
DST = os.path.join(_a.work_dir, _a.out_sub) if _a.out_sub else SRC

# 「（见 p.167 续写）」「（同前页，书页160承上）」「（承上页）」这类纯占位。
# 判据 = 命中占位关键词 + 长度很短（正文里出现「见」字很常见，必须靠长度兜住，
# 否则会把「求函数 $$f(x)=x^2\ln(1+x)$$」这种正常短题干误删）。
PLACEHOLDER_HINT = re.compile(
    r"见\s*(?:PDF\s*)?p\.?\s*\d+|续写|续下页|见下页|见上页|见后续|同前页|承上|承前|同上页|见正文"
)


def is_placeholder(s):
    t = (s or "").strip()
    if not t or len(t) > 40:
        return False
    return bool(PLACEHOLDER_HINT.search(t))


stats = {"files": 0, "ex_answer_moved": 0, "placeholder_cleared": 0, "pages": 0}

for f in sorted(glob.glob(os.path.join(SRC, "batch_*.json"))):
    doc = json.load(open(f, encoding="utf-8"))
    for pg in doc.get("pages") or []:
        stats["pages"] += 1

        # 1) exercises: solution_md → answer_md
        for ex in pg.get("exercises") or []:
            sol = (ex.get("solution_md") or "").strip()
            if not sol:
                continue
            if is_placeholder(sol):
                ex["solution_md"] = ""
                stats["placeholder_cleared"] += 1
                continue
            cur = (ex.get("answer_md") or "").strip()
            if not cur:
                ex["answer_md"] = ex.pop("solution_md")
                stats["ex_answer_moved"] += 1
            else:
                # 两边都有内容：并列保留，避免丢
                ex["answer_md"] = cur + "\n\n" + sol
                ex.pop("solution_md", None)
                stats["ex_answer_moved"] += 1

        # 2) 清各类字段里的纯占位
        for key in ("examples", "exercises"):
            for it in pg.get(key) or []:
                for fld in ("statement_md", "solution_md", "answer_md"):
                    if is_placeholder(it.get(fld)):
                        it[fld] = ""
                        stats["placeholder_cleared"] += 1
        # knowledge_md 是长文本，整段判断抓不到夹在里面的占位行
        # （实测「（承上页例5.15解答）用参数求导法，有」这种），必须按行清。
        kn = pg.get("knowledge_md")
        if kn:
            lines = kn.split("\n")
            kept = [ln for ln in lines if not is_placeholder(ln)]
            gone = len(lines) - len(kept)
            if gone:
                pg["knowledge_md"] = "\n".join(kept)
                stats["placeholder_cleared"] += gone

    os.makedirs(DST, exist_ok=True)
    out = os.path.join(DST, os.path.basename(f))
    json.dump(doc, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    stats["files"] += 1

print("归一化完成：%d 个批次 / %d 页" % (stats["files"], stats["pages"]))
print("  课后题解答从 solution_md 归并到 answer_md：%d 处" % stats["ex_answer_moved"])
print("  清除占位文字：%d 处" % stats["placeholder_cleared"])
print("  输出目录：%s" % DST)
