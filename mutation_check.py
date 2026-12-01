# -*- coding: utf-8 -*-
"""变异检验：把每个已修 bug 重新注入，确认对应的属性会失败。

属性测试最大的风险是「写了个永远为真的断言」——覆盖率高，但什么都挡不住。
这个脚本的作用是反向证明：把 bug 装回去，测试必须红。

用法：python3 mutation_check.py [P01 P05 ...]
"""
import importlib
import io
import os
import sys
import traceback

BASE = os.path.dirname(os.path.abspath(__file__))
if BASE not in sys.path:
    sys.path.insert(0, BASE)

import guard                                  # noqa: E402
import macro_v2 as M                           # noqa: E402
from tests import harness                      # noqa: E402
from tests.bugs import BUGS                    # noqa: E402
from run_props import MODULES                  # noqa: E402


def load():
    for m in MODULES:
        importlib.import_module(m)


def setattr_patch(obj, name, new):
    old = getattr(obj, name)

    def undo():
        setattr(obj, name, old)
    setattr(obj, name, new)
    return undo


def wrap_patch(obj, name, make_new):
    old = getattr(obj, name)

    def undo():
        setattr(obj, name, old)
    setattr(obj, name, make_new(old))
    return undo


def wrap_rows(post):
    """包一层 build_budget：拿到返回值后按老 bug 的样子改坏它。"""
    def make_new(old):
        def f(factors, trend, position):
            b = old(factors, trend, position)
            try:
                post(b)
            except Exception:
                pass
            return b
        return f
    return make_new


def wrap_verdict(post):
    def make_new(old):
        def f(industry, octant, inv):
            v = old(industry, octant, inv)
            post(v)
            return v
        return f
    return make_new


def wrap_inv(post):
    def make_new(old):
        def f(SER, mm, months):
            r = old(SER, mm, months)
            post(r)
            return r
        return f
    return make_new


def wrap_price(post):
    def make_new(old):
        def f(SER):
            r = old(SER)
            post(r)
            return r
        return f
    return make_new


def old_or_rule(v1, v2, v3):
    """旧规则：均线上行 或 PMI 在荣枯线上方连续两月，二者任一即上行。"""
    if v1 == 1 or v2 == 1:
        return 1, "up"
    return 0, "flat"


MUTATIONS = [
    ("P01", "判定锚点改回月份轴末位", "p01_tail_padding",
     lambda: setattr_patch(M, "tail_idx", lambda real, months, keys: len(months) - 1)),

    ("P02", "均线比较改回「对比 3 期前」", "p02_span_one",
     lambda: wrap_patch(M, "direction",
                        lambda old: (lambda arr, i, n=3, span=3, eps=0.05: old(arr, i, n, 3, eps)))),

    ("P03", "增长轴改回「任一票为真即上行」", "p03_verdict_pure",
     lambda: setattr_patch(M, "growth_verdict", old_or_rule)),

    ("P04", "稳定机制强制 confirm=1（无视排队）", "p04_confirm_two_still_waits",
     lambda: wrap_patch(M, "apply_stability",
                        lambda old: (lambda raw, eps_map, strong=0.35, confirm=2:
                                     old(raw, eps_map, strong=strong, confirm=1)))),

    ("P05", "中性带内丢掉方向位", "p05_tilt_follows_spread",
     lambda: wrap_patch(M, "price_leg", wrap_price(
         lambda r: r.__setitem__("tilt", None) if r.get("state") == "neutral" else None))),

    ("P06", "方向文案改回硬编码「动能改善」", "p06_word_matches_direction",
     lambda: wrap_patch(M, "make_indicator",
                        lambda old: (lambda *a, **k: dict(old(*a, **k),
                                                           read_cn=old(*a, **k).get("read_cn", "") + "，动能改善")))),

    ("P07", "单位后缀无条件加 pp", "p07_no_pp_for_non_percent",
     lambda: wrap_patch(M, "make_indicator",
                        lambda old: (lambda *a, **k: dict(old(*a, **k),
                                                           read_cn=old(*a, **k).get("read_cn", "") + "pp")))),

    ("P08", "所有指标都套「水平为正」", "p08_level_only_for_yoy",
     lambda: setattr_patch(M, "LEVEL_IDS", set(M.INDICATOR_META))),

    ("P09", "两个 ID 共用一个中文名", "p09_names_unique",
     lambda: setattr_patch(M, "INDICATOR_META",
                           dict(M.INDICATOR_META,
                                rb=("工业增加值同比", "元/吨", "上期所", "D", False, None)))),

    ("P10", "价松量紧被平均成「中性量中性」", "p10_combo_injective",
     lambda: setattr_patch(M, "liquidity_combo",
                           lambda p, q: ("价中性量中性", "综合来看中性")
                           if (p, q) == ("loose", "contracting") else _orig_combo(p, q))),

    ("P11", "发布闸门不再提示口径滞后", "p11_release_mentions_stale",
     lambda: wrap_patch(M, "build_release",
                        lambda old: (lambda *a, **k: dict(old(*a, **k),
                                                          reasons=[r for r in old(*a, **k)["reasons"]
                                                                   if "滞后" not in r])))),

    ("P12", "调高停止发布阈值，不再拦证据不足", "p12_stop_threshold",
     lambda: setattr_patch(M, "POLICY_STOP", 0.99)),

    ("P13", "历史曲线被放大（等价于重新归一）", "p13_history_matches_oracle",
     lambda: wrap_patch(M, "policy_history",
                        lambda old: (lambda SER: [dict(r, v=round(r["v"] * 1.15, 3))
                                                  for r in old(SER)]))),

    ("P14", "偏离原因一律写「破位封顶至基准」", "p14_reason_matches_numbers",
     lambda: wrap_patch(M, "build_budget", wrap_rows(
         lambda b: [r.__setitem__("reason", "破位封顶至基准") for r in (b.get("rows") or [])]))),

    ("P15", "减仓后把执行权重重归一化", "p15_weights_sum",
     lambda: wrap_patch(M, "build_budget", wrap_rows(_renormalize))),

    ("P16", "强破位不再分步，直接按目标执行", "p16_strong_broken_steps",
     lambda: wrap_patch(M, "build_budget", wrap_rows(
         lambda b: [r.__setitem__("exec_w", r["target"]) for r in (b.get("rows") or [])
                    if r.get("trend_state") == "强破位"]))),

    ("P17", "目标权重取整后不闭合", "p17_targets_sum_100",
     lambda: wrap_patch(M, "build_budget", wrap_rows(
         lambda b: (b.get("rows") or [{}])[0].__setitem__(
             "target", (b.get("rows") or [{}])[0].get("target", 0) + 0.7)))),

    ("P18", "观察池混入非 dict 条目", "p18_lists_homogeneous",
     lambda: setattr_patch(M, "_brief", lambda it: (it.get("name"), it.get("label")))),

    ("P19", "可执行为 0 时仍标成可执行", "p19_verdict_matches_executable",
     lambda: wrap_patch(M, "build_industry_verdict", wrap_verdict(
         lambda v: v.update(verdict="executable", label="可执行 0 个")
         if not v.get("executable") else None))),

    ("P20", "冲突时不再降级", "p20_forced_conflict",
     lambda: wrap_patch(M, "build_industry_verdict", wrap_verdict(
         lambda v: v.update(conflict=False, conflict_note=""))) ),

    ("P21", "价格驱动的库存不再提示", "p21_price_driven_disclosure",
     lambda: wrap_patch(M, "build_inventory", wrap_inv(
         lambda r: r.__setitem__("note", r.get("note", "").replace("不等同", "等同"))
         if r.get("price_driven") else None))),

    ("P22", "方向待定也照出阶段", "p22_flat_demand_unjudgeable",
     lambda: wrap_patch(M, "build_inventory", wrap_inv(
         lambda r: r.update(available=True, unjudgeable=False, stage="主动补库",
                            stage_id=2, demand="走平", stock="走平", quality="weak",
                            note="按代理估算")
         if not r.get("available") else None))),

    ("P24", "完整性门槛失效（永远接受残缺快照）", "p24_threshold",
     lambda: setattr_patch(guard, "keep_old_snapshot", lambda *a, **k: False)),

    ("P25", "查询窗口拉成三个月", "p25_window_span",
     lambda: setattr_patch(guard, "dr_month_window",
                           lambda y, m: ("%04d-%02d-01" % (y, m),
                                         "%04d-%02d-28" % (y if m < 11 else y + 1, m + 2)))),

    ("P26", "强破位按目标四成执行且不与基准取小", "p26_strong_broken_capped_by_base",
     lambda: wrap_patch(M, "build_budget", wrap_rows(
         lambda b: [r.__setitem__("exec_w", round(r["target"] * 0.4, 1))
                    for r in (b.get("rows") or []) if r.get("trend_state") == "强破位"]))),

    ("P27", "阈值比较吃回原始浮点", "p27_boundary_is_deterministic",
     lambda: setattr_patch(M, "PRICE_TIGHT", 15.0000001)),

    ("P28", "日频指标改回取最新一条（跨月领先）", "p28_daily_leads_monthly_axis",
     lambda: wrap_patch(M, "build_indicators",
                        lambda old: (lambda SER, mm, months, price, qty: _lead_rb(
                            old(SER, mm, months, price, qty), SER)))),
]

_orig_combo = M.liquidity_combo


def _lead_rb(ind, SER):
    """把 rb 卡面值改回「日频最新一条」，模拟跨月领先时的错位。"""
    p = M._pts(SER, "rb")
    if p and ind.get("rb"):
        ind["rb"]["value"] = p[-1][1]
        ind["rb"]["period"] = str(p[-1][0])[:10]
    return ind


def _renormalize(b):
    rows = b.get("rows") or []
    if not rows:
        return
    tot = sum(r.get("exec_w") or 0 for r in rows)
    if tot <= 0:
        return
    for r in rows:
        r["exec_w"] = round((r.get("exec_w") or 0) / tot * 100, 1)


def run(argv):
    load()
    by_name = {c.fn.__name__: c for c in harness.REGISTRY}
    wanted = [a for a in argv if not a.startswith("-")]
    rows = [m for m in MUTATIONS if not wanted or m[0] in wanted]

    print("=" * 96)
    print("变异检验：把 bug 装回去，属性必须变红")
    print("=" * 96)

    caught, missed, errored = [], [], []
    by_bug = harness.by_bug()
    for bug, desc, prop_name, apply in rows:
        # 一个 bug 往往有多条属性，只要有一条变红就算挡住——这才是「这一类 bug」的判据
        props = by_bug.get(bug) or []
        if not props:
            print("%-4s [跳过] %s 没有属性" % (bug, bug))
            errored.append((bug, "属性缺失"))
            continue
        undo = None
        hit = None
        try:
            undo = apply()
            for p in props:
                try:
                    p.fn()
                except Exception as e:
                    hit = (p.fn.__name__, e)
                    break
        except Exception as e:                       # 变异本身出错（签名不匹配等）
            errored.append((bug, "%s: %s" % (type(e).__name__, e)))
            print("%-4s [变异失败] %-28s %s: %s" % (bug, desc, type(e).__name__, str(e)[:70]))
        else:
            if hit:
                caught.append(bug)
                print("%-4s [已捕获] %-28s ← %s（%s）" % (
                    bug, desc, hit[0], type(hit[1]).__name__))
            else:
                missed.append(bug)
                print("%-4s [漏网]   %-28s %d 条属性全部通过，说明它们挡不住这个 bug"
                      % (bug, desc, len(props)))
        finally:
            if undo:
                undo()

    print("-" * 96)
    print("捕获 %d / %d" % (len(caught), len(rows)))
    if missed:
        print("漏网：" + "、".join(missed))
        print("这些属性需要加强，否则等于没测。")
    if errored:
        print("异常：" + "、".join(b for b, _ in errored))
    return 1 if missed or errored else 0


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1:]))
