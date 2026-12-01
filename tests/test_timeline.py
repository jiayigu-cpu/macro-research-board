# -*- coding: utf-8 -*-
"""P01 / P02：时间轴与均线方向。

这两条是同一次事故的两面：月份轴被前值结转推长（P01），均线的比较对象又错成
3 期前（P02），合起来让一个真实拐点在页面上完全看不出来。
"""
import macro_v2 as M
from hypothesis import given, strategies as st

from .gen import month_seq, monthly, ramp
from .harness import prop


# ---------------------------------------------------------------------
# P01 判定锚点必须落在「有真实观测」的月份上
# ---------------------------------------------------------------------
@prop("P01", "尾部结转不改变判定锚点与均线读数")
@given(n=st.integers(min_value=14, max_value=30),
       pad=st.integers(min_value=1, max_value=8),
       step=st.floats(min_value=0.02, max_value=1.2))
def p01_tail_padding(n, pad, step):
    keys = ["iav", "ppi"]
    base_months = month_seq(n)

    # 两个序列发布节奏差 pad 个月：ppi 已出到 n+pad，iav 停在 n
    ser_uneven = {
        "iav": monthly(ramp(n, 5.0, step), base_months),
        "ppi": monthly([-1.0] * (n + pad), month_seq(n + pad)),
    }
    # 同一份数据把 ppi 截到 n 个月（即「没有尾部结转」的版本）
    ser_aligned = {
        "iav": monthly(ramp(n, 5.0, step), base_months),
        "ppi": monthly([-1.0] * n, base_months),
    }

    months_u, mu = M.align_monthly(ser_uneven, keys)
    real = M.real_tail(ser_uneven, keys)
    i = M.tail_idx(real, months_u, keys)

    months_a, ma = M.align_monthly(ser_aligned, keys)

    # 性质 1：锚点月份上，每条序列都有真实观测（不是结转值）
    for k in keys:
        assert M._map(ser_uneven, k, True).get(months_u[i]) is not None, \
            "%s 在锚点 %s 只有结转值" % (k, months_u[i])

    # 性质 2：锚点就是「无结转」版本的最后一期
    assert months_u[i] == months_a[-1], \
        "锚点 %s 应等于真实末月 %s" % (months_u[i], months_a[-1])

    # 性质 3：两边的 MA3 与方向读数完全相同
    a_u = M.ma_at(mu["iav"], i, 3)
    a_a = M.ma_at(ma["iav"], len(months_a) - 1, 3)
    assert a_u == a_a, "结转版本 MA3=%r，真实版本 MA3=%r" % (a_u, a_a)

    d_u, delta_u = M.direction(mu["iav"], i, 3, 1, 0.05)
    d_a, delta_a = M.direction(ma["iav"], len(months_a) - 1, 3, 1, 0.05)
    assert (d_u, delta_u) == (d_a, delta_a), "方向不一致：%r vs %r" % ((d_u, delta_u), (d_a, delta_a))

    # 性质 4：如果偷懒用 len(months)-1，就会拿到被结转值拉平的错误读数——
    # 这正是事故现场，写在这里是为了让「省掉 tail_idx」立刻现形。
    if pad >= 2:
        naive = M.direction(mu["iav"], len(months_u) - 1, 3, 1, 0.05)
        assert abs((naive[1] or 0.0)) <= abs(delta_u or 0.0) + 1e-12, \
            "尾部结转不该让变化量变大：naive=%r vs 正确=%r" % (naive[1], delta_u)


@prop("P01", "锚点不超出任一序列的发布进度")
@given(n=st.integers(min_value=13, max_value=26),
       lags=st.lists(st.integers(min_value=0, max_value=6), min_size=3, max_size=3))
def p01_anchor_never_ahead(n, lags):
    keys = ["a", "b", "c"]
    longest = n + max(lags)
    months = month_seq(longest)
    ser = {}
    for k, lag in zip(keys, lags):
        ser[k] = monthly([1.0] * (n + lag), months[:n + lag])

    ms, arr = M.align_monthly(ser, keys)
    i = M.tail_idx(M.real_tail(ser, keys), ms, keys)
    assert 0 <= i < len(ms)
    for k in keys:
        assert M._map(ser, k, True).get(ms[i]) is not None


# ---------------------------------------------------------------------
# P02 均线比较对象是「上期均线」，不是 3 期前
# ---------------------------------------------------------------------
@prop("P02", "span=1 时方向等于本期 MA3 与上期 MA3 之差的符号")
@given(vals=st.lists(st.floats(min_value=-60, max_value=60, allow_nan=False,
                               allow_infinity=False), min_size=6, max_size=40),
       eps=st.floats(min_value=0.0, max_value=0.3))
def p02_span_one(vals, eps):
    for i in range(3, len(vals)):
        a, b = M.ma_at(vals, i, 3), M.ma_at(vals, i - 1, 3)
        d, delta = M.direction(vals, i, 3, 1, eps)
        if a is None or b is None:
            assert d == "na" and delta is None
            continue
        assert delta is not None, "数据充足却没有算出变化量（方向函数看错了比较对象）"
        assert abs(delta - (a - b)) < 1e-9, "变化量定义被改了：%r vs %r" % (delta, a - b)
        if abs(a - b) < eps:
            assert d == "flat", "带内应判走平：delta=%r eps=%r" % (a - b, eps)
        elif a > b:
            assert d == "up"
        else:
            assert d == "down"


@prop("P02", "单调序列永不判「走平」，反向单调必为下行")
@given(n=st.integers(min_value=8, max_value=30),
       step=st.floats(min_value=0.06, max_value=2.0))
def p02_monotone_never_flat(n, step):
    up = ramp(n, 10.0, step)
    down = ramp(n, 10.0, -step)
    for i in range(3, n):
        assert M.direction(up, i, 3, 1, 0.05)[0] == "up"
        assert M.direction(down, i, 3, 1, 0.05)[0] == "down"


# ---------------------------------------------------------------------
# P28 日频指标跨月领先时，卡面与轴必须同源
# ---------------------------------------------------------------------
@prop("P28", "螺纹钢日频跨月领先时，指标字典与增长轴取同一交易日")
@given(n=st.integers(min_value=14, max_value=24),
       extra=st.integers(min_value=1, max_value=4),
       lead=st.floats(min_value=3200, max_value=4200))
def p28_daily_leads_monthly_axis(n, extra, lead):
    from .gen import axes_ser
    ser = axes_ser(n=n)
    nxt = month_seq(n + 1)[-1]
    # 日频数据比月频轴早跨月：追加下个月的头几天
    for d in range(1, extra + 1):
        ser["rb"]["points"].append(("%s-%02d" % (nxt, d), lead))

    axes, octant, mm, ctx = M.build_axes(ser)
    ind = M.build_indicators(ser, mm, ctx["months"],
                             {"available": False}, {"available": False})

    assert ind["rb"]["period"][:7] == ctx["months"][-1], \
        "卡面日期 %s 跑到了月频轴（%s）之后" % (ind["rb"]["period"], ctx["months"][-1])
    assert ind["rb"]["value"] == axes["growth"]["votes"]["rb_price"], \
        "卡面 %r 与轴 %r 不是同一个交易日的值" % (ind["rb"]["value"],
                                                  axes["growth"]["votes"]["rb_price"])

    chk = M.verify_consistency(ind, axes, {"available": False}, {"available": False})
    bad = [i for i in chk["issues"] if "螺纹钢" in i]
    assert not bad, "一致性校验报错：%r" % (bad,)
