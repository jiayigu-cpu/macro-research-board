# -*- coding: utf-8 -*-
"""P12 / P13：政策强度的权重口径。

事故的实质是「看不见的缺失」：把缺失成分的权重重分给其他成分，页面看起来
一切正常，其实结论的分母已经换了。所以属性都围绕两个词：不归一、可复算。
"""
import statistics

import macro_v2 as M
from hypothesis import given, strategies as st

from .gen import month_seq, monthly, daily_per_month
from .harness import prop

DESIGN_W = {"社融脉冲": 0.4, "财政力度": 0.3, "货币价格": 0.1}


def policy_ser(n=40, with_sf=True, with_fiscal=True, with_shibor=True):
    months = month_seq(n)
    ser = {"iav": monthly([5.0] * n, months)}
    if with_sf:
        ser["sf_inc"] = monthly([900 + i * 20 + (i % 3) * 5 for i in range(n)], months)
    if with_fiscal:
        ser["fiscal_cum_yoy"] = monthly([5 + (i % 7) * 0.8 for i in range(n)], months)
    if with_shibor:
        ser["shibor_7d"] = daily_per_month([1.9 + (i % 9) * 0.02 for i in range(n)], months)
    return ser


# ---------------------------------------------------------------------
# P12 权重不重新归一，缺口保持为缺口
# ---------------------------------------------------------------------
@prop("P12", "八种可用组合下，成分权重恒等于设计权重")
@given(bits=st.integers(min_value=0, max_value=7))
def p12_weights_never_rescaled(bits):
    ser = policy_ser(with_sf=bool(bits & 1),
                     with_fiscal=bool(bits & 2),
                     with_shibor=bool(bits & 4))
    out = M.build_policy(ser)

    if not out.get("available"):
        assert out["status"] == "stopped"
        assert "证据不足" in out["label"]
        return

    for p in out["parts"]:
        assert p["w"] == DESIGN_W[p["k"]], \
            "成分「%s」权重被改成 %r（设计值 %r）" % (p["k"], p["w"], DESIGN_W[p["k"]])

    avail = round(sum(p["w"] for p in out["parts"]), 3)
    assert out["coverage"] == avail, "覆盖率不等于可用权重之和：%r vs %r" % (out["coverage"], avail)

    miss = round(sum(m["w"] for m in out["missing"]), 3)
    assert out["non_direct_share"] == round(out["proxy_share"] + miss, 3), \
        "非直接占比必须等于代理 + 缺失：%r vs %r + %r" % (
            out["non_direct_share"], out["proxy_share"], miss)

    # 缺口就是缺口：可用权重 + 缺失权重不得超过 1（超了说明把缺失摊给了别人）
    assert avail + miss <= 1.0 + 1e-9, "可用 %.3f + 缺失 %.3f > 1，缺口被摊平了" % (avail, miss)


@prop("P12", "非直接占比超过一半必须停止定量判定")
@given(bits=st.integers(min_value=0, max_value=7))
def p12_stop_threshold(bits):
    ser = policy_ser(with_sf=bool(bits & 1),
                     with_fiscal=bool(bits & 2),
                     with_shibor=bool(bits & 4))
    out = M.build_policy(ser)
    if not out.get("available"):
        return
    # 阈值写死为口径约定的 50%，不从 M.POLICY_STOP 读——否则改坏常量测试会跟着改口
    SPEC_STOP = 0.5
    assert M.POLICY_STOP == SPEC_STOP, "停止发布阈值被改动：%r" % M.POLICY_STOP
    nd = out["non_direct_share"]
    if nd > SPEC_STOP:
        assert out["status"] == "stopped", "非直接占比 %.0f%% 仍在发布" % (nd * 100)
        assert "证据不足" in out["label"]
        assert out.get("degraded_reason"), "停止发布却没说明原因"
    else:
        assert out["status"] != "stopped", "非直接占比 %.0f%% 被误判为证据不足" % (nd * 100)


@prop("P12", "代理成分必须标明代理对象")
@given(bits=st.integers(min_value=0, max_value=7))
def p12_proxy_declared(bits):
    ser = policy_ser(with_sf=bool(bits & 1),
                     with_fiscal=bool(bits & 2),
                     with_shibor=bool(bits & 4))
    out = M.build_policy(ser)
    for p in out.get("parts") or []:
        if p.get("kind") == "proxy":
            assert p.get("proxy_for"), "代理成分「%s」没说代理的是什么" % p["k"]
        else:
            assert p.get("kind") == "direct", "成分「%s」的类型未声明：%r" % (p["k"], p.get("kind"))


# ---------------------------------------------------------------------
# P13 历史曲线不得除以可用权重
# ---------------------------------------------------------------------
def _oracle_history(SER):
    """按规范独立复算：v = Σ z_i·w_i，只用设计权重，不除以可用权重。

    刻意不调用 policy_history——否则就成了「代码跟自己对答案」。
    """
    comps = {}
    ci = M.credit_impulse(SER)
    if ci and len(ci["series"]) >= 24:
        comps["社融脉冲"] = (ci["series"], 0.4)
    fz = M.align_monthly(SER, ["fiscal_cum_yoy"])
    comps["财政力度"] = ({m: v for m, v in zip(fz[0], fz[1]["fiscal_cum_yoy"]) if v is not None}, 0.3)
    sh = M._shibor_monthly(SER)
    if len(sh) >= 15:
        mk = sorted(sh)
        comps["货币价格"] = ({mk[j]: -(sh[mk[j]] - sh[mk[j - 3]]) for j in range(3, len(mk))}, 0.1)

    months = sorted({m for s, _ in comps.values() for m in s})
    wmax = sum(w for _, w in comps.values())
    out = {}
    for j, m in enumerate(months):
        num = den = 0.0
        for s, w in comps.values():
            win = [s[x] for x in months[:j + 1] if x in s][-60:]
            if m not in s or len(win) < 12:
                continue
            mu = sum(win) / len(win)
            sd = statistics.pstdev(win)
            if not sd:
                continue
            num += (s[m] - mu) / sd * w
            den += w
        if den >= 0.6 * wmax:
            out[m] = round(num, 3)
    return out


@prop("P13", "历史值等于按设计权重加权的独立复算值")
@given(bits=st.integers(min_value=0, max_value=7))
def p13_history_matches_oracle(bits):
    ser = policy_ser(with_sf=bool(bits & 1),
                     with_fiscal=bool(bits & 2),
                     with_shibor=bool(bits & 4))
    got = {r["m"]: r["v"] for r in M.policy_history(ser)}
    want = _oracle_history(ser)
    assert set(got) == set(want), "月份集合不一致：多 %r 少 %r" % (
        sorted(set(got) - set(want))[:4], sorted(set(want) - set(got))[:4])
    bad = [(m, got[m], want[m]) for m in want if abs(got[m] - want[m]) > 1e-9]
    assert not bad, "历史值被改写了（疑似又除以可用权重）：%r" % (bad[:4],)


@prop("P13", "历史值不会被「归一化」放大到超出权重和")
@given(bits=st.integers(min_value=0, max_value=7))
def p13_history_not_inflated(bits):
    ser = policy_ser(with_sf=bool(bits & 1),
                     with_fiscal=bool(bits & 2),
                     with_shibor=bool(bits & 4))
    rows = M.policy_history(ser)
    if not rows:
        return
    wmax = sum(DESIGN_W[k] for k in ("社融脉冲", "财政力度", "货币价格")
               if (k == "社融脉冲" and bits & 1) or (k == "财政力度" and bits & 2)
               or (k == "货币价格" and bits & 4))
    # 单个成分的 z 值落在 [-6, 6] 之外时本性质无意义，这里只挡「明显被放大」
    for r in rows:
        assert abs(r["v"]) <= 6.0 * wmax + 1e-9, \
            "%s 的历史值 %.2f 超出权重 %.2f 允许的量级，疑似被重新归一" % (r["m"], r["v"], wmax)
