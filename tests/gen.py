# -*- coding: utf-8 -*-
"""构造合成数据的工具。

原则：属性测试只依赖「形状对得上」的假数据，不依赖 data.json。
真实数据会漂移，属性不会。
"""
import math
import random

from hypothesis import strategies as st


# --------------------------------------------------------------------
# 月份与序列
# --------------------------------------------------------------------
def month_seq(n, y0=2023, m0=1):
    out = []
    for i in range(n):
        t = y0 * 12 + (m0 - 1) + i
        out.append("%04d-%02d" % (t // 12, t % 12 + 1))
    return out


def shrink_month(m, k):
    y, mo = int(m[:4]), int(m[5:7])
    t = y * 12 + (mo - 1) - k
    return "%04d-%02d" % (t // 12, t % 12 + 1)


def mk(points, freq="M", unit="%"):
    return {"points": list(points), "freq": freq, "unit": unit}


def monthly(vals, months):
    return mk([(m, v) for m, v in zip(months, vals)])


def daily_per_month(vals, months, day=15):
    return mk([("%s-%02d" % (m, day), v) for m, v in zip(months, vals)], "D")


def month_gap(a, b):
    """b 比 a 晚多少个月。"""
    return (int(b[:4]) * 12 + int(b[5:7])) - (int(a[:4]) * 12 + int(a[5:7]))


# --------------------------------------------------------------------
# 三轴测试用的整包合成 SER
# --------------------------------------------------------------------
def ramp(n, start, step):
    return [start + step * i for i in range(n)]


def axes_ser(n=24, iav=None, pmi=None, cpi=None, ppi=None, rb=None, rb_ma60=None,
             dr=None, omo=1.40, sf=None, credit=None, fiscal=None, m1=None, m2=None):
    """构造一份够 build_axes 跑的 SER。

    默认值刻意做成「增长下行、双端低通胀、资金价格中性」的组合，
    各属性只覆盖自己关心的那几条序列。
    """
    months = month_seq(n)
    iav = iav if iav is not None else [5.0] * n
    pmi = pmi if pmi is not None else [49.5] * n
    cpi = cpi if cpi is not None else [0.4] * n
    ppi = ppi if ppi is not None else [-1.5] * n
    rb = rb if rb is not None else [3600.0] * n
    rb_ma60 = rb_ma60 if rb_ma60 is not None else [3800.0] * n
    dr = dr if dr is not None else [omo] * n
    m1 = m1 if m1 is not None else [3.0] * n
    m2 = m2 if m2 is not None else [8.0] * n

    ser = {
        "iav": monthly(iav, months),
        "pmi": monthly(pmi, months),
        "cpi": monthly(cpi, months),
        "ppi": monthly(ppi, months),
        "m1": monthly(m1, months),
        "m2": monthly(m2, months),
        "scissors": monthly([a - b for a, b in zip(m1, m2)], months),
        "surplus_m1ppi": monthly([a - b for a, b in zip(m1, ppi)], months),
        "rb": daily_per_month(rb, months),
        "rb_ma60": daily_per_month(rb_ma60, months),
        "dr007": daily_per_month(dr, months),
        "omo_r7d": mk([("%s-01" % months[-1], omo)], "E"),
    }
    if sf is not None:
        ser["sf_inc"] = monthly(sf, months)
    if credit is not None:
        ser["credit_inc"] = monthly(credit, months)
    if fiscal is not None:
        ser["fiscal_cum_yoy"] = monthly(fiscal, months)
    return ser


def noisy(n, base, scale, seed=0):
    """带确定性噪声的序列：hypothesis 需要可复现，不用真随机。"""
    rnd = random.Random(seed)
    return [base + rnd.uniform(-scale, scale) for _ in range(n)]


# --------------------------------------------------------------------
# hypothesis 策略
# --------------------------------------------------------------------
def st_small_float(lo=-20.0, hi=20.0):
    return st.floats(min_value=lo, max_value=hi, allow_nan=False, allow_infinity=False)


st_month_list = st.integers(min_value=12, max_value=40).map(lambda n: month_seq(n))


def st_month_values(n):
    """与月份等长的取值序列，保证没有 None（None 会走另一条分支）。"""
    return st.lists(st_small_float(), min_size=n, max_size=n)
