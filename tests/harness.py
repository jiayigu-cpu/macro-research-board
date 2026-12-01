# -*- coding: utf-8 -*-
"""属性测试的框架：登记、去重、按 bug 编号索引。

刻意不用 pytest：这个仓库的约定是「纯标准库能跑」，测试也不该为了跑起来而
引入一整套插件。hypothesis 只负责生成与收缩，调度在这里。
"""
from .bugs import BUGS


class Case(object):
    __slots__ = ("bug", "title", "fn")

    def __init__(self, bug, title, fn):
        self.bug = bug
        self.title = title or fn.__name__
        self.fn = fn

    def __repr__(self):
        return "<Case %s %s>" % (self.bug, self.fn.__name__)


REGISTRY = []


def prop(bug, title=""):
    """登记一条属性。bug 必须在 BUGS 表里，否则直接报错（防止凭空造编号）。

    META 是保留编号，用于「对账本身」的元测试，不对应具体 bug。
    """
    if bug != "META" and bug not in BUGS:
        raise KeyError("未登记的 bug 编号：%s，请先写进 tests/bugs.py" % bug)

    def deco(fn):
        REGISTRY.append(Case(bug, title, fn))
        return fn

    return deco


def by_bug():
    out = {}
    for c in REGISTRY:
        out.setdefault(c.bug, []).append(c)
    return out
