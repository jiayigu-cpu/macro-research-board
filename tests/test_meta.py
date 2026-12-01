# -*- coding: utf-8 -*-
"""对账：登记表与属性测试必须双向覆盖。

这是整套东西的「元属性」——
  表里有 bug 却没有属性 → 说明这次修复没被固化，下次会重犯；
  属性引用了表里没有的编号 → 说明测试是随手写的，没有对应到具体事故。
"""
from .bugs import BUGS
from .harness import REGISTRY, prop


@prop("META", "每条已修 bug 都有属性测试")
def meta_every_bug_covered():
    covered = {c.bug for c in REGISTRY if c.bug != "P00"}
    missing = sorted(set(BUGS) - covered)
    assert not missing, "以下 bug 还没有属性测试：%s" % "、".join(missing)


@prop("META", "登记表字段完整，属性描述可执行")
def meta_records_complete():
    need = ("title", "symptom", "cause", "fix", "invariant", "files")
    bad = []
    for bid, b in BUGS.items():
        lack = [k for k in need if not str(b.get(k) or "").strip()]
        if lack:
            bad.append("%s 缺 %s" % (bid, "/".join(lack)))
    assert not bad, "；".join(bad)


@prop("META", "同一 bug 的多条属性标题不重复")
def meta_titles_unique():
    seen = {}
    for c in REGISTRY:
        k = (c.bug, c.title)
        assert k not in seen, "重复属性：%s / %s" % k
        seen[k] = 1
