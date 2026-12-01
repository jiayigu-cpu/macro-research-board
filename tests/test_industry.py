# -*- coding: utf-8 -*-
"""P18 / P19 / P20：行业双引擎裁决。

P18 那次的报错很典型：`x.name is undefined`——不是前端写错，是后端往同一个
列表里塞了两种东西。所以这里断言的是「结构必须稳定」，不是「这次渲染没崩」。
"""
import macro_v2 as M
from hypothesis import given, strategies as st

from .harness import prop

ALL_NAMES = sorted({n for g in M.IND_GROUPS.values() for n in g})
LABELS = ["趋势跟踪", "弱势整理", "高拥挤筑顶", "困境反转", "超跌反弹"]


@st.composite
def st_items(draw):
    n = draw(st.integers(min_value=0, max_value=8))
    return [{
        "name": draw(st.sampled_from(ALL_NAMES)),
        "label": draw(st.sampled_from(LABELS)),
        "mom20": draw(st.floats(min_value=-0.4, max_value=0.4, allow_nan=False, allow_infinity=False)),
        "heat_pct": draw(st.floats(min_value=0.0, max_value=1.0)),
        "price_pctile": draw(st.floats(min_value=0.0, max_value=1.0)),
        "triggered": draw(st.booleans()),
        "events": draw(st.lists(
            st.fixed_dictionaries({
                "name": st.text(min_size=1, max_size=6),
                "effective": st.booleans(),
                "ir": st.floats(min_value=0, max_value=3, allow_nan=False, allow_infinity=False),
                "n": st.integers(min_value=0, max_value=60)}),
            max_size=3)),
    } for _ in range(n)]


def _oct(oid, growth_bit):
    return {"id": oid, "name": M.OCTANTS[oid]["name"], "bits": {"growth": growth_bit},
            "headline": "增长下行 · 双端通胀 · 价中性" if not growth_bit else "增长上行 · 低通胀 · 价松"}


st_oct = st.tuples(st.integers(min_value=1, max_value=8), st.booleans())
st_inv = st.fixed_dictionaries({
    "available": st.booleans(),
    "stage_id": st.sampled_from([1, 2, 3, 4]),
    "quality": st.sampled_from(["normal", "weak"]),
})


# ---------------------------------------------------------------------
# P18 输出结构稳定：四个列表里只能是同一种东西
# ---------------------------------------------------------------------
@prop("P18", "四个输出列表的元素结构完全一致")
@given(items=st_items(), oc=st_oct, inv=st_inv)
def p18_lists_homogeneous(items, oc, inv):
    v = M.build_industry_verdict({"available": True, "items": items}, _oct(*oc), inv)
    for key in ("executable", "watch", "trade_only", "crowded"):
        for it in v[key]:
            assert isinstance(it, dict), "%s 里混进了 %r" % (key, type(it).__name__)
            assert it.get("name"), "%s 里有条目没有 name" % key
            assert isinstance(it.get("events"), list)
            for e in it["events"]:
                assert isinstance(e, str), "%s 的 events 里混进了 %r" % (key, type(e).__name__)


@prop("P18", "计数与列表长度始终一致")
@given(items=st_items(), oc=st_oct, inv=st_inv)
def p18_counts_match(items, oc, inv):
    v = M.build_industry_verdict({"available": True, "items": items}, _oct(*oc), inv)
    c = v["counts"]
    assert c["executable"] == len(v["executable"])
    assert c["watch"] == len(v["watch"])
    assert c["trade_only"] == len(v["trade_only"])
    assert c["crowded"] == len(v["crowded"])
    assert c["triggered"] == sum(1 for i in items if i.get("triggered"))


# ---------------------------------------------------------------------
# P19 双确认为 0 必须收口成「无观点」
# ---------------------------------------------------------------------
@prop("P19", "裁决标签与可执行清单严格对应")
@given(items=st_items(), oc=st_oct, inv=st_inv)
def p19_verdict_matches_executable(items, oc, inv):
    v = M.build_industry_verdict({"available": True, "items": items}, _oct(*oc), inv)
    n = len(v["executable"])
    assert v["label"], "裁决必须有一句人话，不能只有枚举值"
    if n == 0:
        assert v["verdict"] in ("observe", "no_view"), \
            "可执行为 0 却给了 %s（%s）" % (v["verdict"], v["label"])
    else:
        assert v["verdict"] == "executable", "有 %d 个可执行却标成 %s" % (n, v["verdict"])


@prop("P19", "没有任何信号时明确输出「无观点」")
@given(oc=st_oct)
def p19_empty_is_no_view(oc):
    v = M.build_industry_verdict({"available": True, "items": []}, _oct(*oc), {"available": False})
    assert v["verdict"] == "no_view"
    assert v["label"], "无观点也要写清楚是「无观点」"


@prop("P19", "仅事件触发的不进可执行清单")
@given(oid=st.sampled_from([5, 6]))
def p19_event_only_not_executable(oid):
    # 医药生物不在阶段 2/3 的推荐池里，只被事件触发 → 只能进交易性机会
    items = [{"name": "医药生物", "label": "趋势跟踪", "heat_pct": 0.2, "triggered": True,
              "events": [{"name": "上破 60 日均值", "effective": True, "ir": 1.2, "n": 12}]}]
    v = M.build_industry_verdict({"available": True, "items": items},
                                 _oct(oid, growth_bit=True),
                                 {"available": False})
    assert len(v["executable"]) == 0, "只有事件触发就进了可执行清单"
    assert len(v["trade_only"]) == 1, "仅事件应归入交易性机会"


@prop("P19", "池内 + 事件触发 + 不高拥挤 = 双确认可执行")
@given(oid=st.sampled_from([5, 6]))
def p19_double_confirm_is_executable(oid):
    names = [n for g in M.STAGE_DEF[M.OCTANT_STAGE[oid]][1] for n in M.IND_GROUPS[g]]
    items = [{"name": names[0], "label": "趋势跟踪", "heat_pct": 0.5, "triggered": True,
              "events": [{"name": "上破 60 日均值", "effective": True, "ir": 1.2, "n": 12}]}]
    v = M.build_industry_verdict({"available": True, "items": items},
                                 _oct(oid, growth_bit=True),
                                 {"available": False})
    assert v["counts"]["executable"] + v["counts"]["crowded"] == 1, \
        "双确认标的既没进可执行也没进拥挤降级：%r" % (v["counts"],)


# ---------------------------------------------------------------------
# P20 阶段与增长轴冲突必须降级
# ---------------------------------------------------------------------
@prop("P20", "冲突时可执行清单必须为空并给出说明")
@given(items=st_items(), oc=st_oct, inv=st_inv)
def p20_conflict_downgrades(items, oc, inv):
    v = M.build_industry_verdict({"available": True, "items": items}, _oct(*oc), inv)
    if not v["conflict"]:
        return
    assert v["executable"] == [], "阶段与增长轴冲突仍有可执行清单"
    assert v["conflict_note"], "冲突却没说明冲突在哪"
    assert v["verdict"] != "executable"


@prop("P20", "强制构造冲突：复苏阶段 + 增长下行 + 双确认标的")
@given(oid=st.sampled_from([5, 6]))
def p20_forced_conflict(oid):
    # 把阶段池里的行业全部做成「已被事件触发」的双确认标的
    groups = M.STAGE_DEF[M.OCTANT_STAGE[oid]][1]
    names = [n for g in groups for n in M.IND_GROUPS[g]]
    items = [{"name": n, "label": "趋势跟踪", "heat_pct": 0.2, "triggered": True,
              "events": [{"name": "上破 60 日均值", "effective": True, "ir": 1.1, "n": 10}]}
             for n in names[:4]]

    v = M.build_industry_verdict({"available": True, "items": items},
                                 _oct(oid, growth_bit=False),
                                 {"available": False, "stage_id": 1})
    assert v["stage_id"] in (2, 3), "卦限 %s 应映射到复苏阶段，实际 %r" % (oid, v["stage_id"])
    assert v["conflict"] is True, "增长下行 + 复苏阶段未标冲突"
    assert v["executable"] == [], "冲突时仍给出 %d 个可执行标的" % len(v["executable"])
    assert v["counts"]["executable"] == 0
    assert names and v["watch"], "被降级的标的应进入观察池，而不是消失"


@prop("P20", "冲突只发生在复苏阶段遇到增长下行")
@given(oc=st_oct, inv=st_inv)
def p20_conflict_condition(oc, inv):
    item = {"name": "钢铁", "label": "趋势跟踪", "heat_pct": 0.2, "triggered": True,
            "events": [{"name": "上破 60 日均值", "effective": True, "ir": 1.0, "n": 10}]}
    v = M.build_industry_verdict({"available": True, "items": [item]}, _oct(*oc), inv)
    sid, gbit = v["stage_id"], oc[1]
    want = sid in (2, 3) and not gbit
    assert v["conflict"] == want, "阶段 %s / 增长位 %s 的冲突标记错了" % (sid, gbit)
