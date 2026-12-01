# -*- coding: utf-8 -*-
"""跑全部属性测试，输出「bug → 属性」对账矩阵。

用法：
  python3 run_props.py              # 全部
  python3 run_props.py P01 P05      # 只跑指定 bug
  python3 run_props.py --list       # 只列清单
  python3 run_props.py --md         # 顺手刷新 PROPERTIES.md

失败时退出码 1，并把 hypothesis 收缩后的最小反例打印出来。
"""
import importlib
import io
import os
import sys
import traceback

BASE = os.path.dirname(os.path.abspath(__file__))
if BASE not in sys.path:
    sys.path.insert(0, BASE)

from tests import harness                      # noqa: E402
from tests.bugs import BUGS                    # noqa: E402

MODULES = [
    "tests.test_meta",
    "tests.test_timeline",
    "tests.test_growth",
    "tests.test_indicators",
    "tests.test_liquidity",
    "tests.test_policy",
    "tests.test_budget",
    "tests.test_industry",
    "tests.test_inventory",
    "tests.test_guards",
    "tests.test_js",
]


def load():
    for m in MODULES:
        try:
            importlib.import_module(m)
        except Exception:
            print("!! 模块导入失败：%s" % m)
            traceback.print_exc()
            raise SystemExit(2)


def main(argv):
    load()
    cases = list(harness.REGISTRY)
    wanted = [a for a in argv if not a.startswith("-")]
    if wanted:
        cases = [c for c in cases if c.bug in wanted]

    if "--list" in argv:
        for c in cases:
            print("%-4s %-52s %s" % (c.bug, (BUGS.get(c.bug) or {}).get("title", "元测试")[:50],
                                     c.fn.__name__))
        return 0

    print("=" * 96)
    print("属性测试 · %d 条 bug / %d 条属性" % (len(BUGS), len(harness.REGISTRY)))
    print("=" * 96)

    passed, failed = [], []
    cur_bug = None
    for c in cases:
        if c.bug != cur_bug:
            cur_bug = c.bug
            info = BUGS.get(c.bug) or {
                "title": "（元测试）属性与登记表的对账",
                "symptom": "—", "invariant": "表里的每个 bug 都要有属性，属性也只能引用表里的编号",
            }
            print("\n%s  %s" % (c.bug, info["title"]))
            print("     症状：%s" % info["symptom"])
            print("     属性：%s" % info["invariant"])
        try:
            c.fn()
        except Exception as e:
            failed.append((c, e))
            print("  [失败] %s" % c.title)
            print("         %s: %s" % (type(e).__name__, str(e).split("\n")[0][:160]))
            for line in _falsifying(e):
                print("         %s" % line)
        else:
            passed.append(c)
            print("  [通过] %s" % c.title)

    print("\n" + "-" * 96)
    print("通过 %d / %d" % (len(passed), len(passed) + len(failed)))

    covered = {c.bug for c in harness.REGISTRY}
    gaps = sorted(set(BUGS) - covered)
    if gaps:
        print("未覆盖的 bug：%s" % "、".join(gaps))

    if "--md" in argv:
        write_md()

    return 1 if failed or gaps else 0


def _falsifying(exc):
    """把 hypothesis 收缩出的最小反例挑出来，别让关键信息埋在报告里。"""
    txt = "\n".join(getattr(exc, "__notes__", []) or [])
    if not txt:
        txt = str(exc)
    out = []
    for ln in txt.split("\n"):
        s = ln.strip()
        if s.startswith("Falsifying example") or s.startswith("Falsifying explicit"):
            out.append(s)
        elif s and not s.startswith(("Traceback", "File ", "  ")) and len(out) < 6 and \
                ("=" in s or "[" in s):
            out.append(s[:160])
    return out[:8]


def write_md():
    lines = [
        "# 已修 bug 的属性测试对照表",
        "",
        "由 `python3 run_props.py --md` 生成，勿手改。",
        "",
        "每个 bug 一条属性。属性不是「复现这个 bug」，而是「这一类 bug 不可能再出现」：",
        "输入由 hypothesis 生成并收缩，断言写的是不变量，不是某一条历史数据。",
        "",
        "| 编号 | 事故 | 根因 | 属性（必须恒成立） | 测试 |",
        "|---|---|---|---|---|",
    ]
    by = harness.by_bug()
    for bid in sorted(BUGS):
        b = BUGS[bid]
        fns = "<br>".join("`%s`" % c.fn.__name__ for c in by.get(bid, [])) or "**（缺）**"
        lines.append("| %s | %s | %s | %s | %s |" % (
            bid, b["symptom"], b["cause"], b["invariant"], fns))
    lines += [
        "",
        "## 为什么这么测",
        "",
        "- 属性测试跑的是「对所有输入」，所以换一份数据、换一年，结论仍然成立；",
        "  示例测试只能证明「当时那条数据修好了」。",
        "- 失败时 hypothesis 会收缩到最小反例，报错里直接给出能触发问题的最小输入。",
        "- 登记表与测试双向对账（`tests/test_meta.py`）：表里有 bug 没属性会失败，",
        "  属性引用了没登记的编号也会失败。",
        "",
    ]
    path = os.path.join(BASE, "PROPERTIES.md")
    io.open(path, "w", encoding="utf-8").write("\n".join(lines))
    print("\n已写入 %s" % path)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
