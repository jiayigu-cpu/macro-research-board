# -*- coding: utf-8 -*-
"""P10 / P11：流动性的价与量，以及滞后口径的发布闸门。

P10 的教训：把两个方向相反的信号「加权成一个分数」，看起来得到了一个
平滑的结论，实际是把信息抹掉了。价松量紧就是价松量紧，不能叫中性。
"""
import macro_v2 as M
from hypothesis import given, strategies as st

from .gen import month_seq, monthly, daily_per_month, month_gap, shrink_month
from .harness import prop

P_STATES = ["loose", "tight", "neutral"]
Q_STATES = ["expanding", "contracting", "neutral"]


# ---------------------------------------------------------------------
# P10 九种组合必须互不重叠，缺数据必须不可判
# ---------------------------------------------------------------------
@prop("P10", "九种价量组合的标签两两不同")
def p10_combo_injective():
    seen = {}
    for p in P_STATES:
        for q in Q_STATES:
            label, note = M.liquidity_combo(p, q)
            assert label and note, "%s+%s 缺少文案" % (p, q)
            assert label not in seen, "%s+%s 与 %s 得到相同标签「%s」" % (
                p, q, seen[label], label)
            seen[label] = "%s+%s" % (p, q)
    assert len(seen) == 9, "九种组合只生成了 %d 个不同结论" % len(seen)


@prop("P10", "任一腿缺数据即不可判，不拿另一腿硬凑")
@given(p=st.sampled_from(P_STATES + ["na", None]),
       q=st.sampled_from(Q_STATES + ["na", None]))
def p10_na_is_undecidable(p, q):
    label, note = M.liquidity_combo(p, q)
    if p in ("na", None) or q in ("na", None):
        assert label == "不可判", "%s+%s 应当不可判，实际「%s」" % (p, q, label)
        assert note, "不可判也必须说明原因"
        if p == "na" or q == "na":
            assert "缺" in note, "缺数据的说明要说清缺的是什么：%s" % note


@prop("P10", "价松量紧不得被解释成宽松已生效")
def p10_loose_price_tight_credit():
    label, note = M.liquidity_combo("loose", "contracting")
    assert label == "价松量紧"
    for bad in ("宽松已传导", "政策宽松生效", "信用在扩张"):
        assert bad not in note, "价松量紧的说明里出现了「%s」" % bad

    label2, note2 = M.liquidity_combo("tight", "expanding")
    assert label2 == "价紧量松"
    assert "紧的是价格" in note2


# ---------------------------------------------------------------------
# P11 社融滞后必须进发布闸门
# ---------------------------------------------------------------------
def _credit_ser(n=40, lag=0):
    """sf_inc 比月度基准早 lag 个月停更，模拟社融接口滞后。"""
    months = month_seq(n)
    ser = {
        "scissors": monthly([-5.0 + (i % 5) * 0.4 for i in range(n)], months),
        "credit_inc": monthly([1200.0 + i * 15 for i in range(n)], months),
    }
    if n - lag >= 25:
        ser["sf_inc"] = monthly([900.0 + i * 20 for i in range(n - lag)], months[:n - lag])
    return ser, months


@prop("P11", "滞后超过三个月才标 stale，且与滞后月数严格对应")
@given(lag=st.integers(min_value=0, max_value=12))
def p11_stale_threshold(lag):
    ser, months = _credit_ser(n=40, lag=lag)
    q = M.quantity_leg(ser)
    if not q.get("available"):
        return
    assert q["stale"] == (lag > 3), "滞后 %d 个月时 stale=%r" % (lag, q["stale"])
    if q["stale"]:
        assert "滞后" in q["note"], "标了 stale 却没说清滞后：%s" % q["note"]


@prop("P11", "stale 必须写进发布闸门原因")
@given(stale=st.booleans(), lag=st.integers(min_value=0, max_value=12))
def p11_release_mentions_stale(stale, lag):
    axes = {
        "growth": {"direction": "down"},
        "inflation": {"direction": "up"},
        "liquidity": {"direction": "down",
                      "quantity": {"available": True, "stale": stale,
                                   "sf_asof": "2026-04", "state": "contracting"}},
    }
    rel = M.build_release(axes, {"quality": "normal"}, {"status": "normal"},
                          {}, {"coverage": 1.0}, {"available": True})
    hit = [r for r in rel["reasons"] if "滞后" in r]
    if stale:
        assert hit, "信用数量已标 stale，发布闸门却没有提示"
        assert "2026-04" in hit[0], "闸门提示应带上滞后数据的具体日期"
    else:
        assert not hit, "未滞后却报了滞后：%r" % hit


@prop("P11", "核心轴缺数据时停止发布，优先级高于普通降级")
@given(missing=st.sampled_from(["growth", "inflation", "liquidity"]))
def p11_stopped_beats_degraded(missing):
    axes = {k: {"direction": "down"} for k in ("growth", "inflation", "liquidity")}
    axes[missing]["direction"] = "na"
    rel = M.build_release(axes, {"quality": "weak"}, {"status": "stopped"},
                          {"conflict": True}, {"coverage": 0.2}, {"available": False})
    assert rel["status"] == "stopped", "缺 %s 时仍按 %s 发布" % (missing, rel["status"])
    assert rel["can_publish"] is False
    assert missing[:4] in " ".join(rel["core_missing"]) or rel["core_missing"]
