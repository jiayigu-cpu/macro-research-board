# -*- coding: utf-8 -*-
"""规则级验收：证明清单里的关键能力由规则保证，不是当期数据碰巧满足。

对应《宏观看板逐模块开发修改清单》第十节「第一批 / 第二批」验收重点：
  价松量紧、成本推升、代理过多不可判、无双确认无观点能独立出现；
  三轴稳定机制、破位不超配、强破位分步、减仓留现金。
运行：python3 test_rules.py
"""
import macro_v2 as M

PASS, FAIL = [], []


def ck(name, cond, got=""):
    (PASS if cond else FAIL).append(name)
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else "  ← 实际：" + str(got)))


print("== 1. 流动性价量可以相反，不平均、不抵消 ==")
for p, q, want in [("loose", "contracting", "价松量紧"),
                   ("tight", "expanding", "价紧量松"),
                   ("tight", "contracting", "价紧量紧"),
                   ("loose", "expanding", "价松量松"),
                   ("neutral", "contracting", "价中性量紧")]:
    label, note = M.liquidity_combo(p, q)
    ck(f"{p}+{q} → {want}", label == want, label)
ck("价松量紧的说明不提「政策宽松生效」",
   "宽松已传导" not in M.liquidity_combo("loose", "contracting")[1],
   M.liquidity_combo("loose", "contracting")[1])
ck("缺数据 → 不可判", M.liquidity_combo("na", "contracting")[0] == "不可判")

print("\n== 2. 通胀四分类都能独立成为主标签 ==")
cases = [(("up", "up"), "both"), (("flat", "up"), "cost_push"),
         (("up", "flat"), "demand_pull"), (("flat", "flat"), "low")]
for (cpi_up, ppi_up), want in cases:
    got = M.inflation_type(cpi_up, ppi_up)
    ck(f"CPI={cpi_up} PPI={ppi_up} → {want}", got[1] == want, got)
    ck(f"  {want} 有独立文案", bool(got[0]) and bool(got[2]), got)


print("\n== 3. 三轴稳定机制：缓冲带 / 两期确认 / 强信号立即切换 ==")
# 缓冲带：变化量在带内一律压成 flat，不产生切换
r = M.apply_stability([("up", 0.5), ("down", 0.005), ("down", 0.005)], {"band": 0.02}, strong=0.35, confirm=2)
ck("缓冲带内维持原状态", [x[0] for x in r] == ["up", "up", "up"], [x[0] for x in r])
ck("缓冲带维持被标记", r[1][2] is True, r[1])
# 两期确认：单期普通穿越不切换
r = M.apply_stability([("up", 0.5), ("down", 0.1)], {"band": 0.02}, strong=0.35, confirm=2)
ck("普通穿越单期不切换", r[-1][0] == "up", r[-1])
r = M.apply_stability([("up", 0.5), ("down", 0.1), ("down", 0.1)], {"band": 0.02}, strong=0.35, confirm=2)
ck("普通穿越连续两期才切换", r[-1][0] == "down", r[-1])
# 强信号：单期大幅穿越立即切换并标记
r = M.apply_stability([("up", 0.5), ("down", 0.9)], {"band": 0.02}, strong=0.35, confirm=2)
ck("强信号单期立即切换", r[-1][0] == "down", r[-1])
ck("强信号被标记", r[-1][1] is True, r[-1])

print("\n== 4. 资产四层裁决：破位不超配 / 强破位分步 / 减仓留现金 ==")
fac = [{"id": k, "score": s, "available": True} for k, s in
       [("growth", -0.4), ("inflation", 2.0), ("rate", 1.4), ("credit", -1.7), ("fx", 1.3), ("liquidity", -0.2)]]


def trend_of(state):
    if state == "ok":
        return {"rows": [{"asset": a, "available": True, "broken_parts": []} for a in M.ASSETS]}
    if state == "broken":
        return {"rows": [{"asset": a, "available": True, "broken_parts": ["双均线"]} for a in M.ASSETS]}
    return {"rows": [{"asset": a, "available": True, "broken_parts": ["双均线", "MACD", "布林"]} for a in M.ASSETS]}


b = M.build_budget(fac, trend_of("ok"), {"tier": "half", "label": "半仓"})
ck("趋势正常时执行权重=目标权重", all(r["exec_w"] == r["target"] for r in b["rows"]),
   [(r["asset"], r["target"], r["exec_w"]) for r in b["rows"]])
ck("趋势正常时风险资产全额执行", abs(b["risk_exec_pct"] - 50) < 0.2, b["risk_exec_pct"])

b = M.build_budget(fac, trend_of("broken"), {"tier": "half", "label": "半仓"})
ck("破位资产执行权重 ≤ 基准", all(r["exec_w"] <= r["base"] + 1e-9 for r in b["rows"]),
   [(r["asset"], r["base"], r["exec_w"]) for r in b["rows"]])
ck("破位时没有资产被归一化放大", all(r["exec_w"] <= max(r["base"], r["target"]) + 1e-9 for r in b["rows"]))
ck("减仓部分留作现金，不强制满仓", b["cash_pct"] > 0 and abs(b["risk_exec_pct"] + b["cash_pct"] - 100) < 0.2,
   (b["risk_exec_pct"], b["cash_pct"]))
ck("实际总暴露 = 总仓位 × 执行权重",
   all(abs(r["exposure"] - b["total_pct"] * r["exec_w"] / 100) < 0.06 for r in b["rows"]),
   [(r["asset"], r["exposure"]) for r in b["rows"]])

b = M.build_budget(fac, trend_of("strong"), {"tier": "half", "label": "半仓"})
ck("强破位只执行目标的三到五成",
   all(r["exec_w"] <= round(r["target"] * 0.4, 1) + 1e-9 for r in b["rows"]),
   [(r["asset"], r["target"], r["exec_w"]) for r in b["rows"]])
ck("强破位不超配基准", all(r["exec_w"] <= r["base"] + 1e-9 for r in b["rows"]))
ck("总仓位为空仓时风险资产归零",
   M.build_budget(fac, trend_of("ok"), {"tier": "empty", "label": "空仓"})["risk_exec_pct"] == 0)

print("\n== 5. 行业双引擎：无观点 / 单方不绑定仓位 ==")
oct_ = {"id": 3, "name": "滞胀", "headline": "增长下行 · 双端通胀 · 价中性"}
inv_ = {"stage": "主动补库", "quality": "weak"}
ind_none = {"available": True, "items": [
    {"name": "钢铁", "label": "弱势整理", "heat_pct": 0.3, "events": []},
    {"name": "煤炭", "label": "弱势整理", "heat_pct": 0.4, "events": []}]}
v = M.build_industry_verdict(ind_none, oct_, inv_)
ck("双确认为 0 时输出无观点", v["counts"]["executable"] == 0 and v["verdict"] != "executable", v["verdict"])
ck("无观点有明确文案", bool(v.get("label")), v.get("label"))
ck("单方信号不进入可执行清单", len(v["executable"]) == 0)

ind_evt = {"available": True, "items": [
    {"name": "钢铁", "label": "趋势跟踪", "heat_pct": 0.3, "events": [{"name": "上破 60 日均值", "effective": True, "ir": 0.9, "n": 12}]}]}
v = M.build_industry_verdict(ind_evt, oct_, inv_)
ck("仅事件触发不称宏观趋势（归入 trade_only）",
   len(v["executable"]) == 0, (v["counts"], v.get("label")))

ind_hot = {"available": True, "items": [
    {"name": "钢铁", "label": "高拥挤筑顶", "heat_pct": 0.95, "events": [{"name": "上破 60 日均值", "effective": True, "ir": 0.9, "n": 12}]}]}
v = M.build_industry_verdict(ind_hot, oct_, inv_)
ck("高拥挤只降级、不加强买入", len(v["executable"]) == 0 or
   all(x["name"] not in [c["name"] for c in v["crowded"]] for x in v["executable"]),
   (v["counts"], v["verdict"]))

print("\n== 6. 唯一指标字典：方向一律由 ma3_change 生成 ==")
i1 = M.make_indicator("iav", value=4.8, period="2026-10", ma3=5.17, ma3_change=0.10, eps=0.05)
i2 = M.make_indicator("iav", value=4.8, period="2026-10", ma3=5.17, ma3_change=-0.10, eps=0.05)
ck("MA3 上行 → improving", i1["direction"] == "improving", i1["direction"])
ck("MA3 下行 → weakening", i2["direction"] == "weakening", i2["direction"])
ck("水平为正与动能为负可同时存在且不混写",
   i2["level"] == "positive" and "动能走弱" in i2["read_cn"], (i2["level"], i2["read_cn"]))
ck("同比为正不写成上行", "上行" not in i2["read_cn"], i2["read_cn"])

print("\n" + "=" * 56)
print(f"通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
if FAIL:
    print("失败清单：")
    for f in FAIL:
        print("  -", f)
    raise SystemExit(1)
print("全部通过")
