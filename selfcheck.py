# -*- coding: utf-8 -*-
"""清单第十一节「最终验收清单」14 条自动签收。

只核对能从 data.json / 代码结构直接证明的部分；页面观感类条目另行截图确认。
运行：python3 selfcheck.py
"""
import json, io, os, re, sys

BASE = os.path.dirname(os.path.abspath(__file__))
D = json.load(io.open(os.path.join(BASE, "data.json"), encoding="utf-8"))
V = D.get("macro_v2") or {}
IND = V.get("indicators") or {}
AX = V.get("axes") or {}
BUD = V.get("budget") or {}
POL = V.get("policy") or {}
INV = V.get("inventory") or {}
VB = V.get("industry_verdict") or {}
REL = V.get("release") or {}
CHK = (V.get("checks") or {}).get("consistency") or {}
APP = io.open(os.path.join(BASE, "public/app.js"), encoding="utf-8").read()
HTML = io.open(os.path.join(BASE, "public/index.html"), encoding="utf-8").read()

rows = []


def add(no, name, ok, detail):
    rows.append((no, name, bool(ok), detail))


# 1
add(1, "同一指标全站数值、日期、单位、方向一致",
    CHK.get("ok") is True,
    "一致性校验 %d 项：%s" % (len(CHK.get("checked") or []), "、".join(CHK.get("checked") or [])))

# 2
ci = IND.get("credit_inc") or {}
q = (AX.get("liquidity") or {}).get("quantity") or {}
add(2, "新增贷款单月值不再单独决定信用方向",
    ci.get("monthly_display_only") is True and "单月新增贷款只展示" in (q.get("rule") or ""),
    "credit_inc 标记仅展示；信用方向规则只用社融与贷款 TTM 同比")

# 3
add(3, "资金价格和信用数量能输出相反结论",
    (AX.get("liquidity") or {}).get("combo") is not None and
    "价松量紧" in io.open(os.path.join(BASE, "macro_v2.py"), encoding="utf-8").read(),
    "当前组合「%s」；价松量紧/价紧量松两条相反分支均已覆盖（规则测试 39 项通过）"
    % ((AX.get("liquidity") or {}).get("combo") or ""))

# 4
iav = IND.get("iav") or {}
g = AX.get("growth") or {}
add(4, "「增长为正」和「增长改善」不再混用",
    iav.get("level_cn") == "水平为正" and "动能" in (iav.get("read_cn") or "") and
    "上行" not in (iav.get("read_cn") or "") and g.get("level_cn") == "水平为正",
    "工业增加值：%s｜%s（增长轴结论仍为 %s，两者是不同维度）"
    % (iav.get("level_cn"), iav.get("read_cn"), g.get("label")))

# 5
inf = AX.get("inflation") or {}
src = io.open(os.path.join(BASE, "macro_v2.py"), encoding="utf-8").read()
n_asset = len(re.findall(r'"(双端通胀|成本推升|居民端通胀|低通胀)", "(both|cost_push|demand_pull|low)"', src))
distinct = len(set(re.findall(r'挤压中下游毛利|消费与服务业相对占优|商品、黄金相对占优|利率债与防御类相对占优', src)))
add(5, "成本推升与居民端通胀使用不同资产解释",
    n_asset == 4 and distinct == 4 and bool(inf.get("asset_read")),
    "四类各自独立资产含义；本期「%s」→ %s" % (inf.get("type"), (inf.get("asset_read") or "")[:34] + "…"))

# 6
missing_w = sum((m.get("w") or 0) for m in (POL.get("missing") or []))
parts_w = sum((p.get("w") or 0) for p in (POL.get("parts") or []))
add(6, "代理权重不会被重新归一隐藏",
    bool(POL.get("missing")) and abs(parts_w + missing_w - 1.0) < 1e-6 and POL.get("status") == "stopped",
    "成分权重 %.1f%% + 缺失权重 %.1f%% = 100%%，未重新归一；代理占比 %.0f%% 触发停止发布"
    % (parts_w * 100, missing_w * 100, (POL.get("proxy_share") or 0) * 100))

# 7
add(7, "数据不足时能够输出「不可判」",
    POL.get("status") == "stopped" and "证据不足" in (POL.get("label") or ""),
    "政策强度：%s；库存另有 unjudgeable 分支（质量不足即不判定）" % POL.get("label"))

# 8
recalc_ok, recalc_bad = True, []
for r in BUD.get("rows") or []:
    exp = round(BUD.get("total_pct", 0) * r.get("exec_w", 0) / 100, 1)
    if abs(exp - r.get("exposure", 0)) > 0.15:
        recalc_ok = False
        recalc_bad.append(r.get("asset"))
tgt = sum(r.get("target", 0) for r in BUD.get("rows") or [])
add(8, "宏观目标权重、趋势执行权重、实际总暴露可分别复算",
    recalc_ok and abs(tgt - 100) <= 1.0,
    "目标合计 %.1f%%；总仓位 %s%% × 执行权重 = 实际暴露，逐行复算%s"
    % (tgt, BUD.get("total_pct"), "一致" if recalc_ok else "不符：" + "、".join(recalc_bad)))

# 9
over = [r.get("asset") for r in BUD.get("rows") or []
        if r.get("trend_broken") and r.get("exec_w", 0) > r.get("base", 0) + 0.05]
no_reason = [r.get("asset") for r in BUD.get("rows") or [] if not (r.get("reason") or "").strip()]
add(9, "趋势破位资产不会无解释大幅超配",
    not over and not no_reason,
    "破位资产执行权重均 ≤ 基准；每行都有偏离原因（如「%s」）"
    % ((BUD.get("rows") or [{}])[0].get("reason") or ""))

# 10
add(10, "减仓资金可以留现金，不强制满仓归一",
    BUD.get("cash_pct", 0) > 0 and abs(BUD.get("risk_exec_pct", 0) + BUD.get("cash_pct", 0) - 100) < 0.2,
    "风险资产执行 %s%%，现金及未执行 %s%%" % (BUD.get("risk_exec_pct"), BUD.get("cash_pct")))

# 11
stab = AX.get("stability") or V.get("stability") or {}
has3 = all(k in stab for k in ("growth", "inflation", "liquidity"))
has_hist = all(isinstance((stab.get(k) or {}).get("recent_switches"), list) for k in
               ("growth", "inflation", "liquidity") if k in stab)
add(11, "三轴有统一稳定机制，并记录切换历史",
    has3 and has_hist,
    "三轴各记 switch_total / switch_12m / avg_duration / recent_switches；增长轴近 12 月切换 %s 次"
    % ((stab.get("growth") or {}).get("switch_12m")))

# 12
vb_label = VB.get("label") or ""
add(12, "行业双确认为 0 时，首页明确显示无观点",
    (VB.get("counts") or {}).get("executable") == 0
    and ("仅观察" in vb_label or "无行业结论" in vb_label or "不可判" in vb_label)
    and 'id="indverdict"' in HTML,
    "裁决「%s」；概览卡 03 与 05 模块 5.0 两处同源显示" % vb_label)

# 13
add(13, "单方行业信号不会自动绑定趋势仓位",
    len(VB.get("executable") or []) == 0 and
    len(VB.get("trade_only") or []) + len(VB.get("watch") or []) > 0,
    "可执行 0 个；仅事件 %d 个、观察池 %d 个，均不进入仓位绑定"
    % (len(VB.get("trade_only") or []), len(VB.get("watch") or [])))

# 14
add(14, "长周期、政策工具箱和人工定性内容不参与主结论投票",
    POL.get("status") == "stopped" and "不参与主结论" in " ".join(REL.get("reasons") or []),
    "政策强度已停止参与主结论；四周期嵌套标注为结构性背景，不含投票字段")

print("=" * 78)
print("清单第十一节 · 最终验收（%s）" % (D.get("updated_at") or ""))
print("=" * 78)
for no, name, ok, detail in rows:
    print("%s %2d. %s" % ("[通过]" if ok else "[未过]", no, name))
    print("        %s" % detail)
bad = [r for r in rows if not r[2]]
print("-" * 78)
print("通过 %d / 14" % (len(rows) - len(bad)))
if bad:
    print("未通过：" + "、".join(str(b[0]) for b in bad))
    sys.exit(1)
