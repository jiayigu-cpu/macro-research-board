# -*- coding: utf-8 -*-
"""P14 / P15 / P16 / P17：资产四层裁决。

这四条全部围绕一件事：页面上写的话必须能用手边的数字复算出来。
「封顶至基准」这四个字不是文案，是一个可验证的等式。
"""
import macro_v2 as M
from hypothesis import given, strategies as st

from .harness import prop

FAC_IDS = ["growth", "inflation", "rate", "credit", "fx", "liquidity"]


def _factors(scores=None):
    scores = scores or {k: 0.0 for k in FAC_IDS}
    return [{"id": k, "score": scores.get(k, 0.0), "available": True} for k in FAC_IDS]


def _trend(states):
    """states: {资产: 破位项数}；缺省为趋势完好。"""
    rows = []
    for a in M.ASSETS:
        n_bad = states.get(a, 0)
        parts = ["双均线", "MACD", "布林"][:n_bad]
        rows.append({"asset": a, "available": True, "broken_parts": parts})
    return {"rows": rows}


st_scores = st.fixed_dictionaries({k: st.floats(min_value=-3, max_value=3,
                                                allow_nan=False, allow_infinity=False)
                                   for k in FAC_IDS})
st_broken = st.fixed_dictionaries({a: st.integers(min_value=0, max_value=3)
                                   for a in M.ASSETS})
st_tier = st.sampled_from(["full", "half", "empty"])


def _budget(scores, broken, tier):
    pos = {"tier": tier, "label": {"full": "满仓", "half": "半仓", "empty": "空仓"}[tier]}
    return M.build_budget(_factors(scores), _trend(broken), pos)


# ---------------------------------------------------------------------
# P14 偏离原因必须与数值关系相容
# ---------------------------------------------------------------------
@prop("P14", "每行都有偏离原因，且原因与数值关系一致")
@given(scores=st_scores, broken=st_broken, tier=st_tier)
def p14_reason_matches_numbers(scores, broken, tier):
    b = _budget(scores, broken, tier)
    if not b.get("available"):
        return
    for r in b["rows"]:
        why = (r.get("reason") or "").strip()
        assert why, "%s 没有偏离原因" % r["asset"]
        tgt, base, ex = r["target"], r["base"], r["exec_w"]

        if "强破位" in why:
            assert ex <= round(tgt * 0.4, 1) + 1e-9, \
                "%s 声称强破位分步执行，实际 %.1f%% > 目标 40%%（%.1f%%）" % (r["asset"], ex, tgt * 0.4)
            assert ex <= base + 0.05, \
                "%s 强破位后执行 %.1f%% 超过基准 %.1f%%，等于在破位时加仓" % (r["asset"], ex, base)
        elif "封顶至基准" in why:
            assert abs(ex - base) < 0.06, \
                "%s 声称封顶至基准 %.1f%%，实际执行 %.1f%%" % (r["asset"], base, ex)
            assert ex < tgt - 0.05, \
                "%s 目标 %.1f%% 本就不高于基准，不该说「封顶」" % (r["asset"], tgt)
        elif "按目标执行" in why:
            assert abs(ex - tgt) < 0.06, \
                "%s 声称按目标 %.1f%% 执行，实际 %.1f%%" % (r["asset"], tgt, ex)
            assert tgt <= base + 1e-9, \
                "%s 目标 %.1f%% 高于基准 %.1f%%，不该说「目标已低于基准」" % (r["asset"], tgt, base)
        elif "接近" in why:
            assert abs(ex - base) < 0.3 + 1e-9, \
                "%s 声称与基准接近，实际差 %.1fpp" % (r["asset"], abs(ex - base))
        elif "上调" in why:
            assert ex > base, "%s 声称上调，实际 %.1f%% <= 基准 %.1f%%" % (r["asset"], ex, base)
        elif "下调" in why:
            assert ex < base, "%s 声称下调，实际 %.1f%% >= 基准 %.1f%%" % (r["asset"], ex, base)
        else:
            raise AssertionError("%s 的偏离原因无法归类：%s" % (r["asset"], why))


# ---------------------------------------------------------------------
# P15 破位不超配，减仓留现金
# ---------------------------------------------------------------------
@prop("P15", "破位资产执行权重不超过基准")
@given(scores=st_scores, broken=st_broken, tier=st_tier)
def p15_broken_never_overweight(scores, broken, tier):
    b = _budget(scores, broken, tier)
    if not b.get("available"):
        return
    bad = [(r["asset"], r["base"], r["exec_w"]) for r in b["rows"]
           if r.get("trend_broken") and r["exec_w"] > r["base"] + 0.05]
    assert not bad, "破位却超配基准：%r" % (bad,)


@prop("P15", "执行权重合计不超过 100%，风险资产与现金合计为 100%")
@given(scores=st_scores, broken=st_broken, tier=st_tier)
def p15_weights_sum(scores, broken, tier):
    b = _budget(scores, broken, tier)
    if not b.get("available"):
        return
    tot = sum(r["exec_w"] for r in b["rows"])
    assert tot <= 100.5, "执行权重合计 %.1f%%，减仓被重新归一化了" % tot
    assert abs(b["risk_exec_pct"] + b["cash_pct"] - 100) < 0.25, \
        "风险 %.1f%% + 现金 %.1f%% ≠ 100%%" % (b["risk_exec_pct"], b["cash_pct"])


@prop("P15", "实际暴露 = 总仓位 × 执行权重，逐行可复算")
@given(scores=st_scores, broken=st_broken, tier=st_tier)
def p15_exposure_recalc(scores, broken, tier):
    b = _budget(scores, broken, tier)
    if not b.get("available"):
        return
    for r in b["rows"]:
        want = round(b["total_pct"] * r["exec_w"] / 100, 1)
        assert abs(r["exposure"] - want) < 0.06, \
            "%s 暴露 %.1f%% ≠ %s%% × %.1f%% = %.1f%%" % (
                r["asset"], r["exposure"], b["total_pct"], r["exec_w"], want)


# ---------------------------------------------------------------------
# P16 强破位必须分步
# ---------------------------------------------------------------------
@prop("P16", "三项趋势全破时只执行目标权重的四成")
@given(scores=st_scores, tier=st_tier)
def p16_strong_broken_steps(scores, tier):
    b = _budget(scores, {a: 3 for a in M.ASSETS}, tier)
    if not b.get("available"):
        return
    bad = [(r["asset"], r["target"], r["exec_w"]) for r in b["rows"]
           if r["exec_w"] > round(r["target"] * 0.4, 1) + 0.05]
    assert not bad, "强破位仍全额执行：%r" % (bad,)


@prop("P26", "完好、普通破位、强破位三档执行比例单调不增")
@given(scores=st_scores, tier=st_tier)
def p26_tiers_monotone(scores, tier):
    ok = _budget(scores, {a: 0 for a in M.ASSETS}, tier)
    br = _budget(scores, {a: 1 for a in M.ASSETS}, tier)
    st_ = _budget(scores, {a: 3 for a in M.ASSETS}, tier)
    if not ok.get("available"):
        return
    for i, a in enumerate(M.ASSETS):
        e_ok, e_br, e_st = ok["rows"][i]["exec_w"], br["rows"][i]["exec_w"], st_["rows"][i]["exec_w"]
        assert e_ok >= e_br - 1e-9, "%s：完好 %.1f%% < 破位 %.1f%%" % (a, e_ok, e_br)
        assert e_br >= e_st - 1e-9, "%s：破位 %.1f%% < 强破位 %.1f%%" % (a, e_br, e_st)


# ---------------------------------------------------------------------
# P17 目标权重闭合
# ---------------------------------------------------------------------
@prop("P17", "宏观目标权重合计 100%")
@given(scores=st_scores)
def p17_targets_sum_100(scores):
    b = M.build_budget(_factors(scores), _trend({}), {"tier": "half", "label": "半仓"})
    tot = sum(r["target"] for r in b["rows"])
    assert abs(tot - 100) <= 0.5, "目标权重合计 %.2f%%" % tot


@prop("P17", "目标权重恒为正，且因子全为 0 时等于基准")
@given(scores=st_scores)
def p17_targets_positive(scores):
    b = M.build_budget(_factors(scores), _trend({}), {"tier": "full", "label": "满仓"})
    assert all(r["target"] > 0 for r in b["rows"]), \
        "出现零权重，2^score 归一化有问题：%r" % [(r["asset"], r["target"]) for r in b["rows"]]
    zero = M.build_budget(_factors({k: 0.0 for k in FAC_IDS}), _trend({}),
                          {"tier": "full", "label": "满仓"})
    for r in zero["rows"]:
        assert abs(r["target"] - r["base"]) < 0.2, \
            "因子全 0 时 %s 目标 %.1f%% 应等于基准 %s%%" % (r["asset"], r["target"], r["base"])


# ---------------------------------------------------------------------
# P26 强破位同时受两条约束：目标四成、且不超过基准
# ---------------------------------------------------------------------
@prop("P26", "强破位执行权重不得超过基准（穷举极端因子组合）")
def p26_strong_broken_capped_by_base():
    """随机采样容易漏掉「目标远高于基准」的组合，这里直接穷举六个因子的极端取值。"""
    import itertools
    bad = []
    for combo in itertools.product((-3.0, 0.0, 3.0), repeat=len(FAC_IDS)):
        scores = dict(zip(FAC_IDS, combo))
        b = _budget(scores, {a: 3 for a in M.ASSETS}, "half")
        if not b.get("available"):
            continue
        for r in b["rows"]:
            if r["exec_w"] > r["base"] + 0.05:
                bad.append((scores, r["asset"], r["base"], r["exec_w"]))
                break
        if len(bad) >= 3:
            break
    assert not bad, "强破位后执行权重超过基准（等于破位加仓）：%r" % (bad[:3],)


@prop("P26", "原因要说明是哪条约束生效")
@given(scores=st_scores, tier=st_tier)
def p26_reason_names_the_binding_rule(scores, tier):
    b = _budget(scores, {a: 3 for a in M.ASSETS}, tier)
    if not b.get("available"):
        return
    for r in b["rows"]:
        why = r.get("reason") or ""
        assert "强破位" in why, "%s 强破位却没有在原因里说明" % r["asset"]
        if r.get("step_capped"):
            assert "基准" in why, "%s 被基准封顶，原因却写「%s」" % (r["asset"], why)
        else:
            assert "40" in why, "%s 按目标四成执行，原因却写「%s」" % (r["asset"], why)
