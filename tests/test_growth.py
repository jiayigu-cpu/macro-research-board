# -*- coding: utf-8 -*-
"""P03 / P04 / P05：增长轴与流动性位的判定。

P03 是这套系统里最贵的一次错误：三票里两票在喊下行，页面却写「增长上行」。
P04 是它的后继事故——修成多数决之后，又在外层套了两期确认，导致票型和结论打架。
"""
import macro_v2 as M
from hypothesis import given, strategies as st

from .gen import axes_ser, month_seq, mk, ramp
from .harness import prop

VOTE_MAP = {1: "正", 0: "中", -1: "负"}


def _ser_with_votes(v1, v2, v3, n=24):
    """按三票的期望取值造数据：+1 / 0 / -1。"""
    iav = ramp(n, 5.0, 0.30) if v1 > 0 else (ramp(n, 9.0, -0.30) if v1 < 0 else [5.0] * n)

    pmi = [52.0] * n if v2 > 0 else ([48.0] * n if v2 < 0 else [49.5] * n)
    if v2 == 0:
        pmi[-2], pmi[-1] = 51.0, 49.0          # 两月分处荣枯线两侧 → 记中性

    if v3 > 0:
        rb, ma60 = [3900.0] * n, [3800.0] * n
    elif v3 < 0:
        rb, ma60 = [3700.0] * n, [3800.0] * n
    else:
        rb, ma60 = [], []                      # 0 表示这一票缺数据，而不是「持平」

    return axes_ser(n=n, iav=iav, pmi=pmi, rb=rb, rb_ma60=ma60)


def _majority(votes):
    up, dn = votes.count(1), votes.count(-1)
    if up >= 2 and up > dn:
        return "up"
    if dn >= 2 and dn > up:
        return "down"
    return "flat"


# ---------------------------------------------------------------------
# P03 三票多数决：少数派不能翻盘，单票不能定方向
# ---------------------------------------------------------------------
@prop("P03", "任意三票组合下，增长轴结论等于多数票")
def p03_majority_rule():
    bad = []
    for v1 in (1, 0, -1):
        for v2 in (1, 0, -1):
            for v3 in (1, 0, -1):
                ser = _ser_with_votes(v1, v2, v3)
                axes, octant, _, _ = M.build_axes(ser)
                got = (axes or {}).get("growth", {}).get("direction")
                # v3==0 表示螺纹钢这一票缺数据（缺失不等于中性）
                votes = [v1, v2] + ([v3] if v3 != 0 else [])
                want = _majority(votes)
                if got != want:
                    bad.append("①%s②%s③%s → 期望 %s 实际 %s"
                               % (VOTE_MAP[v1], VOTE_MAP[v2], VOTE_MAP[v3], want, got))
    assert not bad, "；".join(bad[:6])


@prop("P03", "两票向下时结论不得为上行（旧规则在这里出过事）")
@given(neg=st.lists(st.sampled_from([1, 0, -1]), min_size=2, max_size=2,
                    unique=False))
def p03_two_down_never_up(neg):
    for combo in ((-1, -1, 1), (-1, -1, 0), (0, -1, -1)):
        ser = _ser_with_votes(*combo)
        axes, _, _, _ = M.build_axes(ser)
        d = (axes or {}).get("growth", {}).get("direction")
        assert d != "up", "%r 有两票向下却判上行" % (combo,)


@prop("P03", "PMI 连续两月在荣枯线下必须计入负票")
@given(pmi=st.floats(min_value=30.0, max_value=49.9))
def p03_pmi_below_counts(pmi):
    n = 20
    ser = axes_ser(n=n, iav=[5.0] * n, pmi=[pmi] * n,
                   rb=[3700.0] * n, rb_ma60=[3800.0] * n)
    axes, _, _, _ = M.build_axes(ser)
    votes = axes["growth"]["votes"]
    assert votes["pmi"] == -1, "PMI=%r 连续两月在下方，却记成 %r" % (pmi, votes["pmi"])


@prop("P03", "单票为真不足以把增长判成上行")
@given(which=st.sampled_from(["iav", "pmi", "rb"]))
def p03_single_vote_not_enough(which):
    v = {"iav": (1, 0, 0), "pmi": (0, 1, 0), "rb": (0, 0, 1)}[which]
    ser = _ser_with_votes(*v)
    axes, _, _, _ = M.build_axes(ser)
    assert axes["growth"]["direction"] != "up", "%s 单票为真就判了上行" % which


# ---------------------------------------------------------------------
# P04 confirm=1 时不允许再有「维持原状态」
# ---------------------------------------------------------------------
@prop("P04", "confirm=1 时输出方向恒等于输入方向")
@given(raw=st.lists(st.tuples(st.sampled_from(["up", "down", "flat", "na"]),
                              st.one_of(st.none(),
                                        st.floats(min_value=-3, max_value=3,
                                                  allow_nan=False, allow_infinity=False))),
                    min_size=1, max_size=30),
       band=st.floats(min_value=0.0, max_value=0.2),
       strong=st.floats(min_value=0.2, max_value=1.0))
def p04_confirm_one_is_identity(raw, band, strong):
    out = M.apply_stability(raw, {"band": band}, strong=strong, confirm=1)

    norm = []
    for d, chg in raw:
        norm.append("flat" if (chg is None or abs(chg) < band) else d)

    want = []
    for j, d in enumerate(norm):
        if j == 0:
            want.append("flat" if d == "na" else d)
        elif d in ("na", "flat"):
            want.append(want[-1])          # 走平只维持，不翻转
        else:
            want.append(d)                 # confirm=1 → 立即生效，不排队

    assert [o[0] for o in out] == want, "输入 %r\n期望 %r\n实际 %r" % (
        norm, want, [o[0] for o in out])


@prop("P04", "confirm=2 时普通穿越必须等两期，强信号当期满效")
@given(seq=st.lists(st.floats(min_value=-1, max_value=1, allow_nan=False,
                              allow_infinity=False), min_size=3, max_size=20))
def p04_confirm_two_still_waits(seq):
    raw = [("up" if v > 0 else "down", v) for v in seq]
    out = M.apply_stability(raw, {"band": 0.0}, strong=5.0, confirm=2)
    # strong=5 时不可能触发强信号，于是「第一次翻转」必须发生在第二期
    dirs = [o[0] for o in out]
    first = next((j for j in range(1, len(dirs)) if dirs[j] != dirs[0]), None)
    assert first is None or first >= 2, "普通穿越在第 %d 期就翻转了" % (first or 0)


# ---------------------------------------------------------------------
# P05 中性带内也要有方向位，且与偏离同号
# ---------------------------------------------------------------------
@prop("P05", "tilt 的符号必须与 DR007 对 OMO 的偏离同号")
@given(k=st.integers(min_value=-40, max_value=40), omo=st.floats(0.5, 3.0))
def p05_tilt_follows_spread(k, omo):
    omo = round(omo, 2)
    cur = omo + k / 100.0
    pts = [("2026-01-%02d" % d, omo) for d in range(1, 31)] + [("2026-02-01", cur)]
    ser = {"dr007": mk(pts, "D"), "omo_r7d": mk([("2026-01-01", omo)], "E")}

    p = M.price_leg(ser)
    assert p["available"] is True
    assert p["spread_bp"] == k, "偏离算错：%r vs %r" % (p["spread_bp"], k)

    # 阈值按口径约定写死（8bp / 15bp），不从被测常量里取
    want_state = "loose" if k <= -8 else ("tight" if k >= 15 else "neutral")
    assert p["state"] == want_state, "k=%d 状态应为 %s，实际 %s" % (k, want_state, p["state"])

    # 关键性质：无论落在哪个状态，方向位都必须有值且与偏离同号
    assert p["tilt"] in ("loose", "tight"), "中性带内丢了方向位：%r" % (p["tilt"],)
    assert p["tilt"] == ("loose" if k <= 0 else "tight"), \
        "k=%d 的 tilt 方向错了：%s" % (k, p["tilt"])


@prop("P05", "价中性不会被卦限当成「紧」")
@given(k=st.integers(min_value=-7, max_value=7))
def p05_neutral_tilt_in_octant(k):
    n = 20
    omo = 1.40
    cur = omo + k / 100.0
    drift = [cur] * n                              # 每月偏离相同，避开「只穿越一次」的确认期
    ser = axes_ser(n=n, dr=drift, omo=omo)
    axes, octant, _, _ = M.build_axes(ser)
    liq = axes["liquidity"]
    assert liq["price"]["state"] == "neutral", "k=%d 应落在中性带内" % k
    # 卦限位还有第二层带宽（流动性轴 0.05pp = 5bp）：偏离不到 5bp 视为噪声，
    # 记 flat 而非紧；超过 5bp 的负偏离才记宽松。关键在于「中性」不再等于「紧」。
    want = 1 if k <= -5 else 0
    assert octant["bits"]["liquidity"] == want, \
        "k=%d 时卦限流动性位=%r，应为 %r" % (k, octant["bits"]["liquidity"], want)


# ---------------------------------------------------------------------
# P27 整数 bp 的边界必须落在确定的一侧
# ---------------------------------------------------------------------
@prop("P27", "阈值边界按取整后的偏离判定，不受浮点误差影响")
@given(omo=st.floats(min_value=0.5, max_value=3.0).map(lambda x: round(x, 2)),
       k=st.sampled_from([-20, -16, -15, -8, -7, 0, 7, 8, 14, 15, 16, 20]))
def p27_boundary_is_deterministic(omo, k):
    cur = round(omo + k / 100.0, 4)
    pts = [("2026-01-%02d" % d, omo) for d in range(1, 31)] + [("2026-02-01", cur)]
    ser = {"dr007": mk(pts, "D"), "omo_r7d": mk([("2026-01-01", omo)], "E")}

    p = M.price_leg(ser)
    assert p["spread_bp"] == k, "偏离被算成 %r，应为 %d" % (p["spread_bp"], k)
    # 阈值按口径约定写死：8bp 中性带下沿、15bp 紧的触发线
    want = "loose" if k <= -8 else ("tight" if k >= 15 else "neutral")
    assert p["state"] == want, \
        "%+.0fbp 应为 %s，实际 %s（阈值比较吃到了浮点误差）" % (k, want, p["state"])


@prop("P27", "同一偏离的不同浮点写法必须得到同一结论")
@given(omo=st.floats(min_value=0.5, max_value=3.0).map(lambda x: round(x, 2)),
       k=st.integers(min_value=-20, max_value=20))
def p27_two_representations_agree(omo, k):
    a = round(omo + k / 100.0, 4)             # 先加再取整
    b = round((omo * 100 + k) / 100.0, 4)     # 先放大再除
    res = []
    for cur in (a, b):
        pts = [("2026-01-%02d" % d, omo) for d in range(1, 31)] + [("2026-02-01", cur)]
        ser = {"dr007": mk(pts, "D"), "omo_r7d": mk([("2026-01-01", omo)], "E")}
        res.append(M.price_leg(ser)["state"])
    assert res[0] == res[1], "同一偏离两种写法判出 %r / %r" % (res[0], res[1])


@prop("P03", "多数决函数本身对所有输入成立（不依赖数据构造）")
@given(v1=st.sampled_from([1, 0, -1, None]),
       v2=st.sampled_from([1, 0, -1, None]),
       v3=st.sampled_from([1, 0, -1, None]))
def p03_verdict_pure(v1, v2, v3):
    bit, d = M.growth_verdict(v1, v2, v3)
    votes = [v for v in (v1, v2, v3) if v is not None]
    up, dn = votes.count(1), votes.count(-1)
    want = "up" if (up >= 2 and up > dn) else ("down" if (dn >= 2 and dn > up) else "flat")
    assert d == want, "%r → %s，应为 %s" % ((v1, v2, v3), d, want)
    assert bit == (1 if d == "up" else 0), "记位与方向不一致：%r/%s" % (bit, d)
    # 单票永远定不了方向
    if len([v for v in votes if v != 0]) <= 1:
        assert d == "flat", "单票 %r 就定了方向" % ((v1, v2, v3),)
