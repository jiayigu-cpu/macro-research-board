# -*- coding: utf-8 -*-
"""P21 / P22：库存周期。

库存这块一直在「用代理凑结论」的边缘上，所以两条属性都盯同一件事：
不确定的时候要说不确定，而不是给一个看起来很确定的阶段名。
"""
import macro_v2 as M
from hypothesis import given, strategies as st

from .gen import month_seq, monthly, ramp
from .harness import prop

DIRS = ("上行", "下行")


def inv_case(n=30, d_step=0.0, p_step=0.0, inv_yoy=None):
    months = month_seq(n)
    ser = {
        "iav": monthly(ramp(n, 5.0, d_step), months),
        "ppi": monthly(ramp(n, -2.0, p_step), months),
    }
    if inv_yoy is not None:
        ser["inv_yoy"] = monthly(inv_yoy, months)
    ms, mm = M.align_monthly(ser, ["iav", "ppi"])
    return M.build_inventory(ser, mm, ms)


# ---------------------------------------------------------------------
# P22 方向没定就说没定
# ---------------------------------------------------------------------
@prop("P22", "任一方向未定时必须输出不可判，不给阶段名")
@given(d_step=st.floats(min_value=-1.0, max_value=1.0, allow_nan=False, allow_infinity=False),
       p_step=st.floats(min_value=-1.0, max_value=1.0, allow_nan=False, allow_infinity=False),
       n=st.integers(min_value=14, max_value=30))
def p22_undecidable_when_flat(d_step, p_step, n):
    inv = inv_case(n=n, d_step=d_step, p_step=p_step)
    if inv.get("available"):
        assert inv["demand"] in DIRS, "需求方向「%s」不该出现在已判定结果里" % inv["demand"]
        assert inv["stock"] in DIRS, "库存方向「%s」不该出现在已判定结果里" % inv["stock"]
        assert inv.get("stage"), "判定可行却没有阶段名"
        assert not inv.get("unjudgeable")
    else:
        assert inv.get("unjudgeable") is True, "数据不足却没标不可判"
        assert "不可判" in inv.get("note", ""), "不可判要说清楚：%s" % inv.get("note")
        assert "stage" not in inv or not inv.get("stage")


@prop("P22", "需求走平时（水平不变）一定不可判")
@given(p_step=st.floats(min_value=-1.0, max_value=1.0, allow_nan=False, allow_infinity=False))
def p22_flat_demand_unjudgeable(p_step):
    inv = inv_case(d_step=0.0, p_step=p_step)
    assert inv.get("available") is False, "需求完全走平却给出了阶段「%s」" % inv.get("stage")
    assert inv.get("unjudgeable") is True


# ---------------------------------------------------------------------
# P21 涨价不是累库
# ---------------------------------------------------------------------
@prop("P21", "标了价格驱动就必须说清「不等同累库」")
@given(d_step=st.floats(min_value=-1.0, max_value=1.0, allow_nan=False, allow_infinity=False),
       p_step=st.floats(min_value=-1.0, max_value=1.0, allow_nan=False, allow_infinity=False))
def p21_price_driven_disclosure(d_step, p_step):
    inv = inv_case(d_step=d_step, p_step=p_step)
    if not inv.get("available"):
        return
    if inv.get("price_driven"):
        assert inv["stock"] in DIRS
        assert inv["quality"] == "weak", "价格驱动的库存代理不该是正常口径"
        assert "不等同" in inv["note"], "价格驱动的库存上行必须提示不等同累库：%s" % inv["note"]


@prop("P21", "PPI 明显跑赢需求时，必须标成价格驱动")
@given(d_step=st.floats(min_value=0.1, max_value=0.5, allow_nan=False, allow_infinity=False),
       mult=st.floats(min_value=4.0, max_value=20.0, allow_nan=False, allow_infinity=False))
def p21_price_dominance_detected(d_step, mult):
    inv = inv_case(d_step=d_step, p_step=d_step * mult)
    assert inv.get("available"), "需求与库存都在上行，却判不可判"
    assert inv["proxy"] is True, "没有产成品存货接口时应当标代理"
    assert inv["price_driven"] is True, \
        "PPI 涨幅是需求的 %.0f 倍却没标价格驱动：%s" % (mult, inv["note"])


@prop("P21", "有真实存货数据时不标代理、不降级")
@given(d_step=st.floats(min_value=0.1, max_value=0.6, allow_nan=False, allow_infinity=False))
def p21_real_inventory_not_proxy(d_step):
    inv = inv_case(d_step=d_step, p_step=0.0,
                   inv_yoy=ramp(30, -2.0, 0.4))
    assert inv.get("available") is True
    assert inv["proxy"] is False, "已接产成品存货同比，却仍标代理"
    assert inv["quality"] == "normal"
    assert inv["strong"] is True
