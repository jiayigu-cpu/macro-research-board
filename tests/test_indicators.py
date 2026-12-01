# -*- coding: utf-8 -*-
"""P06 / P07 / P08 / P09：唯一指标字典。

这四条都是同一句话的四个反面：「同一个指标，全站只有一种说法」。
"""
import macro_v2 as M
from hypothesis import given, strategies as st

from .harness import prop

TREND_WORD = {"improving": "动能改善", "weakening": "动能走弱",
              "flat": "动能基本持平", "na": "待定"}

# 「水平为正」的适用范围是口径决策，不是实现细节：这里写死一份，用来对账。
# 从 macro_v2.LEVEL_IDS 里读会让属性变成自证——把常量改坏，测试跟着一起改口。
SPEC_LEVEL_IDS = {"iav", "iav_cum", "cpi", "ppi", "m1", "m2", "scissors",
                  "credit_cum_yoy", "loan_ttm_yoy", "fiscal_cum_yoy", "erp",
                  "surplus_m1ppi", "surplus_m2gdp", "omo_net", "omo_net20"}


# ---------------------------------------------------------------------
# P06 方向描述必须由 direction 生成，不能两处各写一套
# ---------------------------------------------------------------------
@prop("P06", "read_cn 只含与 direction 一致的趋势词")
@given(mc=st.floats(min_value=-5, max_value=5, allow_nan=False, allow_infinity=False),
       ma3=st.floats(min_value=-10, max_value=10, allow_nan=False, allow_infinity=False),
       eps=st.floats(min_value=0.0, max_value=0.3))
def p06_word_matches_direction(mc, ma3, eps):
    ind = M.make_indicator("iav", value=5.0, period="2026-10",
                           ma3=ma3, ma3_change=mc, eps=eps)
    txt, d = ind["read_cn"], ind["direction"]
    assert TREND_WORD[d] in txt, "direction=%s 但文案是「%s」" % (d, txt)
    for other, w in TREND_WORD.items():
        if other != d:
            assert w not in txt, "文案「%s」同时出现了 %s 与 %s 两种趋势词" % (txt, d, other)


@prop("P06", "同一 MA3 变化在任何卡片上得到同一个方向描述")
@given(mc=st.floats(min_value=-5, max_value=5, allow_nan=False, allow_infinity=False),
       ma3=st.floats(min_value=-10, max_value=10, allow_nan=False, allow_infinity=False))
def p06_same_input_same_text(mc, ma3):
    a = M.make_indicator("iav", value=4.8, period="2026-10", ma3=ma3, ma3_change=mc)
    b = M.make_indicator("iav", value=9.9, period="2024-01", ma3=ma3, ma3_change=mc)
    assert a["read_cn"] == b["read_cn"]
    assert a["direction"] == b["direction"]


@prop("P06", "「同比为正」不会被写成「上行」")
@given(v=st.floats(min_value=0.1, max_value=20),
       mc=st.floats(min_value=-3, max_value=-0.06))
def p06_level_positive_trend_negative(v, mc):
    ind = M.make_indicator("iav", value=v, ma3=v, ma3_change=mc)
    assert ind["level"] == "positive"
    assert ind["direction"] == "weakening"
    assert "上行" not in ind["read_cn"], ind["read_cn"]


# ---------------------------------------------------------------------
# P07 单位后缀
# ---------------------------------------------------------------------
@prop("P07", "非百分比指标不出现 pp")
@given(mc=st.floats(min_value=-5, max_value=5, allow_nan=False, allow_infinity=False))
def p07_no_pp_for_non_percent(mc):
    bad = []
    for iid, meta in M.INDICATOR_META.items():
        unit = meta[1]
        if unit == "%":
            continue
        ind = M.make_indicator(iid, value=100.0, ma3=100.0, ma3_change=mc)
        if "pp" in ind["read_cn"]:
            bad.append("%s(%s)：%s" % (iid, unit, ind["read_cn"]))
    assert not bad, "；".join(bad)


@prop("P07", "PMI 用「点」，百分比指标用 pp")
@given(mc=st.floats(min_value=0.06, max_value=5, allow_nan=False, allow_infinity=False))
def p07_point_and_pp(mc):
    pmi = M.make_indicator("pmi", value=49.5, ma3=49.6, ma3_change=mc)
    assert "点" in pmi["read_cn"] and "pp" not in pmi["read_cn"]
    cpi = M.make_indicator("cpi", value=0.4, ma3=0.5, ma3_change=mc)
    assert "pp" in cpi["read_cn"]


# ---------------------------------------------------------------------
# P08 「水平为正」只对同比类指标有意义
# ---------------------------------------------------------------------
@prop("P08", "白名单外的指标不再硬套「水平为正」")
def p08_level_only_for_yoy():
    assert set(M.LEVEL_IDS) == SPEC_LEVEL_IDS, \
        "白名单被改动：多了 %s，少了 %s" % (sorted(set(M.LEVEL_IDS) - SPEC_LEVEL_IDS),
                                            sorted(SPEC_LEVEL_IDS - set(M.LEVEL_IDS)))
    bad = []
    for iid in M.INDICATOR_META:
        ind = M.make_indicator(iid, value=3.0)
        if iid in SPEC_LEVEL_IDS:
            if ind["read_cn"] != "水平为正":
                bad.append("%s 在白名单内却没给水平描述" % iid)
        elif ind["read_cn"] != "":
            bad.append("%s → 「%s」" % (iid, ind["read_cn"]))
    assert not bad, "；".join(bad)


@prop("P08", "白名单内的同比类指标保留水平描述")
@given(v=st.floats(min_value=0.01, max_value=50))
def p08_yoy_keeps_level(v):
    for iid in ("iav", "cpi", "ppi", "m1", "m2", "credit_cum_yoy"):
        ind = M.make_indicator(iid, value=v)
        assert ind["read_cn"] == "水平为正", "%s → %r" % (iid, ind["read_cn"])
        ind2 = M.make_indicator(iid, value=-v)
        assert ind2["read_cn"] == "水平为负"


# ---------------------------------------------------------------------
# P09 一个指标一个 ID、一个中文名
# ---------------------------------------------------------------------
@prop("P09", "指标 ID 与中文名一一对应")
def p09_names_unique():
    owner = {}
    for iid, meta in M.INDICATOR_META.items():
        name = meta[0]
        if name in owner:
            raise AssertionError("两个 ID 共用中文名「%s」：%s / %s" % (name, owner[name], iid))
        owner[name] = iid


@prop("P09", "贷款投票口径与展示口径是两个 ID，中文名也不同")
def p09_loan_ids_split():
    assert "loan_ttm_yoy" in M.INDICATOR_META
    assert "credit_cum_yoy" in M.INDICATOR_META
    a, b = M.INDICATOR_META["loan_ttm_yoy"][0], M.INDICATOR_META["credit_cum_yoy"][0]
    assert a != b, "投票口径与累计同比仍同名：%s" % a
    assert "TTM" in a, "投票口径的命名必须体现 TTM，否则页面看不出用的是哪一套：%s" % a
