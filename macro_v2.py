# -*- coding: utf-8 -*-
"""宏观量化看板 v2 · 计算层

输入：fetch_data.py 产出的 series 字典（及可选的行业计算结果）
输出：data.json 的 macro_v2 字段，供前端三张结论卡与五个模块共用一套结果。

设计原则
1. 只算一次、多处引用：三轴、卦限、库存阶段、仓位、政策强度、六因子、风格分，
   全部在这里落成一份结构，前端不再二次推导。
2. 缺数据不猜数：任何一项输入缺失，输出 available=False + 原因，前端显示「数据更新中」。
   允许降级代理，但必须在 note 里写明代理口径。
3. 可独立运行：`python3 macro_v2.py` 直接在 data.json 上重算 macro_v2，便于本地预览。

依赖：仅标准库。运行环境不需要 numpy / pandas。
"""
from __future__ import annotations

import json
import math
import os
import statistics
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "data.json")

EPS = 0.02          # 方向判定死区（百分点）
MONTHS_TRAIL = 12   # 卦限轨迹保留月数


# =====================================================================
# 基础工具
# =====================================================================
def _pts(SER, key):
    return (SER.get(key) or {}).get("points") or []


def _map(SER, key, monthly=False):
    out = {}
    for lab, v in _pts(SER, key):
        try:
            fv = float(v)
        except Exception:
            continue
        k = str(lab)[:7] if monthly else str(lab)
        out[k] = fv
    return out


def align_monthly(SER, keys):
    """把多条月频序列对齐到同一组月份，缺失按前值结转（发布节奏不同导致的空洞不算变化）。

    注意：结转会产生「尾部伪观测」——某月只有 PMI 已发布，工业增加值/PPI 被前值填满，
    此时 months 末位领先于真实发布进度。方向类判定必须用 tail_idx() 取共同真实末位，
    否则重复值会把 3 月均线拉平，误判为「走平」。
    """
    maps = {k: _map(SER, k, True) for k in keys}
    months = sorted({m for k in keys for m in maps[k]})
    out = {}
    for k in keys:
        arr, last = [], None
        for mo in months:
            if mo in maps[k]:
                last = maps[k][mo]
            arr.append(last)
        out[k] = arr
    return months, out


def real_tail(SER, keys):
    """各序列最后一个真实观测月份（前值结转不算）。"""
    out = {}
    for k in keys:
        ms = sorted(_map(SER, k, True).keys())
        if ms:
            out[k] = ms[-1]
    return out


def tail_idx(real, months, keys):
    """months 中这些序列都已有真实观测的最后一个索引。"""
    idx = len(months) - 1
    for k in keys:
        mo = real.get(k)
        if mo in months:
            idx = min(idx, months.index(mo))
    return idx


def ma_at(arr, i, n):
    """arr[i] 结尾的 n 期简单均值；不足 n 期或有缺口时返回 None。"""
    if i - n + 1 < 0:
        return None
    seg = arr[i - n + 1:i + 1]
    if any(v is None for v in seg):
        return None
    return sum(seg) / n


def direction(arr, i, n=3, span=3, eps=EPS):
    """n 期均线相对 span 期前的变化方向。"""
    a, b = ma_at(arr, i, n), ma_at(arr, i - span, n)
    if a is None or b is None:
        return "na", None
    d = a - b
    if abs(d) < eps:
        return "flat", d
    return ("up" if d > 0 else "down"), d


def zscore(vals, win=None):
    v = vals[-1] if vals else None
    s = [x for x in (vals[-win:] if win else vals) if x is not None]
    if len(s) < 12 or v is None:
        return None
    mu = sum(s) / len(s)
    sd = statistics.pstdev(s)
    if not sd:
        return None
    return (v - mu) / sd


def pctile(vals, v, win=None):
    s = [x for x in (vals[-win:] if win else vals) if x is not None]
    if len(s) < 20 or v is None:
        return None
    return round(sum(1 for x in s if x <= v) / len(s), 4)


def dirstr(d):
    return {"up": "上行", "down": "下行", "flat": "走平", "na": "待定"}[d]


def rnd(v, nd=1):
    return None if v is None else round(v, nd)


def rng(arr, n):
    """取序列最后 n 个非空值（保持顺序）。"""
    out = [v for v in arr if v is not None]
    return out[-n:]


# =====================================================================
# 0.1 唯一指标字典
#     每个指标只有一个全局 ID，所有卡片通过 ID 取值，禁止各自复制数值。
#     方向分两个维度，不得混用：
#       level（水平）：原始读数本身为正 / 为负 / 持平
#       trend（动能）：MA3 较上月上升 / 下降 / 持平
#     页面上的「上行 / 下行」只能来自 trend，「同比为正」不得写成「上行」。
# =====================================================================
ENUM_TREND = ("improving", "weakening", "flat", "na")
ENUM_LEVEL = ("positive", "negative", "zero", "na")

TREND_CN = {"improving": "动能改善", "weakening": "动能走弱", "flat": "动能持平", "na": "待定"}
TREND_SHORT = {"improving": "上行", "weakening": "下行", "flat": "走平", "na": "待定"}
LEVEL_CN = {"positive": "水平为正", "negative": "水平为负", "zero": "水平持平", "na": "待定"}
# 「水平为正/为负」只对同比类指标有意义。利率、指数、成交额、库存之类的水平无正负语义，
# 没有 MA3 变化时 read_cn 留空，不要硬套「水平为正」。
LEVEL_IDS = {"iav", "iav_cum", "cpi", "ppi", "m1", "m2", "scissors",
             "credit_cum_yoy", "loan_ttm_yoy", "fiscal_cum_yoy", "erp",
             "surplus_m1ppi", "surplus_m2gdp", "omo_net", "omo_net20"}

# id: (名称, 单位, 来源, 频率, 是否代理, 代理对象)
INDICATOR_META = {
    "iav": ("工业增加值同比", "%", "国家统计局", "M", False, None),
    "iav_cum": ("工业增加值累计同比", "%", "国家统计局", "M", False, None),
    "pmi": ("制造业 PMI", "", "国家统计局", "M", False, None),
    "pmi_non": ("非制造业 PMI", "", "国家统计局", "M", False, None),
    "rb": ("螺纹钢主力连续", "元/吨", "上海期货交易所", "D", False, None),
    "rb_ma60": ("螺纹钢 60 日均线", "元/吨", "上海期货交易所", "D", False, None),
    "cpi": ("CPI 同比", "%", "国家统计局", "M", False, None),
    "ppi": ("PPI 同比", "%", "国家统计局", "M", False, None),
    "m1": ("M1 同比", "%", "中国人民银行", "M", False, None),
    "m2": ("M2 同比", "%", "中国人民银行", "M", False, None),
    "scissors": ("M1−M2 剪刀差", "pct", "中国人民银行", "M", False, None),
    "dr007": ("DR007", "%", "中国货币网", "D", False, None),
    "fr007": ("FR007", "%", "中国货币网", "D", False, None),
    "dr001": ("DR001", "%", "中国货币网", "D", False, None),
    "omo_r7d": ("7 天逆回购操作利率", "%", "中国人民银行", "E", False, None),
    "shibor_on": ("SHIBOR 隔夜", "%", "中国货币网", "D", False, None),
    "shibor_7d": ("SHIBOR 7 天", "%", "中国货币网", "D", False, None),
    "credit_inc": ("人民币贷款增量", "亿元", "中国人民银行", "M", False, None),
    "credit_cum_yoy": ("人民币贷款累计同比", "%", "中国人民银行", "M", False, None),
    "loan_ttm_yoy": ("人民币贷款 TTM 同比", "%", "中国人民银行", "M", False, None),
    "sf_inc": ("社融增量", "亿元", "中国人民银行", "M", False, None),
    "fiscal_cum_yoy": ("财政收入累计同比", "%", "财政部", "M", True, "财政支出强度"),
    "y10": ("10Y 国债收益率", "%", "中央结算公司", "D", False, None),
    "usdcny": ("USD/CNY", "", "中国外汇交易中心", "D", False, None),
    "fxres": ("外汇储备", "亿美元", "国家外汇管理局", "M", False, None),
    "hs300": ("沪深 300", "", "中证指数", "D", False, None),
    "amount": ("两市成交额", "亿元", "沪深交易所", "D", False, None),
    "erp": ("股权风险溢价 ERP", "%", "合成", "M", False, None),
    "omo_net": ("公开市场净投放", "亿元", "中国人民银行", "D", False, None),
    "omo_net20": ("公开市场净投放 20 日累计", "亿元", "中国人民银行", "D", False, None),
}


def _meta(iid):
    return INDICATOR_META.get(iid, (iid, "", "", "", False, None))


def trend_of(chg, eps):
    """由 MA3 环比变化判定动能方向。eps 为该指标的中性缓冲带。"""
    if chg is None:
        return "na"
    if chg > eps:
        return "improving"
    if chg < -eps:
        return "weakening"
    return "flat"


def level_of(v, eps=0.0):
    if v is None:
        return "na"
    if v > eps:
        return "positive"
    if v < -eps:
        return "negative"
    return "zero"


def make_indicator(iid, value=None, period=None, ma3=None, ma3_change=None,
                   eps=None, is_proxy=None, proxy_for=None, quality="normal",
                   extra=None, note=None):
    """按统一字段产出一个指标条目。方向一律由 ma3_change 生成，不手写。"""
    name, unit, src, freq, d_proxy, d_proxy_for = _meta(iid)
    trend = trend_of(ma3_change, eps if eps is not None else EPS)
    out = {
        "indicator_id": iid, "name": name, "value": rnd(value, 2) if value is not None else None,
        "unit": unit, "period": period, "source": src, "frequency": freq,
        "ma3": rnd(ma3, 2) if ma3 is not None else None,
        "ma3_change": rnd(ma3_change, 2) if ma3_change is not None else None,
        "direction": trend,
        "direction_cn": TREND_SHORT[trend],
        "level": level_of(value),
        "level_cn": LEVEL_CN[level_of(value)],
        "is_proxy": d_proxy if is_proxy is None else is_proxy,
        "proxy_for": d_proxy_for if proxy_for is None else proxy_for,
        "quality_status": quality,
    }
    if note:
        out["note"] = note
    # 方向描述统一由 ma3_change 生成：页面直接引用 read_cn，各卡片不再手写「上行/回落」，
    # 避免同一指标在一处写「动能改善」、另一处写「环比回落」。
    if ma3_change is not None:
        mc = rnd(ma3_change, 2)
        head = (f"MA3 {rnd(ma3, 2)}，" if ma3 is not None else "")
        tail = {"improving": "动能改善", "weakening": "动能走弱"}.get(trend, "动能基本持平")
        # pp 只用于百分比指标；PMI 用「点」；外汇储备、成交额这类规模指标的差分不加单位
        suf = "pp" if unit == "%" else ("点" if iid in ("pmi", "pmi_non") else "")
        out["read_cn"] = f"{head}较上月 {mc:+.2f}{suf}，{tail}"
    else:
        out["read_cn"] = ({"positive": "水平为正", "negative": "水平为负",
                           "zero": "水平为零"}.get(out["level"], "待定")
                          if iid in LEVEL_IDS else "")
    if extra:
        out.update(extra)
    return out


def apply_stability(raw, eps_map, strong=0.35, confirm=2):
    """三轴统一稳定机制。

    raw: [(方向, 变化量)] 按时间正序，方向取值 up/down/flat/na
    规则（与清单 5.2 一致）：
      1. 变化量落在中性缓冲带内 → 维持原状态（不产生切换）
      2. 普通穿越需连续 confirm 期确认
      3. 单期大幅穿越（|变化量| ≥ strong）立即切换，标 strong_signal
    返回 [(稳定后方向, 是否强信号, 是否由缓冲带维持)]
    """
    out, state, pending = [], None, 0
    for d, chg in raw:
        kept = False
        if chg is None or abs(chg) < eps_map["band"]:
            d = "flat"
        if state is None:
            state = "flat" if d == "na" else d
            out.append((state, False, False))
            continue
        if d in ("na", "flat"):
            out.append((state, False, True))
            continue
        if d == state:
            pending = 0
            out.append((state, False, False))
            continue
        if chg is not None and abs(chg) >= strong:
            state, pending, kept = d, 0, False
            out.append((state, True, False))
            continue
        pending += 1
        if pending >= confirm:
            state, pending = d, 0
            out.append((state, False, False))
        else:
            out.append((state, False, True))
    return out


# =====================================================================
# 0. 静态定义：8 卦限（与前端 config.js 同源，前端以 config 为准）
# =====================================================================
OCTANTS = {
    1: {"name": "衰退", "meaning": "通缩压力，防御优先",
        "assets": "债券 > 股票；红利、公用事业", "tone": "neg"},
    2: {"name": "政策驱动行情", "meaning": "基本面没动、水多，估值行情",
        "assets": "大金融 + 主题 TMT；交易性思路", "tone": "mid"},
    3: {"name": "滞胀", "meaning": "最差组合，系统性降仓",
        "assets": "现金、黄金；系统性降仓", "tone": "neg"},
    4: {"name": "滞胀·救市", "meaning": "类滞胀中政策被迫宽松",
        "assets": "黄金 > 商品 > 股票；公用事业", "tone": "mid"},
    5: {"name": "复苏确认·收敛", "meaning": "基本面好但政策边际收敛，赚盈利的钱",
        "assets": "中游制造 / TMT 成长、选股重于仓位", "tone": "pos"},
    6: {"name": "复苏初期", "meaning": "盈利起、物价低、钱多，权益最优环境",
        "assets": "股票 > 债券；上游资源 + 中游制造", "tone": "pos"},
    7: {"name": "过热收紧", "meaning": "政策压制估值",
        "assets": "商品强、债券弱、权益结构性", "tone": "mid"},
    8: {"name": "过热·惯性宽松", "meaning": "量价齐升，防通胀抬头",
        "assets": "商品 > 股票；周期品", "tone": "neg"},
}

KITCHIN = {
    ("up", "up"): ("主动补库", 2),
    ("up", "down"): ("被动去库", 1),
    ("down", "down"): ("主动去库", 4),
    ("down", "up"): ("被动补库", 3),
}


# =====================================================================
# 1. 三轴 + 卦限
# =====================================================================
# =====================================================================
# 1. 流动性拆两段：资金价格 / 信用数量
#    清单要求两者分开展示，允许相反结论，不相互抵消
# =====================================================================
PRICE_BAND = 8      # DR007 相对 OMO 的偏离中性带（bp）
PRICE_TIGHT = 15    # 偏离超过该值直接判紧（bp）


def omo_rate(SER):
    """7 天逆回购操作利率：取最近一次真实操作，不按日历结转。"""
    for lab, v in reversed(_pts(SER, "omo_r7d")):
        try:
            return float(v), str(lab)
        except (TypeError, ValueError):
            continue
    return None, None


def price_leg(SER):
    """资金价格：DR007 相对 7 天 OMO 的偏离 + DR007 20 日均值变化。

    DR007 来自中国货币网回购定盘利率（FDR007）。缺失时回落 SHIBOR 7 天并标代理。
    """
    dr = _map(SER, "dr007")
    proxy, proxy_for, dsrc = False, None, "中国货币网 DR007"
    if not dr:
        dr = _map(SER, "shibor_7d")
        proxy, proxy_for, dsrc = True, "DR007", "SHIBOR 7 天（代 DR007）"
    if not dr:
        return {"available": False, "note": "资金价格序列缺失", "state": "na"}
    ks = sorted(dr)
    cur, last = dr[ks[-1]], ks[-1]
    ma20 = sum(dr[k] for k in ks[-20:]) / min(20, len(ks))
    prev20 = sum(dr[k] for k in ks[-40:-20]) / 20 if len(ks) >= 40 else None
    chg20 = None if prev20 is None else ma20 - prev20
    omo, omo_d = omo_rate(SER)
    # 先取整到 0.1bp 再比阈值：1.55−1.40 在二进制里是 0.15000000000000013，
    # 直接乘 100 会得到 14.999999999999991，把「刚好 15bp」判成中性。
    spread_bp = None if omo is None else round((cur - omo) * 100, 1)

    if spread_bp is None:
        state = "na"
    elif spread_bp <= -PRICE_BAND and (chg20 is None or chg20 <= 0.02):
        state = "loose"
    elif spread_bp >= PRICE_TIGHT or (chg20 is not None and chg20 >= 0.10):
        state = "tight"
    else:
        state = "neutral"

    label = {"loose": "价松", "tight": "价紧", "neutral": "价中性", "na": "价不可判"}[state]
    # 中性带内仍需给出一个方向位：按偏离符号定倾向，展示为「价中性（偏紧）」
    tilt = {"loose": "loose", "tight": "tight"}.get(state)
    if state == "neutral" and spread_bp is not None:
        tilt = "loose" if spread_bp <= 0 else "tight"
        label = "价中性（偏" + ("松" if tilt == "loose" else "紧") + "）"
    parts = []
    if spread_bp is not None:
        parts.append(f"DR007 {cur:.2f}% 对 7 天 OMO {omo:.2f}%，偏离 {spread_bp:+.0f}bp")
    else:
        parts.append(f"DR007 {cur:.2f}%（OMO 利率缺数据，无法算偏离）")
    parts.append(f"20 日均值 {ma20:.2f}%"
                 + (f"，较前 20 日 {chg20:+.3f}pp" if chg20 is not None else "，变化待积累"))
    if proxy:
        parts.append("以 SHIBOR 7 天代理 DR007")
    return {
        "available": True, "state": state, "label": label, "tilt": tilt, "asof": last,
        "value": rnd(cur, 3), "ma20": rnd(ma20, 3),
        "ma20_change": None if chg20 is None else round(chg20, 3),
        "omo": rnd(omo, 2), "omo_asof": omo_d,
        "spread_bp": None if spread_bp is None else round(spread_bp, 0),
        "note": "；".join(parts),
        "rule": "DR007 低于 7 天 OMO 8bp 以上且 20 日均值不升 → 价松；"
                "高于 15bp 或 20 日均值抬升 10bp 以上 → 价紧；其余记中性",
        "is_proxy": proxy, "proxy_for": proxy_for, "src": dsrc,
        "series": "dr007" if not proxy else "shibor_7d",
    }


CREDIT_BAND = 0.2   # 同比变化的中性带（pp）


def quantity_leg(SER):
    """信用数量：社融存量同比（TTM 同比代理）与人民币贷款 TTM 同比。

    单月新增贷款只展示，不投票——单月波动大且季节性重。
    """
    sf = _ttm_yoy(_map(SER, "sf_inc", True))
    ln = _ttm_yoy(_map(SER, "credit_inc", True))
    sc = _map(SER, "scissors", True)

    def chg3(m):
        ks = sorted(m)
        if len(ks) < 4:
            return None, None, None
        return m[ks[-1]], m[ks[-1]] - m[ks[-4]], ks[-1]

    sf_v, sf_c, sf_d = chg3(sf)
    ln_v, ln_c, ln_d = chg3(ln)
    votes = []
    for c in (sf_c, ln_c):
        if c is None:
            continue
        votes.append(1 if c > CREDIT_BAND else (-1 if c < -CREDIT_BAND else 0))
    if not votes:
        return {"available": False, "state": "na", "label": "信用不可判",
                "note": "社融与贷款同比均缺数据"}

    n_up, n_dn = votes.count(1), votes.count(-1)
    if n_up >= 1 and n_dn == 0 and n_up >= len(votes) - 1:
        state = "expanding"
    elif n_dn >= 1 and n_up == 0 and n_dn >= len(votes) - 1:
        state = "contracting"
    else:
        state = "neutral"
    label = {"expanding": "信用扩张", "contracting": "信用收缩", "neutral": "信用中性"}[state]

    parts = []
    if sf_v is not None:
        parts.append(f"社融存量同比 {sf_v:+.1f}%（{sf_d}，3 个月变化 {sf_c:+.1f}pp）")
    if ln_v is not None:
        parts.append(f"人民币贷款 TTM 同比 {ln_v:+.1f}%（{ln_d}，3 个月变化 {ln_c:+.1f}pp）")
    # 社融接口常滞后，滞后超过 3 个月即标 stale，不参与强结论
    stale = False
    if sf_d:
        ref = sorted(sc)[-1] if sc else ln_d
        if ref and (int(ref[:4]) * 12 + int(ref[5:7])) - (int(sf_d[:4]) * 12 + int(sf_d[5:7])) > 3:
            stale = True
            parts.append(f"社融口径滞后于 {ref}，以贷款同比为主")
    return {
        "available": True, "state": state, "label": label,
        "sf_yoy": rnd(sf_v, 1), "sf_change": rnd(sf_c, 2), "sf_asof": sf_d,
        "loan_yoy": rnd(ln_v, 1), "loan_change": rnd(ln_c, 2), "loan_asof": ln_d,
        "note": "；".join(parts),
        "rule": "社融存量同比与贷款 TTM 同比的 3 个月变化同向超过 0.2pp 才定方向；"
                "单月新增贷款只展示、不投票",
        "is_proxy": True, "proxy_for": "社融存量同比（以增量 TTM 同比代替）",
        "stale": stale,
    }


def inflation_type(cdir, pdir):
    """通胀来源四分类：CPI 与 PPI 各自方向组合，不合并成笼统的「通胀上行」。

    返回 (中文标签, type_id, 引导句, 资产含义)。四类必须给出不同的资产解释——
    成本推升压制中下游毛利，居民端通胀才对应消费与政策收紧，二者不可混用同一套说法。
    """
    if cdir == "up" and pdir == "up":
        return ("双端通胀", "both", "CPI 与 PPI 同步上行",
                "上游与终端价格同涨：压制估值与消费，商品、黄金相对占优，不利长久期成长")
    if pdir == "up":
        return ("成本推升", "cost_push", "PPI 上行为主，CPI 仍偏弱；上游价格与居民端通胀不可混用",
                "涨价集中在工业品：挤压中下游毛利，资源与上游相对占优；不等于全面通胀，不据此做消费复苏交易")
    if cdir == "up":
        return ("居民端通胀", "demand_pull", "CPI 上行为主，PPI 仍偏弱",
                "涨价来自终端需求：消费与服务业相对占优，但需防政策收紧对成长估值的压制")
    return ("低通胀", "low", "CPI 与 PPI 均未上行",
            "两端价格均弱：需求不足，利率债与防御类相对占优，周期品缺乏价格弹性")


def liquidity_combo(p_state, q_state):
    """价与量的组合：允许相反，不做平均、不互相抵消。"""
    tbl = {
        ("loose", "expanding"): ("价松量松", "资金便宜且信用在扩张，宽松已传导"),
        ("loose", "contracting"): ("价松量紧", "资金便宜，信用需求或传导仍弱"),
        ("loose", "neutral"): ("价松量中性", "资金便宜，信用未见明显方向"),
        ("tight", "expanding"): ("价紧量松", "资金偏贵但信用仍在扩张，紧的是价格不是数量"),
        ("tight", "contracting"): ("价紧量紧", "资金贵且信用收缩，双紧"),
        ("tight", "neutral"): ("价紧量中性", "资金偏贵，信用未跟随"),
        ("neutral", "expanding"): ("价中性量松", "资金平稳，信用在扩张"),
        ("neutral", "contracting"): ("价中性量紧", "资金平稳，信用收缩"),
        ("neutral", "neutral"): ("价中性量中性", "资金与信用均无明确方向"),
    }
    k = (p_state, q_state)
    if k in tbl:
        return tbl[k][0], tbl[k][1]
    if p_state == "na" or q_state == "na":
        return "不可判", "资金价格或信用数量缺少可用数据，本期不对流动性下组合结论"
    return "不可判", "组合规则未覆盖该取值"


def growth_verdict(v1, v2, v3):
    """增长三票多数决，独立成函数便于逐条验证。

    三票：① 工业增加值 MA3 环比 ② PMI 连续两月同处荣枯线一侧 ③ 螺纹钢对 60 日线。
    None 表示该票缺数据，不参与计票但也不等于中性。
    同向 ≥2 票才定方向，否则走平（记 0，与下行同侧）。
    """
    votes = [v for v in (v1, v2, v3) if v is not None]
    n_up, n_dn = votes.count(1), votes.count(-1)
    if n_up >= 2 and n_up > n_dn:
        return 1, "up"
    if n_dn >= 2 and n_dn > n_up:
        return 0, "down"
    return 0, "flat"


def build_axes(SER):
    keys = ["iav", "pmi", "cpi", "ppi", "scissors", "surplus_m1ppi", "m1", "m2"]
    months, M = align_monthly(SER, keys)
    if len(months) < 12:
        return None, None, None
    i = len(months) - 1
    # 各轴按自己的真实发布进度判定：PMI 每月末先出，工业增加值/CPI/PPI 要等到次月中旬，
    # 不做 clamp 时尾部结转值会让均线方向钝化，三轴与卦限会提前一个月误跳。
    real = real_tail(SER, keys)
    ridx = {k: (months.index(mo) if mo in months else len(months) - 1) for k, mo in real.items()}

    def cj(j, *ks):
        return min([j] + [ridx[k] for k in ks if k in ridx])

    comp = [None if (c is None or p is None) else 0.4 * c + 0.6 * p
            for c, p in zip(M["cpi"], M["ppi"])]
    M["infl_comp"] = comp
    surplus_med = statistics.median([v for v in M["surplus_m1ppi"] if v is not None])

    # 螺纹钢：每月最后一个交易日的收盘与 60 日均线（增长三票里的高频票）
    rb_close = {str(p[0])[:7]: p[1] for p in _pts(SER, "rb")}
    rb_ma60 = {str(p[0])[:7]: p[1] for p in _pts(SER, "rb_ma60")}

    def growth_vote(j):
        """增长三票多数决。

        ① 工业增加值同比 3 月均线「环比」方向（本期 ma3 vs 上期 ma3，盯拐点、不盯半年趋势）
        ② PMI 连续两个月在荣枯线同侧
        ③ 螺纹钢主力对 60 日均线（高频领先，月度取当月最后一个交易日）
        同向 ≥2 票定方向；否则判走平（记 0，与下行同侧），并在 note 里写明分歧。
        """
        d1, dd1 = direction(M["iav"], cj(j, "iav"), 3, 1, 0.05)
        v1 = 1 if d1 == "up" else (-1 if d1 == "down" else 0)
        jp = cj(j, "pmi")
        pn = M["pmi"][jp]
        pp = M["pmi"][jp - 1] if jp >= 1 else None
        if pn is None or pp is None:
            v2 = None
        elif pn > 50 and pp > 50:
            v2 = 1
        elif pn < 50 and pp < 50:
            v2 = -1
        else:
            v2 = 0
        mo = months[j]
        rc, rm = rb_close.get(mo), rb_ma60.get(mo)
        v3 = None if (rc is None or rm is None) else (1 if rc > rm else -1)
        votes = [v for v in (v1, v2, v3) if v is not None]
        n_up, n_dn = votes.count(1), votes.count(-1)
        z = {"iav": v1, "pmi": v2, "rb": v3, "n_up": n_up, "n_dn": n_dn,
             "iav_dir": d1, "iav_delta": dd1, "pmi_now": pn, "pmi_prev": pp,
             "rb_price": rc, "rb_ma60": rm}
        bit, gdir = growth_verdict(v1, v2, v3)
        return bit, gdir, z

    # ---- 资金价格月度化：每月最后一个交易日的 DR007 对 7 天 OMO 偏离 ----
    drd = _map(SER, "dr007") or _map(SER, "shibor_7d")
    omo_now, omo_d = omo_rate(SER)
    dr_m = {}
    for k in sorted(drd):
        dr_m.setdefault(k[:7], []).append(drd[k])

    def price_state_at(mo):
        vs = dr_m.get(mo)
        if not vs or omo_now is None:
            return "na", None
        # 与 price_leg 同一口径：先取整到 0.1bp，否则边界值会因浮点误差忽紧忽中
        spread = round((vs[-1] - omo_now) * 100, 1)
        st = ("loose" if spread <= -PRICE_BAND
              else "tight" if spread >= PRICE_TIGHT else "neutral")
        # 中性带内按偏离符号给方向位，否则卦限的流动性位会因「中性」恒为紧
        tilt = st if st != "neutral" else ("loose" if spread <= 0 else "tight")
        return tilt, spread / 100

    # ---- 三轴原始方向 → 统一稳定机制（缓冲带 + 两期确认 + 强信号立即切换）----
    def raw_at(j):
        _g, gdir, gv = growth_vote(j)
        idir, idelta = direction(M["infl_comp"], cj(j, "cpi", "ppi"), 3, 3, 0.05)
        pst, pdelta = price_state_at(months[j])
        return {"g": gdir, "g_delta": gv.get("iav_delta"), "g_votes": gv,
                "i": idir, "i_delta": idelta, "i_state": "up" if idir == "up" else "down",
                "l": {"loose": "up", "tight": "down"}.get(pst, "flat"),
                "l_delta": pdelta, "l_state": pst}

    raws = [raw_at(j) for j in range(len(months))]
    # 增长轴只认三票多数决，不再套稳定机制：稳定机制把 flat 解释为「维持原状态」，
    # 于是三票打平（1 正 1 负 1 中）的那一期会沿用上月的下行，又变成「票型打平、
    # 结论仍下行」。缓冲与确认本来就在三票内部（PMI 要求连续两月、均线有 0.05 死区）。
    stab_g = [(r["g"], False, False) for r in raws]
    stab_i = apply_stability([(r["i"], r["i_delta"]) for r in raws], {"band": 0.02}, strong=0.50)
    stab_l = apply_stability([(r["l"], r["l_delta"]) for r in raws], {"band": 0.05}, strong=0.20)

    def bits_at(j):
        r = raws[j]
        g = 1 if stab_g[j][0] == "up" else 0
        inf = 1 if stab_i[j][0] == "up" else 0
        liq = 1 if stab_l[j][0] == "up" else 0
        return g, inf, liq, {
            "g_dir": stab_g[j][0], "g_raw": r["g"], "g_votes": r["g_votes"],
            "g_delta": r["g_delta"], "g_strong": stab_g[j][1], "g_held": stab_g[j][2],
            "i_dir": stab_i[j][0], "i_raw": r["i"], "i_delta": r["i_delta"],
            "i_strong": stab_i[j][1], "i_held": stab_i[j][2],
            "l_dir": stab_l[j][0], "l_raw": r["l"], "l_delta": r["l_delta"],
            "l_state": r["l_state"], "l_strong": stab_l[j][1], "l_held": stab_l[j][2],
        }

    g, inf, liq, now = bits_at(i)
    oid = 4 * g + 2 * inf + liq + 1
    o = OCTANTS[oid]

    # 展示值统一指向各轴的真实发布月
    gi, gp = cj(i, "iav"), cj(i, "pmi")
    ii = cj(i, "cpi", "ppi")

    # ---- 通胀来源分类：CPI 与 PPI 不再混成一个「通胀上行」----
    cdir, cdelta = direction(M["cpi"], ii, 3, 1, 0.05)
    pdir, pdelta = direction(M["ppi"], ii, 3, 1, 0.05)
    itype, itype_id, ilead, iasset = inflation_type(cdir, pdir)

    # ---- 流动性：价与量分开，不合并、不抵消 ----
    price = price_leg(SER)
    qty = quantity_leg(SER)
    combo, combo_note = liquidity_combo(price.get("state", "na"), qty.get("state", "na"))
    conflict = frozenset([price.get("state"), qty.get("state")]) in (
        frozenset(["loose", "contracting"]), frozenset(["tight", "expanding"]))

    def growth_note(gv):
        ma3 = ma_at(M["iav"], gi, 3)
        dl = gv.get("iav_delta")
        p1 = (f"① 工业增加值同比 {rnd(M['iav'][gi])}%（{months[gi]}），MA3 {rnd(ma3)}，"
              + (f"较上月 {dl:+.2f}pp，{TREND_CN[trend_of(dl, 0.05)]}" if dl is not None
                 else "环比变化待积累"))
        if gv["pmi"] is None:
            p2 = "② PMI 缺数据"
        elif gv["pmi"] == 1:
            p2 = f"② PMI {rnd(gv['pmi_now'])}（{months[gp]}），连续 2 月在荣枯线上"
        elif gv["pmi"] == -1:
            p2 = f"② PMI {rnd(gv['pmi_now'])}（{months[gp]}），连续 2 月在荣枯线下"
        else:
            p2 = f"② PMI {rnd(gv['pmi_now'])}（{months[gp]}），两月未同处一侧（含卡 50），记中性"
        if gv["rb"] is None:
            p3 = "③ 螺纹钢缺数据"
        else:
            p3 = (f"③ 螺纹钢 {gv['rb_price']:.0f} 对 60 日线 {gv['rb_ma60']:.0f}，"
                  + ("在上方" if gv["rb"] == 1 else "在下方"))
        verdict = {"up": "上行", "down": "下行"}.get(now["g_dir"], "走平（无多数）")
        return f"三票 {gv['n_up']}:{gv['n_dn']} → {verdict}；" + "；".join([p1, p2, p3])

    # 12 个月轨迹
    trail = []
    for j in range(max(0, i - MONTHS_TRAIL + 1), i + 1):
        b = bits_at(j)
        trail.append({"m": months[j], "id": 4 * b[0] + 2 * b[1] + b[2] + 1})

    # 进入当前卦限的月份
    since = months[i]
    for j in range(i - 1, max(5, i - 36) - 1, -1):
        b = bits_at(j)
        if 4 * b[0] + 2 * b[1] + b[2] + 1 == oid:
            since = months[j]
        else:
            break

    # ---- 稳定机制统计：切换次数、平均持续期、边界区 ----
    def switch_stats(stab):
        sw = []
        for j in range(1, len(stab)):
            if stab[j][0] != stab[j - 1][0]:
                sw.append({"m": months[j], "from": stab[j - 1][0], "to": stab[j][0],
                           "strong": stab[j][1]})
        cut = _madd(months[-1], -11)
        dur, start = [], 0
        for j in range(1, len(stab) + 1):
            if j == len(stab) or stab[j][0] != stab[start][0]:
                dur.append(j - start)
                start = j
        return {"switch_total": len(sw),
                "switch_12m": len([x for x in sw if x["m"] >= cut]),
                "avg_duration": round(sum(dur) / len(dur), 1) if dur else None,
                "recent_switches": sw[-2:]}

    at_boundary = []
    if now["g_delta"] is not None and abs(now["g_delta"]) < 0.06:
        at_boundary.append("增长")
    if now["i_delta"] is not None and abs(now["i_delta"]) < 0.06:
        at_boundary.append("通胀")
    if now["l_delta"] is not None and abs(now["l_delta"] * 100) < 10:
        at_boundary.append("资金价格")

    stability = {
        "growth": switch_stats(stab_g),
        "inflation": switch_stats(stab_i),
        "liquidity": switch_stats(stab_l),
        "at_boundary": at_boundary,
        "rule": "阈值附近设中性缓冲带，带内维持原状态；普通穿越需连续 2 期确认；"
                "单期大幅穿越允许立即切换并标强信号；缓冲带按指标分别配置",
    }

    g_word = {"up": "增长上行", "down": "增长下行"}.get(now["g_dir"], "增长走平")
    l_word = {"loose": "价松", "tight": "价紧", "neutral": "价中性"}.get(price.get("state"), "价不可判")
    headline = f"{g_word} · {itype} · {l_word}"

    fb = []
    fb.append({"loose": "资金价格偏低", "tight": "资金价格偏高",
               "neutral": "资金价格中性"}.get(price.get("state"), "资金价格不可判"))
    fb.append({"contracting": "信用数量尚未扩张", "expanding": "信用数量在扩张",
               "neutral": "信用数量未见方向"}.get(qty.get("state"), "信用数量不可判"))
    if pdir == "up" and cdir != "up":
        fb.append("工业品价格强于居民端价格")
    elif cdir == "up" and pdir != "up":
        fb.append("居民端价格强于工业品价格")
    elif cdir == "up" and pdir == "up":
        fb.append("居民端与工业品价格同步上行")
    else:
        fb.append("两端价格均偏弱")
    facts = "，".join(fb[:2]) + "；" + fb[2]

    axes = {
        "growth": {
            "direction": now["g_dir"],
            "label": "增长" + {"up": "上行", "down": "下行"}.get(now["g_dir"], "走平"),
            "headline": g_word,
            "value": rnd(M["iav"][gi]), "asof": months[gi],
            "ma3": rnd(ma_at(M["iav"], gi, 3), 2),
            "ma3_change": rnd(now["g_delta"], 2),
            "level": level_of(M["iav"][gi]),
            "level_cn": LEVEL_CN[level_of(M["iav"][gi])],
            "pmi": rnd(M["pmi"][gp]),
            "votes": now["g_votes"],
            "strong_signal": now["g_strong"],
            "note": growth_note(now["g_votes"]),
            "rule": "三票多数决：① 工业增加值同比 MA3 环比变化（本期 MA3 减上期 MA3）"
                    "② PMI 连续两个月同处 50 上方或下方（恰为 50 记中性）③ 螺纹钢主力对 60 日均线；"
                    "同向 ≥2 票定方向，否则判走平并记 0",
            "series": "iav",
        },
        "inflation": {
            "direction": "up" if inf else "down",
            "label": "通胀" + ("上行" if inf else "下行"),
            "headline": itype, "type": itype, "type_id": itype_id, "lead": ilead,
            "asset_read": iasset,
            "value": rnd(M["ppi"][ii]), "asof": months[ii],
            "cpi": {"value": rnd(M["cpi"][ii]), "change": rnd(cdelta, 2),
                    "direction": dirstr(cdir), "trend": TREND_SHORT.get(cdir, "待定")},
            "ppi": {"value": rnd(M["ppi"][ii]), "change": rnd(pdelta, 2),
                    "direction": dirstr(pdir), "trend": TREND_SHORT.get(pdir, "待定")},
            "composite": rnd(M["infl_comp"][ii], 2),
            "strong_signal": now["i_strong"],
            "note": f"CPI 同比 {rnd(M['cpi'][ii])}%（MA3 环比 {cdelta:+.2f}pp，{dirstr(cdir)}）；"
                    f"PPI 同比 {rnd(M['ppi'][ii])}%（MA3 环比 {pdelta:+.2f}pp，{dirstr(pdir)}）；"
                    f"合成值 0.4×CPI+0.6×PPI = {rnd(M['infl_comp'][ii], 2)}%（{months[ii]}，仅作详情参考）",
            "rule": "主标签由 CPI 与 PPI 各自方向组合生成：两者同升＝双端通胀，仅 PPI 升＝成本推升，"
                    "仅 CPI 升＝居民端通胀，均不升＝低通胀；合成值 0.4×CPI+0.6×PPI 只作详情参考，不决定主标签",
            "series": "ppi",
        },
        "liquidity": {
            "direction": "up" if liq else "down",
            "label": combo, "headline": l_word,
            "price": price, "quantity": qty,
            "combo": combo, "combo_note": combo_note,
            "conflict": conflict,
            "strong_signal": now["l_strong"],
            "note": f"{price.get('note', '')}；{qty.get('note', '')}",
            "rule": "流动性拆两段：资金价格看 DR007 对 7 天 OMO 的偏离与 20 日均值；"
                    "信用数量看社融存量同比与人民币贷款 TTM 同比。两者方向相反时不做平均、不相互抵消，"
                    "卦限只用资金价格，信用数量单列为闸门",
            "series": "dr007",
        },
    }
    octant = {
        "id": oid, "name": o["name"], "meaning": o["meaning"], "assets": o["assets"],
        "tone": o["tone"], "since": since, "months_in": _month_span(since, months[i]),
        "trail": trail, "bits": {"growth": g, "inflation": inf, "liquidity": liq},
        "headline": headline, "facts": facts,
        "stability": stability,
        "formula": "octant_id = 4×增长上行 + 2×通胀上行 + 1×资金价格宽松 + 1",
    }
    return axes, octant, M, {"months": months, "price": price, "quantity": qty,
                             "stability": stability, "headline": headline, "facts": facts}


def _month_span(a, b):
    try:
        ya, ma_ = int(a[:4]), int(a[5:7])
        yb, mb = int(b[:4]), int(b[5:7])
        return (yb - ya) * 12 + (mb - ma_) + 1
    except Exception:
        return None


# =====================================================================
# 2. 库存周期
# =====================================================================
def build_inventory(SER, M, months):
    """库存周期：需求 × 库存 两个方向定四阶段。

    口径约束（清单 5.3）：
    - 需求端与增长轴共用工业增加值同一字段、同一 MA3 环比定义
    - 产成品存货同比接口当前不可得时，库存方向以名义工业增长代理，全程标「代理估算、弱结论」
    - 名义增长上行若主要由 PPI 贡献，不得直接解释为累库
    - 方向冲突或数据不足时输出「不可判」
    """
    real = real_tail(SER, ["iav", "ppi"])
    i = tail_idx(real, months, ["iav", "ppi"])
    basis = months[i]
    iav, ppi = M["iav"], M["ppi"]
    nominal = [None if (a is None or b is None) else a + b for a, b in zip(iav, ppi)]
    stock_arr, stock_label, stock_proxy = nominal, "名义工业增长", True
    inv_map = _map(SER, "inv_yoy", True)
    if len(inv_map) >= 24:
        stock_arr = [inv_map.get(m) for m in months]
        stock_label, stock_proxy = "产成品存货同比", False

    def stage_at(j):
        d_dir, d_delta = direction(iav, j, 3, 1, 0.05)
        s_dir, s_delta = direction(stock_arr, j, 3, 1, 0.05)
        p_dir, _ = direction(ppi, j, 3, 1, 0.05)
        if d_dir in ("na", "flat") or s_dir in ("na", "flat"):
            return None, d_dir, s_dir, (d_delta, s_delta), p_dir
        return KITCHIN[(d_dir, s_dir)], d_dir, s_dir, (d_delta, s_delta), p_dir

    st, d_dir, s_dir, deltas, p_dir = stage_at(i)
    if not st:
        return {"available": False, "unjudgeable": True, "basis": basis,
                "note": f"需求或库存方向待定（按 {basis} 已发布数据），本期库存阶段不可判",
                "demand": dirstr(d_dir), "stock": dirstr(s_dir),
                "quality": "weak", "proxy": stock_proxy}
    name, sid = st
    months_in, j, prev = 1, i - 1, sid
    while j >= 5:
        s2 = stage_at(j)[0]
        if not s2 or s2[1] != prev:
            break
        months_in += 1
        j -= 1

    # 库存方向上行若主要靠价格贡献，不能当作累库
    price_driven = bool(stock_proxy and s_dir == "up" and p_dir == "up"
                        and deltas[0] is not None and deltas[1] is not None
                        and abs(deltas[1]) >= abs(deltas[0]))
    d_txt = "待积累" if deltas[0] is None else f"{deltas[0]:+.2f}pp"
    s_txt = "待积累" if deltas[1] is None else f"{deltas[1]:+.2f}pp"
    note = (f"按 {basis} 已发布数据：需求（工业增加值同比 {rnd(iav[i])}%，MA3 环比 {d_txt}）{dirstr(d_dir)}"
            f" × 库存（{stock_label} {rnd(stock_arr[i])}，MA3 环比 {s_txt}）{dirstr(s_dir)} → {name}")
    if stock_proxy:
        note += "。库存方向为代理估算，本期为弱结论"
    if price_driven:
        note += "；库存上行可能主要由涨价贡献，不等同于实际累库"
    return {
        "available": True, "stage": name, "stage_id": sid, "months_in": months_in,
        "basis": basis, "quality": "weak" if stock_proxy else "normal",
        "strong": not stock_proxy, "price_driven": price_driven,
        "demand": dirstr(d_dir), "stock": dirstr(s_dir),
        "value_demand": rnd(iav[i]), "value_stock": rnd(stock_arr[i]),
        "note": note,
        "rule": "需求与增长轴共用工业增加值同比的 MA3 环比方向；库存优先用产成品存货同比，"
                "接口不可得时以名义工业增长（工业增加值+PPI）代理并降级为弱结论；"
                "涨价贡献的库存上行不解释为累库",
        "proxy": stock_proxy,
        "proxy_for": "产成品存货同比" if stock_proxy else None,
    }


# =====================================================================
# 3. 仓位（基钦 × 季节）
# =====================================================================
def build_position(SER, inv):
    # 季节方向：近 4 个月成交额高点距今时长 + 融资余额方向
    pts = _pts(SER, "amount")
    season, season_note, detail = "na", "", []
    if len(pts) > 30:
        last_d = datetime.strptime(pts[-1][0][:10], "%Y-%m-%d")
        window = pts[-80:]
        peak = max(window, key=lambda p: p[1])
        peak_d = datetime.strptime(peak[0][:10], "%Y-%m-%d")
        gap_m = (last_d - peak_d).days / 30.4
        timing = "down" if gap_m <= 1.5 else "up"
        margin = _pts(SER, "margin_bal")
        m_dir = "na"
        if len(margin) > 25:
            m_dir = "up" if margin[-1][1] > margin[-25][1] else "down"
        if timing == "down":
            season = "down"
            season_note = (f"成交额高点距今 {gap_m:.1f} 个月（{peak[0][:10]}，峰值 {peak[1]:,.0f} 亿元）"
                           f"→ 刚过峰值，季节下行")
        else:
            season = "up" if m_dir != "down" else "down"
            season_note = (f"成交额高点距今 {gap_m:.1f} 个月（{peak[0][:10]}，已过峰值），"
                           f"融资余额 20 日{'回升' if m_dir == 'up' else '回落' if m_dir == 'down' else '待接入'}"
                           f" → 季节{'上行' if season == 'up' else '下行'}")
        detail = [
            f"成交额近 80 个交易日峰值：{peak[1]:,.0f} 亿元（{peak[0][:7]}），距今 {gap_m:.1f} 个月",
            f"融资余额近 20 个交易日：{'回升' if m_dir == 'up' else '回落' if m_dir == 'down' else '待接入'}",
            "规则：峰值距今 ≤ 1.5 个月视为季节下行；否则由融资余额方向确认，冲突时以成交额时序为准",
        ]
    if not inv.get("available"):
        return {"available": False, "note": "库存周期未定，仓位暂不给出"}

    kitchin = "up" if inv["stage_id"] in (1, 2) else "down"
    if season == "na":
        return {"available": False, "note": "季节方向数据不足（成交额/融资余额待接入）",
                "kitchin": "up" if kitchin == "up" else "down"}

    matrix = {("up", "up"): ("full", "满仓", "基钦向上 × 季节向上 = 大幅加仓"),
              ("up", "down"): ("half", "半仓", "基钦向上 × 季节向下 = 震荡整理"),
              ("down", "up"): ("half", "半仓", "基钦向下 × 季节向上 = 可交易反弹"),
              ("down", "down"): ("empty", "空仓", "基钦向下 × 季节向下 = 大幅下跌")}
    tier, label, reason = matrix[(kitchin, season)]
    return {
        "available": True, "tier": tier, "label": label, "reason": reason,
        "kitchin": "up" if kitchin == "up" else "down",
        "kitchin_label": inv["stage"],
        "season": season, "season_note": season_note,
        "detail": detail,
        "rule": "基钦方向取库存周期阶段（被动去库/主动补库=向上，主动去库/被动补库=向下）；"
                "季节方向取近 3–4 个月成交额高点距今时长，并用融资余额方向确认",
        "history": "该规则 2016.9 以来沪深 300 择时累计超额 110.5%（华鑫口径，仅供参照）",
        "boundary": "情绪周期（约 20 个交易日）不进仓位规则，只作为灵活仓位提示",
    }


def _shibor_monthly(SER):
    """7 天 SHIBOR 月均。优先用抓数层预算好的月频序列，缺失时由日频聚合。"""
    m = _map(SER, "shibor_7d_m", True)
    if len(m) >= 12:
        return m
    sh = _map(SER, "shibor_7d")
    agg = {}
    for k, v in sh.items():
        agg.setdefault(k[:7], []).append(v)
    return {k: sum(v) / len(v) for k, v in agg.items()}


def _madd(m, n):
    """月份串（YYYY-MM）加减 n 个月。"""
    y, mo = int(m[:4]), int(m[5:7])
    t = y * 12 + (mo - 1) + n
    return "%04d-%02d" % (t // 12, t % 12 + 1)


def _ttm_yoy(m):
    """月度增量序列 → 12 个月滚动求和同比（%）。"""
    ks = sorted(m)
    ttm = {}
    for j in range(11, len(ks)):
        seg = [m[x] for x in ks[j - 11:j + 1]]
        if all(v is not None for v in seg):
            ttm[ks[j]] = sum(seg)
    tk = sorted(ttm)
    out = {}
    for j in range(12, len(tk)):
        if ttm[tk[j - 12]]:
            out[tk[j]] = (ttm[tk[j]] / ttm[tk[j - 12]] - 1) * 100
    return out


def credit_impulse(SER):
    """社融脉冲 = 新增社融 12 个月滚动求和同比。

    央行社融增量接口常滞后数月（本次实测停在 2026-04），若落后于月度基准时点超 3 个月，
    自动改用人民币贷款增量同比代理，并在 detail 里注明口径切换——两者同向，做趋势跟踪够用。
    """
    ref = align_monthly(SER, ["iav", "fai_yoy"])[0]
    refm = ref[-1] if ref else None
    cutoff = _madd(refm, -3) if refm else None
    sf = _ttm_yoy(_map(SER, "sf_inc", True))
    ln = _ttm_yoy(_map(SER, "credit_inc", True))
    if len(sf) >= 24 and (cutoff is None or sorted(sf)[-1] >= cutoff):
        k = sorted(sf)[-1]
        return {"series": sf, "asof": k, "kind": "direct",
                "detail": "社融 TTM 同比 %+.1f%%（%s）" % (sf[k], k)}
    if len(ln) >= 24:
        k = sorted(ln)[-1]
        tail = "；社融增量接口停在 %s，此处用人民币贷款增量同比代理" % sorted(sf)[-1] if sf else ""
        return {"series": ln, "asof": k, "kind": "proxy", "proxy_for": "社融存量同比",
                "detail": "贷款增量 TTM 同比 %+.1f%%（%s%s）" % (ln[k], k, tail)}
    if len(sf) >= 24:
        k = sorted(sf)[-1]
        return {"series": sf, "asof": k, "kind": "direct", "stale": True,
                "detail": "社融 TTM 同比 %+.1f%%（%s，接口滞后）" % (sf[k], k)}
    return None


# =====================================================================
# 4. 政策强度指数
# =====================================================================
POLICY_TOTAL_W = 1.0
POLICY_STOP = 0.5      # 代理 + 缺失权重超过该比例 → 不作定量判定


def build_policy(SER):
    """政策强度指数。

    口径约束（清单 6.1）：缺失权重不重新归一，缺口保持为缺口；
    每个成分标明直接数据还是代理；代理 + 缺失占比过高时主页面不下定量结论。
    """
    parts, notes = [], []
    # 社融脉冲：新增社融 TTM 同比，接口滞后时由 credit_impulse 自动换口径
    ci = credit_impulse(SER)
    if ci:
        yk = sorted(ci["series"])
        z = zscore([ci["series"][m] for m in yk], 60)
        if z is not None:
            parts.append({"k": "社融脉冲", "w": 0.4, "z": round(z, 2),
                          "kind": ci.get("kind", "direct"), "detail": ci["detail"]})
            notes.append("社融脉冲 = " + ci["detail"])
    # 财政力度（代理）：财政收入累计同比
    fz = [v for v in M_fiscal(SER) if v is not None]
    if len(fz) >= 24:
        z = zscore(fz, 60)
        if z is not None:
            parts.append({"k": "财政力度", "w": 0.3, "z": round(z, 2), "kind": "proxy",
                          "proxy_for": "财政支出强度",
                          "detail": f"财政收入累计同比 {fz[-1]:.1f}%（支出端接口不可得，以收入端代理）"})
            notes.append("财政支出同比接口（财政部）当前不可得，以财政收入累计同比作方向代理")
    # 货币价格：7 天 SHIBOR 3 个月变化取负
    sm = _shibor_monthly(SER)
    if len(sm) >= 15:
        mk = sorted(sm)
        avg = [sm[m] for m in mk]
        diffs = [avg[j] - avg[j - 3] for j in range(3, len(avg))]
        z = zscore([-d for d in diffs], 36)
        if z is not None:
            parts.append({"k": "货币价格", "w": 0.1, "z": round(z, 2), "kind": "proxy",
                          "proxy_for": "7 天 OMO 利率",
                          "detail": f"7 天 SHIBOR 近 3 月变化 {diffs[-1]:+.2f}pp（利率下行记为宽松）"})
            notes.append("OMO 7 天利率按 7 天 SHIBOR 月均代理，用于捕捉货币价格方向")

    if not parts:
        return {"available": False, "status": "stopped", "label": "证据不足",
                "note": "政策强度指数的输入全部缺失，本期不作定量判定"}

    # 缺失权重不重新归一：缺口就是缺口，不摊到其他成分上
    avail_w = sum(p["w"] for p in parts)
    proxy_w = sum(p["w"] for p in parts if p["kind"] == "proxy")
    missing = [{"k": "专项债进度", "w": 0.2, "why": "财政部 / 中债接口不可得"}]
    non_direct = round(proxy_w + sum(m["w"] for m in missing), 3)

    hist = policy_history(SER)
    pct = None
    if hist:
        vals = [h["v"] for h in hist]
        pct = pctile(vals, vals[-1], 60)
        index_now = vals[-1]
    else:
        index_now = sum(p["z"] * p["w"] for p in parts)

    if non_direct > POLICY_STOP:
        status, label = "stopped", "证据不足，本期不作定量判定"
    elif non_direct > 0.3:
        status, label = "degraded", "弱结论（代理权重偏高）"
    else:
        status, label = "normal", "定量判定可用"

    return {
        "available": True, "status": status, "label": label,
        "index": round(index_now, 2), "percentile": pct,
        "asof": hist[-1]["m"] if hist else (ci["asof"] if ci else None),
        "coverage": round(avail_w / POLICY_TOTAL_W, 3),
        "direct_coverage": round((avail_w - proxy_w) / POLICY_TOTAL_W, 3),
        "proxy_share": round(proxy_w / POLICY_TOTAL_W, 3),
        "non_direct_share": non_direct,
        "parts": parts,
        "missing": missing,
        "series": hist[-24:],
        "note": "；".join(notes),
        "degraded_reason": (f"代理权重 {proxy_w:.0%} + 缺失权重 {sum(m['w'] for m in missing):.0%}"
                            f" = {non_direct:.0%}，超过 {POLICY_STOP:.0%} 阈值，主页面不下定量结论"),
        "formula": "index = 0.4·z(社融脉冲) + 0.3·z(财政支出同比) + 0.2·z(专项债进度同比) + 0.1·z(−Δ7天OMO)；"
                   "缺失成分按未知权重处理，不再归一",
    }


def M_fiscal(SER):
    return [v for v in align_monthly(SER, ["fiscal_cum_yoy"])[1]["fiscal_cum_yoy"] if v is not None]


def policy_history(SER):
    """逐月重算政策强度（只用可用成分，权重归一），用于走势与分位。"""
    series = {}
    ci = credit_impulse(SER)
    if ci and len(ci["series"]) >= 24:
        series["社融脉冲"] = (ci["series"], 0.4)
    fz = align_monthly(SER, ["fiscal_cum_yoy"])
    series["财政力度"] = ({m: v for m, v in zip(fz[0], fz[1]["fiscal_cum_yoy"]) if v is not None}, 0.3)
    sh = _shibor_monthly(SER)
    if len(sh) >= 15:
        mk = sorted(sh)
        avg = {m: sh[m] for m in mk}
        series["货币价格"] = ({mk[j]: -(avg[mk[j]] - avg[mk[j - 3]]) for j in range(3, len(mk))}, 0.1)
    if not series:
        return []
    months = sorted({m for s, _ in series.values() for m in s})
    wmax = sum(w for _, w in series.values())
    out = []
    for j, m in enumerate(months):
        num = den = 0.0
        for s, w in series.values():
            window = [s[x] for x in months[:j + 1] if x in s][-60:]
            if m not in s or len(window) < 12:
                continue
            mu = sum(window) / len(window)
            sd = statistics.pstdev(window)
            if not sd:
                continue
            num += ((s[m] - mu) / sd) * w
            den += w
        # 成分不足的月份（月末指标发布节奏不一）不参与；分子保持原始权重加权，
        # 不再除以 den —— 归一化会把缺失项的缺口摊到其他成分上
        if den >= 0.6 * wmax:
            out.append({"m": m, "v": round(num, 3), "cov": round(den / wmax, 2)})
    return out


# =====================================================================
# 5. 六因子
# =====================================================================
FACTORS = [
    ("growth", "增长", "PMI 与工业增加值同比的合成 z 分数", "官方数据 + 高频合成"),
    ("inflation", "通胀", "0.4×CPI + 0.6×PPI 的 z 分数", "官方数据 + 高频合成"),
    ("rate", "利率", "10Y 国债收益率 60 日变化的相反数", "中债收益率曲线（高频化）"),
    ("credit", "信用", "信用利差（反向）与贷款累计同比的合成", "中债估值 + 央行"),
    ("fx", "汇率", "USD/CNY 20 日变动与中美利差（反向）的合成", "外汇交易中心 + 美债"),
    ("liquidity", "流动性", "M1−M2 与 M1−PPI 的合成", "官方数据 + 高频合成"),
]


def build_factors(SER, M):
    months, MM = align_monthly(SER, ["pmi", "iav", "cpi", "ppi", "scissors",
                                     "surplus_m1ppi", "credit_cum_yoy"])
    comp = [None if (c is None or p is None) else 0.4 * c + 0.6 * p
            for c, p in zip(MM["cpi"], MM["ppi"])]
    growth_raw = [None if (a is None or b is None) else 0.5 * (b - 50) + 0.5 * a
                  for a, b in zip(MM["iav"], MM["pmi"])]
    liq_raw = [None if (a is None or b is None) else 0.5 * a + 0.5 * b
               for a, b in zip(MM["scissors"], MM["surplus_m1ppi"])]
    y10 = _map(SER, "y10")
    cs = _map(SER, "cspread")
    fx = _map(SER, "usdcny")
    cnus = _map(SER, "cnus10")
    raw = {
        "growth": (growth_raw, "monthly", 60, "PMI 与工业增加值合成"),
        "inflation": (comp, "monthly", 60, "0.4CPI+0.6PPI"),
        "liquidity": (liq_raw, "monthly", 60, "M1−M2 与 M1−PPI 合成"),
        "credit": (MM["credit_cum_yoy"], "monthly", 60, "贷款累计同比"),
    }
    scores = {}
    for k, (arr, _, win, _label) in raw.items():
        v = [x for x in arr if x is not None]
        z = zscore(v, win)
        scores[k] = z

    # 利率：日频 Δ60 的相反数
    if len(y10) >= 120:
        ks = sorted(y10)
        d60 = [y10[ks[j]] - y10[ks[j - 60]] for j in range(60, len(ks))]
        z = zscore([-x for x in d60], 750)
        if z is not None:
            scores["rate"] = z
    # 信用：利差反向
    if len(cs) >= 120:
        kv = sorted(cs)
        zs = zscore([cs[m] for m in kv], 750)
        if zs is not None:
            scores["credit"] = (statistics.mean([-zs, scores.get("credit") or 0])
                                if scores.get("credit") is not None else -zs)
    # 汇率：USD/CNY 20 日变动 + 中美利差反向
    if len(fx) >= 60:
        kx = sorted(fx)
        d20 = [(fx[kx[j]] / fx[kx[j - 20]] - 1) * 100 for j in range(20, len(kx))]
        z1 = zscore(d20, 500)
        z2 = None
        if len(cnus) >= 60:
            kc = sorted(cnus)
            z2 = zscore([-cnus[m] for m in kc], 500)
        if z1 is not None:
            scores["fx"] = statistics.mean([z1, z2]) if z2 is not None else z1

    out = []
    for key, name, construct, src in FACTORS:
        z = scores.get(key)
        if z is None:
            out.append({"id": key, "name": name, "available": False,
                        "construct": construct, "src": src,
                        "note": "输入序列缺失"})
            continue
        z = max(-2.0, min(2.0, z))
        out.append({
            "id": key, "name": name, "available": True,
            "score": round(z, 2), "strength": round(min(1.0, abs(z) / 2), 2),
            "direction": "up" if z > 0.15 else "down" if z < -0.15 else "flat",
            "construct": construct, "src": src,
            "read": factor_read(key, z),
        })
    return out


def factor_read(k, z):
    m = {"growth": ("增长动能强于历史均值", "增长动能弱于历史均值"),
         "inflation": ("通胀压力高于均值", "通胀压力低于均值"),
         "rate": ("利率下行，宽松", "利率上行，收紧"),
         "credit": ("信用扩张", "信用收缩"),
         "fx": ("人民币贬值压力上升", "人民币贬值压力缓解"),
         "liquidity": ("流动性宽松", "流动性收紧")}
    a, b = m[k]
    if z > 0.15:
        return a
    if z < -0.15:
        return b
    return "接近历史均值"


# =====================================================================
# 6. 成长 / 价值 9 信号
# =====================================================================
STYLE_SIGNALS = [
    ("mom", "价格动量", "交易", "沪深 300 近 60 日收益为正 → 成长"),
    ("turn", "成交额动量", "交易", "成交额 MA20 高于 60 日前 → 成长"),
    ("big", "超大单占比", "资金流", "超大单净流入占比 20 日均值为正 → 成长"),
    ("margin", "融资买盘比", "资金流", "融资余额 20 日回升 → 成长"),
    ("profit", "净利润增速", "基本面", "全 A 净利润增速上行 → 成长"),
    ("div", "股息比", "基本面", "股息率高于 10Y 国债 → 价值"),
    ("ppicpi", "PPI−CPI 分位", "宏观", "PPI−CPI 高于 5 年中位 → 成长"),
    ("fai", "固投分位", "宏观", "固定资产投资同比高于 5 年中位 → 价值"),
    ("m1m2", "M1−M2 分位", "宏观", "M1−M2 高于 5 年中位 → 成长"),
]


def build_style(SER):
    hs = _map(SER, "hs300")
    amt = _map(SER, "amount")
    out = []

    def add(key, v, detail):
        out.append({"id": key, "v": v, "available": v is not None, "detail": detail})

    # 1 价格动量
    if len(hs) >= 70:
        ks = sorted(hs)
        r = (hs[ks[-1]] / hs[ks[-61]] - 1) * 100
        add("mom", 1 if r > 0 else -1, f"沪深 300 近 60 日 {r:+.1f}%")
    else:
        add("mom", None, "沪深 300 序列不足")
    # 2 成交额动量
    if len(amt) >= 70:
        ka = sorted(amt)
        a20 = sum(amt[k] for k in ka[-20:]) / 20
        a20p = sum(amt[k] for k in ka[-80:-60]) / 20
        chg = (a20 / a20p - 1) * 100
        add("turn", 1 if chg > 0 else -1, f"成交额 MA20 较 60 日前 {chg:+.1f}%")
    else:
        add("turn", None, "成交额序列不足")
    # 3 超大单占比
    ff = _map(SER, "big_flow_pct")
    if len(ff) >= 20:
        kf = sorted(ff)
        m = sum(ff[k] for k in kf[-20:]) / 20
        add("big", 1 if m > 0 else -1, f"超大单净流入占比 20 日均值 {m:+.2f}%")
    else:
        add("big", None, "资金流接口待接入")
    # 4 融资余额
    mg = _pts(SER, "margin_bal")
    if len(mg) > 25:
        d = mg[-1][1] / mg[-25][1] - 1
        add("margin", 1 if d > 0 else -1, f"融资余额 20 日 {d:+.2f}%")
    else:
        add("margin", None, "融资余额待接入")
    # 5 净利润增速（暂无公开免密接口）
    add("profit", None, "全 A 净利润增速需财报接口，暂未接入")
    # 6 股息比
    dy = _pts(SER, "div_yield")
    y10 = _pts(SER, "y10")
    if dy and y10:
        ratio = dy[-1][1] / y10[-1][1] if y10[-1][1] else None
        if ratio:
            add("div", -1 if ratio > 1 else 1,
                f"股息率 {dy[-1][1]:.2f}% ÷ 10Y 国债 {y10[-1][1]:.2f}% = {ratio:.2f}")
        else:
            add("div", None, "股息率数据异常")
    else:
        add("div", None, "股息率待接入")
    # 7 PPI-CPI 分位
    months, MM = align_monthly(SER, ["ppi", "cpi"])
    spread = [(p - c) for p, c in zip(MM["ppi"], MM["cpi"]) if p is not None and c is not None]
    if len(spread) >= 36:
        pc = pctile(spread, spread[-1], 60)
        add("ppicpi", 1 if (pc or .5) > .5 else -1, f"PPI−CPI {spread[-1]:.1f}pp，5 年分位 {pc}")
    else:
        add("ppicpi", None, "PPI/CPI 序列不足")
    # 8 固投分位
    fai = [v for v in align_monthly(SER, ["fai_yoy"])[1]["fai_yoy"] if v is not None]
    if len(fai) >= 24:
        pf = pctile(fai, fai[-1], 60)
        add("fai", -1 if (pf or .5) > .5 else 1, f"固投同比 {fai[-1]:.1f}%，5 年分位 {pf}")
    else:
        add("fai", None, "固投接口待接入")
    # 9 M1-M2 分位
    sc = [v for v in align_monthly(SER, ["scissors"])[1]["scissors"] if v is not None]
    if len(sc) >= 36:
        ps = pctile(sc, sc[-1], 60)
        add("m1m2", 1 if (ps or .5) > .5 else -1, f"M1−M2 {sc[-1]:.1f}pp，5 年分位 {ps}")
    else:
        add("m1m2", None, "M1−M2 序列不足")

    avail = [s for s in out if s["available"]]
    score = round(sum(s["v"] for s in avail) / len(avail), 2) if avail else None
    cov = round(len(avail) / len(out), 2)
    if cov < 0.5:
        label = "证据不足"
    elif score is None:
        label = "待接入"
    else:
        label = "偏成长" if score > 0.2 else "偏价值" if score < -0.2 else "均衡"
    return {
        "available": bool(avail), "score": score,
        "n_available": len(avail), "n_total": len(out),
        "coverage": cov, "degraded": cov < 0.5,
        "label": label,
        "signals": out,
        "note": f"9 个子信号等权；当前 {len(avail)}/{len(out)} 个可用（覆盖率 {cov:.0%}），"
                f"缺失项不计入分母、不做插补"
                + ("；可用信号不足一半，只显示证据不足，不给方向标签" if cov < 0.5 else ""),
        "rule": "子信号 +1 指成长、−1 指价值，总分 > 0 配成长、< 0 配价值；"
                "可用覆盖率低于 50% 时不输出确定标签",
    }


# =====================================================================
# 7. 趋势保护
# =====================================================================
TREND_ASSETS = [("A股", "tr_hs300"), ("利率债", "tr_bond"), ("商品", "tr_sc"), ("黄金", "tr_gold")]


def _macd(vals, fast=12, slow=26, sig=9):
    if len(vals) < slow + sig:
        return None, None
    ef, es = _ema(vals, fast), _ema(vals, slow)
    dif = [a - b for a, b in zip(ef, es)]
    dea = _ema(dif, sig)
    return dif[-1], dea[-1]


def _ema(vals, n):
    k = 2 / (n + 1)
    out, e = [], vals[0]
    for v in vals:
        e = v * k + e * (1 - k)
        out.append(e)
    return out


def build_trend(SER):
    rows = []
    for name, key in TREND_ASSETS:
        pts = _pts(SER, key)
        vals = [p[1] for p in pts]
        if len(vals) < 40:
            rows.append({"asset": name, "available": False, "note": "月线不足 40 期"})
            continue
        ma10 = sum(vals[-10:]) / 10
        ma30 = sum(vals[-30:]) / 30
        dif, dea = _macd(vals[-80:])
        mu = sum(vals[-20:]) / 20
        sd = statistics.pstdev(vals[-20:])
        lower, upper = mu - 2 * sd, mu + 2 * sd
        close = vals[-1]
        sig = {"ma": "up" if close > ma10 > ma30 else "down",
               "macd": "up" if (dif is not None and dea is not None and dif > dea) else "down",
               "boll": "up" if close > lower else "down"}
        broken = [k for k, v in sig.items() if v == "down"]
        rows.append({
            "asset": name, "available": True, "close": round(close, 2),
            "ma10": round(ma10, 2), "ma30": round(ma30, 2),
            "dif": None if dif is None else round(dif, 3),
            "dea": None if dea is None else round(dea, 3),
            "boll_lower": round(lower, 2), "boll_upper": round(upper, 2),
            "signals": sig,
            "broken": bool(broken),
            "broken_parts": [{"ma": "双均线", "macd": "MACD", "boll": "布林带"}[b] for b in broken],
            "read": ("趋势破位：" + "、".join({"ma": "双均线", "macd": "MACD", "boll": "布林带"}[b] for b in broken))
                    if broken else "趋势完好",
        })
    return {"available": any(r.get("available") for r in rows), "rows": rows,
            "rule": "月频：双均线（10/30）、MACD（12,26,9）、布林带（20,2σ）；任一破位即标「趋势破位」，作为所有配置建议的保护层",
            "note": "利率债用 10Y 国债收益率取负作价格代理，商品用 INE 原油连续，黄金用沪金主连"}


# =====================================================================
# 8. ERP
# =====================================================================
# =====================================================================
# 8. 资产配置四层裁决
#     数据健康度 → 宏观总仓位 → 资产目标权重 → 趋势执行权重
#     各层不得越权：趋势只调执行，不反改目标；行业信号不提高总仓位
# =====================================================================
ASSETS = ["A股", "利率债", "商品", "黄金"]
ASSET_BASE = {"A股": 40, "利率债": 30, "商品": 15, "黄金": 15}
EXPOSURE = {
    "A股": {"growth": 0.5, "inflation": -0.1, "rate": 0.3, "credit": 0.3, "fx": -0.2, "liquidity": 0.4},
    "利率债": {"growth": -0.3, "inflation": -0.5, "rate": 0.6, "credit": 0.1, "fx": 0.1, "liquidity": 0.4},
    "商品": {"growth": 0.3, "inflation": 0.5, "rate": -0.2, "credit": 0.1, "fx": 0.2, "liquidity": 0.1},
    "黄金": {"growth": -0.1, "inflation": 0.3, "rate": 0.4, "credit": -0.2, "fx": 0.4, "liquidity": 0.2},
}


def build_budget(factors, trend, position):
    """四层裁决，逐层留痕。"""
    fac = {f["id"]: f["score"] for f in factors if f.get("available")}
    if not fac:
        return {"available": False, "note": "六因子全部缺失，无法给出目标权重"}

    tmap = {r.get("asset"): r for r in (trend or {}).get("rows") or []}
    rows = []
    for a in ASSETS:
        ex = EXPOSURE[a]
        num, den, used, missing = 0.0, 0.0, 0, []
        for k, w in ex.items():
            if k in fac:
                num += w * fac[k]
                den += abs(w)
                used += 1
            else:
                missing.append(k)
        score = num / den if den else 0.0
        base = ASSET_BASE[a]
        rows.append({"asset": a, "base": base, "score": round(score, 3),
                     "target_raw": base * math.pow(2, score),
                     "factors_used": used, "factors_missing": missing})

    s = sum(r["target_raw"] for r in rows)
    for r in rows:
        r["target"] = round(r["target_raw"] / s * 100, 1) if s else 0.0

    # 趋势层：只调执行，不改目标
    for r in rows:
        t = tmap.get(r["asset"]) or {}
        n_bad = len(t.get("broken_parts") or [])
        if not t.get("available"):
            r.update(trend_state="趋势数据缺失", exec_w=min(r["target"], r["base"]),
                     exec_rule="趋势数据缺失，执行权重按基准封顶", trend_broken=None)
        elif n_bad == 0:
            r.update(trend_state="趋势完好", exec_w=r["target"],
                     exec_rule="趋势正常，执行权重等于目标权重", trend_broken=False)
        elif n_bad >= 3:
            step = round(r["target"] * 0.4, 1)
            # 分步执行也要服从「破位不超配基准」：目标远高于基准时，四成仍可能超过基准，
            # 那样会算出「强破位比普通破位仓位更高」的反向结果。
            r.update(trend_state="强破位", exec_w=min(step, r["base"]),
                     exec_rule="均线、MACD、布林三项全破，先执行目标权重的 40%，且不超过基准",
                     trend_broken=True, step_capped=step > r["base"])
        else:
            r.update(trend_state="破位", exec_w=min(r["target"], r["base"]),
                     exec_rule="趋势破位，执行权重不得超过基准权重", trend_broken=True)
        # 偏离原因必须说清「是谁改的」：目标层（因子）还是执行层（趋势）
        capped = r["exec_w"] < r["target"] - 0.05      # 执行层确实压低了目标
        if r["trend_state"] == "强破位":
            r["reason"] = "强破位，按基准封顶" if r.get("step_capped") else "强破位，先执行目标 40%"
        elif capped:
            r["reason"] = "破位封顶至基准"
        elif r["trend_state"] == "破位":
            r["reason"] = "目标已低于基准，按目标执行"
        elif r["trend_state"] == "趋势数据缺失":
            r["reason"] = "趋势数据缺失，按基准封顶"
        elif abs(r["exec_w"] - r["base"]) < 0.3:
            r["reason"] = "目标与基准接近"
        else:
            r["reason"] = "因子偏好上调" if r["exec_w"] > r["base"] else "因子偏空下调"

    tier = (position or {}).get("tier")
    total_pct = {"full": 100, "half": 50, "empty": 0}.get(tier)
    if total_pct is None:
        return {"available": False, "note": "宏观总仓位未确定，目标权重暂不落地",
                "rows": rows}

    for r in rows:
        r["exposure"] = round(total_pct * r["exec_w"] / 100, 1)
    risk_exec = round(sum(r["exposure"] for r in rows), 1)
    cash = round(100 - risk_exec, 1)
    held = [r["asset"] for r in rows if r["trend_broken"]]

    return {
        "available": True,
        "total_pct": total_pct, "total_label": (position or {}).get("label"),
        "risk_exec_pct": risk_exec, "cash_pct": cash,
        "rows": rows,
        "broken_assets": held,
        "formula": "资产得分 = Σ(因子得分 × 暴露权重) ÷ Σ|暴露权重|；目标权重 = 基准 × 2^得分 后归一化；"
                   "执行权重由趋势层调整；实际总暴露 = 宏观总仓位 × 执行权重",
        "rule": "数据健康度决定能否发布；宏观模型定目标，不等于实际成交；趋势只调执行；"
                "破位不超配、强破位分步、减仓留现金不强制归一；行业信号不提高总仓位",
        "note": (f"宏观总仓位 {total_pct}%（{position.get('label')}），"
                 f"风险资产执行 {risk_exec}%，现金及未执行 {cash}%"),
    }


# =====================================================================
# 9. 行业双引擎裁决
#     宏观给候选池 → 事件给触发 → 拥挤度决定降级与退出
# =====================================================================
OCTANT_STAGE = {1: 1, 2: 1, 3: 1, 4: 1, 5: 3, 6: 2, 7: 4, 8: 4}
STAGE_DEF = {
    1: ("宽松期", ["大金融", "贵金属", "防御"]),
    2: ("复苏初期", ["上游周期", "贵金属"]),
    3: ("复苏确认期", ["中游制造", "TMT成长"]),
    4: ("复苏后期", ["下游消费", "上游周期"]),
}
IND_GROUPS = {
    "大金融": ["银行", "非银金融", "房地产"],
    "贵金属": ["有色金属"],
    "上游周期": ["煤炭", "石油石化", "有色金属", "钢铁", "基础化工", "建筑材料"],
    "中游制造": ["电力设备", "机械设备", "国防军工", "汽车", "建筑装饰"],
    "TMT成长": ["电子", "计算机", "通信", "传媒"],
    "下游消费": ["食品饮料", "家用电器", "商贸零售", "社会服务", "纺织服饰",
                 "医药生物", "农林牧渔", "轻工制造", "美容护理"],
    "防御": ["公用事业", "交通运输", "银行", "环保", "综合"],
}
CROWD_HOT = 0.90


def _brief(it):
    return {"name": it.get("name"), "label": it.get("label"),
            "mom20": it.get("mom20"), "heat_pct": it.get("heat_pct"),
            "price_pctile": it.get("price_pctile"),
            "events": [e.get("name") if isinstance(e, dict) else e
                       for e in (it.get("events") or [])][:3]}


def build_industry_verdict(industry, octant, inv):
    """五类输出：可执行 / 宏观观察池 / 交易性机会 / 无观点 / 拥挤降级。

    单方信号不绑定趋势仓位；宏观阶段与库存阶段冲突时整体降级。
    """
    items = (industry or {}).get("items") or []
    if not items:
        # 结构必须与有数据时完全一致：否则前端得写两套判空分支，漏一处就是空白页。
        return {"available": False, "verdict": "no_view", "label": "本期无行业结论",
                "note": "行业数据未接入", "executable": [], "watch": [], "trade_only": [],
                "crowded": [], "conflict": False, "conflict_note": "",
                "stage_id": None, "stage_name": None, "stage_groups": [],
                "pool_size": 0,
                "counts": {"executable": 0, "watch": 0, "trade_only": 0,
                           "crowded": 0, "triggered": 0},
                "chain": ["行业数据未接入，本期不进入裁决"],
                "rule": "宏观映射与有效事件同时命中才是可执行清单；数据缺失时不输出行业结论"}

    oid = (octant or {}).get("id")
    sid = OCTANT_STAGE.get(oid, 1)
    if inv.get("available") and sid == 1 and inv.get("stage_id") == 2:
        sid = 2
    if inv.get("available") and sid >= 3 and inv.get("stage_id") == 4:
        sid = 1
    sname, groups = STAGE_DEF[sid]
    pool = set()
    for g in groups:
        pool.update(IND_GROUPS.get(g, []))

    g_bit = ((octant or {}).get("bits") or {}).get("growth", 0)
    # 阶段说复苏、增长轴却说下行，这种组合必须提示冲突，不能默默出结论
    conflict = bool(sid in (2, 3) and not g_bit)
    conflict_note = ""
    if conflict:
        conflict_note = (f"阶段映射给到「{sname}」，但增长轴判定为"
                         f"「{(octant or {}).get('headline', '下行')}」；两者方向不一致，"
                         f"行业结论整体降级为观察，不作为可执行清单")

    exe_i, watch_i, trade_i, crowded = [], [], [], []
    for it in items:
        in_pool = it.get("name") in pool
        trig = bool(it.get("triggered"))
        hot = (it.get("heat_pct") or 0) > CROWD_HOT
        if in_pool and trig:
            (crowded if hot else exe_i).append(it)
        elif in_pool:
            watch_i.append(it)
        elif trig:
            trade_i.append(it)

    if conflict:
        watch_i = exe_i + watch_i
        exe_i = []

    exe = [_brief(x) for x in exe_i]
    watch = [_brief(x) for x in watch_i]
    trade = [_brief(x) for x in trade_i]

    if exe:
        verdict, label = "executable", f"可执行 {len(exe)} 个"
    elif watch or trade:
        verdict, label = "observe", "本期仅观察，无可执行结论"
    else:
        verdict, label = "no_view", "本期无行业结论"

    trig_n = sum(1 for i in items if i.get("triggered"))
    chain = [
        f"① 宏观给候选池：卦限 {oid}「{(octant or {}).get('name')}」映射到阶段 {sid}「{sname}」",
        f"② 阶段推荐组：{'、'.join(groups)}，覆盖 {len(pool)} 个行业",
        f"③ 事件给触发：本月有事件触发的行业 {trig_n} 个",
        f"④ 交集：双确认 {len(exe) + len(crowded)} 个"
        + (f"，其中 {len(crowded)} 个因高拥挤降级" if crowded else ""),
    ]

    return {
        "available": True, "verdict": verdict, "label": label,
        "stage_id": sid, "stage_name": sname, "stage_groups": groups,
        "pool_size": len(pool), "conflict": conflict, "conflict_note": conflict_note,
        "executable": exe,
        "watch": watch,
        "trade_only": trade,
        "crowded": [dict(_brief(x), reason="拥挤度高于 90 分位，只做退出提示、不用于加强买入") for x in crowded],
        "counts": {"executable": len(exe), "watch": len(watch), "trade_only": len(trade),
                   "crowded": len(crowded), "triggered": trig_n},
        "chain": chain,
        "rule": "宏观映射与有效事件同时命中才是可执行清单；仅宏观映射进观察池；"
                "仅事件触发属交易性机会、单独风险预算；双确认为 0 时输出无观点；"
                "高拥挤只用于降级与退出，不用于加强买入",
    }


def _ma3_chg(m, last):
    """连续三个月的 MA3，以及相对上一期 MA3 的变化。缺月即返回 None，不做插补。"""
    v = [m.get(_madd(last, -2)), m.get(_madd(last, -1)), m.get(last)]
    p = [m.get(_madd(last, -3)), m.get(_madd(last, -2)), m.get(_madd(last, -1))]
    if any(x is None for x in v) or any(x is None for x in p):
        return None, None
    a, b = sum(v) / 3, sum(p) / 3
    return round(a, 3), round(a - b, 3)


def build_indicators(SER, M, months, price, qty):
    """唯一指标字典：所有卡片从这里取值，方向一律由 ma3_change 生成。"""
    out = {}
    ref = months[-1] if months else None

    def stale_flag(period):
        if not period or not ref:
            return False
        try:
            return (int(ref[:4]) * 12 + int(ref[5:7])) - (int(period[:4]) * 12 + int(period[5:7])) > 2
        except Exception:
            return False

    # 月频指标
    for iid, key, eps in [("iav", "iav", 0.05), ("cpi", "cpi", 0.05), ("ppi", "ppi", 0.05),
                          ("m1", "m1", 0.05), ("m2", "m2", 0.05), ("pmi", "pmi", 0.05),
                          ("credit_cum_yoy", "credit_cum_yoy", 0.05),
                          ("fiscal_cum_yoy", "fiscal_cum_yoy", 0.05),
                          ("fxres", "fxres", 0.05)]:
        m = _map(SER, key, True)
        if not m:
            out[iid] = make_indicator(iid, quality="missing", note="序列缺失")
            continue
        last = sorted(m)[-1]
        ma3, chg = _ma3_chg(m, last)
        entry = make_indicator(iid, value=m[last], period=last, ma3=ma3, ma3_change=chg, eps=eps,
                               quality="stale" if stale_flag(last) else "normal")
        if iid == "pmi":
            prev = m.get(_madd(last, -1))
            entry["above_50"] = None if m[last] is None else m[last] > 50
            entry["prev_above_50"] = None if prev is None else prev > 50
        out[iid] = entry

    # 日频 / 事件频
    for iid in ["dr007", "fr007", "shibor_7d", "shibor_on", "omo_r7d", "y10", "usdcny",
                "hs300", "amount", "rb"]:
        p = _pts(SER, iid)
        if not p:
            out[iid] = make_indicator(iid, quality="missing", note="序列缺失")
            continue
        pt = p[-1]
        # 螺纹钢的投票口径是「当月最后一个交易日」（增长轴第三票），而月频轴停在上一月。
        # 日频序列跨月后如果直接取最新一条，卡面会显示 12-01、轴上说的却是 11 月末，
        # 同一个指标两个数。这里锚回月频轴的月份，取该月最后一个交易日。
        if iid == "rb" and ref and str(pt[0])[:7] > ref:
            same = [x for x in p if str(x[0])[:7] == ref]
            if same:
                pt = same[-1]
        out[iid] = make_indicator(iid, value=pt[1], period=str(pt[0])[:10])

    # 派生：资金价格偏离、信用数量
    if price.get("available"):
        out["dr007"]["ma20"] = price.get("ma20")
        out["dr007"]["spread_bp"] = price.get("spread_bp")
        out["dr007"]["is_proxy"] = price.get("is_proxy")
        out["dr007"]["proxy_for"] = price.get("proxy_for")
        out["dr007"]["note"] = price.get("note")
    if qty.get("available"):
        # 信用数量的投票口径单独给 ID：与「累计同比」不是同一口径，不能共用一条
        out["loan_ttm_yoy"] = make_indicator(
            "loan_ttm_yoy", value=qty.get("loan_yoy"), period=qty.get("loan_asof"),
            quality="stale" if qty.get("stale") else "normal",
            is_proxy=False, proxy_for=None,
            note=f"信用数量投票口径；3 个月变化 {qty.get('loan_change')}pp")
        out["loan_ttm_yoy"]["votes_credit"] = True
        out["credit_inc"] = make_indicator("credit_inc", value=None,
                                           quality="weak" if qty.get("stale") else "normal",
                                           is_proxy=True, proxy_for="信用数量投票",
                                           note="单月新增仅展示，不单独决定信用方向")
        out["credit_inc"]["monthly_display_only"] = True
    if out.get("credit_cum_yoy"):
        # 累计同比与 TTM 同比口径不同，只展示、不投票，避免与 loan_ttm_yoy 混用
        out["credit_cum_yoy"]["monthly_display_only"] = True
        out["credit_cum_yoy"]["note"] = (out["credit_cum_yoy"].get("note") or "") + \
            "累计同比口径，仅展示；信用数量投票用 loan_ttm_yoy"
    return out


def build_release(axes, inv, policy, industry, style, budget):
    """结论发布闸门：数据健康度决定结论能否发布。"""
    reasons, core_bad = [], []
    for k, nm in (("growth", "增长轴"), ("inflation", "通胀轴"), ("liquidity", "流动性轴")):
        if (axes.get(k) or {}).get("direction") in ("na", None):
            core_bad.append(nm)
        elif (axes.get(k) or {}).get("strong_signal") is True:
            pass
    if inv.get("unjudgeable"):
        reasons.append("库存阶段本期不可判")
    elif inv.get("quality") == "weak":
        reasons.append("库存周期为代理口径，属弱结论")
    if policy.get("status") == "stopped":
        reasons.append("政策强度证据不足，不参与主结论")
    elif policy.get("status") == "degraded":
        reasons.append("政策强度代理权重偏高，仅作弱参考")
    if (industry or {}).get("conflict"):
        reasons.append("宏观阶段与库存阶段冲突，行业结论已降级")
    # 数据延迟：信用数量口径明显滞后时必须在发布闸门显性标注
    q = ((axes.get("liquidity") or {}).get("quantity") or {})
    if q.get("stale"):
        reasons.append(
            f"信用数量口径滞后（社融存量同比截至 {q.get('sf_asof')}），当期以人民币贷款 TTM 同比为主")
    if (style or {}).get("coverage") is not None and (style or {}).get("coverage") < 0.5:
        reasons.append("风格可用信号不足一半，只显示证据不足")
    if not (budget or {}).get("available"):
        reasons.append("资产目标权重未落地")

    if core_bad:
        status, label = "stopped", f"证据不足，本期不判定（缺 {'、'.join(core_bad)}）"
    elif reasons:
        status, label = "degraded", "降级发布（弱结论）"
    else:
        status, label = "normal", "正常发布"

    return {"status": status, "label": label, "reasons": reasons,
            "core_missing": core_bad,
            "rule": "核心数据缺失即停止发布；存在重要代理、延迟或信号冲突时降级发布并降低参与度",
            "can_publish": status != "stopped"}


def verify_consistency(indicators, axes, budget, industry):
    """全站一致性校验：同一指标在不同卡片的值、方向、单位必须同源。"""
    issues = []

    def same(name, a, b, tol=1e-6):
        if a is None or b is None:
            return
        try:
            if abs(float(a) - float(b)) > tol:
                issues.append(f"{name} 数值不一致：{a} vs {b}")
        except (TypeError, ValueError):
            if str(a) != str(b):
                issues.append(f"{name} 取值不一致：{a} vs {b}")

    ind = indicators or {}
    # 工业增加值：指标字典 vs 增长轴
    same("工业增加值同比", (ind.get("iav") or {}).get("value"), (axes.get("growth") or {}).get("value"))
    # 螺纹钢：只允许一个值
    rb_ind = (ind.get("rb") or {}).get("value")
    rb_axis = ((axes.get("growth") or {}).get("votes") or {}).get("rb_price")
    same("螺纹钢", rb_ind, rb_axis, tol=0.5)
    # CPI / PPI：指标字典 vs 通胀轴
    same("CPI 同比", (ind.get("cpi") or {}).get("value"), ((axes.get("inflation") or {}).get("cpi") or {}).get("value"))
    same("PPI 同比", (ind.get("ppi") or {}).get("value"), ((axes.get("inflation") or {}).get("ppi") or {}).get("value"))
    # PMI
    same("制造业 PMI", (ind.get("pmi") or {}).get("value"), (axes.get("growth") or {}).get("pmi"))

    # 方向标签必须来自同一字段
    g = axes.get("growth") or {}
    if g.get("direction") == "improving" and g.get("ma3_change") is not None and g["ma3_change"] < 0:
        issues.append("增长轴方向为改善但 MA3 变化为负")

    # DR007：指标字典 vs 资金价格腿（含日期，避免拿隔日数据当本期）
    pr = ((axes.get("liquidity") or {}).get("price") or {})
    if pr.get("available"):
        same("DR007", (ind.get("dr007") or {}).get("value"), pr.get("value"), tol=0.011)
        if (ind.get("dr007") or {}).get("period") and pr.get("asof") and \
                str(ind["dr007"]["period"])[:10] != str(pr["asof"])[:10]:
            issues.append(f"DR007 日期不一致：{ind['dr007']['period']} vs {pr['asof']}")

    # 信用数量：投票口径必须指向 loan_ttm_yoy，且与流动性腿同值
    q = ((axes.get("liquidity") or {}).get("quantity") or {})
    if q.get("available"):
        same("人民币贷款 TTM 同比", (ind.get("loan_ttm_yoy") or {}).get("value"), q.get("loan_yoy"), tol=0.06)
        if (ind.get("credit_inc") or {}).get("monthly_display_only") is not True:
            issues.append("单月新增贷款未标记为仅展示，可能被误用于信用方向投票")

    # 单位一致性：同一 ID 的 unit 不得在字典与轴之间不同
    if (ind.get("iav") or {}).get("unit") not in (None, "%"):
        issues.append("工业增加值单位应为 %")

    # 权重复算
    if budget and budget.get("available"):
        rows = budget.get("rows") or []
        t = sum(r.get("target", 0) for r in rows)
        if rows and abs(t - 100) > 1.0:
            issues.append(f"目标权重合计 {t:.1f}%，应为 100%")
        for r in rows:
            exp = round(budget.get("total_pct", 0) * r.get("exec_w", 0) / 100, 1)
            if abs(exp - r.get("exposure", 0)) > 0.15:
                issues.append(f"{r.get('asset')} 实际暴露复算不符：{exp} vs {r.get('exposure')}")
        if sum(r.get("exec_w", 0) for r in rows) > 100.5:
            issues.append("执行权重合计超过 100%，破位减仓被重新归一化")
        # 破位资产不得超配基准
        for r in rows:
            if r.get("trend_broken") and r.get("exec_w", 0) > r.get("base", 0) + 0.05:
                issues.append(f"{r.get('asset')} 趋势破位但执行权重 {r['exec_w']}% 超过基准 {r['base']}%")

    return {"ok": not issues, "issues": issues,
            "checked": ["工业增加值", "螺纹钢", "CPI", "PPI", "PMI", "DR007",
                        "贷款 TTM 同比", "方向同源", "权重复算", "破位不超配"],
            "rule": "同一指标 ID 在不同卡片的值、日期、单位、方向必须一致；权重加总、实际暴露与破位封顶可复算"}


def build_erp(SER):
    erp = _map(SER, "erp")
    if not erp:
        return {"available": False, "note": "ERP 序列缺失"}
    ks = sorted(erp)
    vals = [erp[k] for k in ks]
    return {"available": True, "value": round(vals[-1], 2),
            "pctile": pctile(vals, vals[-1], 60), "asof": ks[-1],
            "series": [{"m": k, "v": round(v, 2)} for k, v in zip(ks[-48:], vals[-48:])],
            "note": "全 A 盈利收益率 − 10 年国债收益率；以当前 10Y 平移近似历史序列，保留形态与分位"}


# =====================================================================
# 主入口
# =====================================================================
def build(SER, industry=None):
    axes, octant, M, ctx = build_axes(SER)
    if axes is None:
        return {"available": False, "note": "月频序列不足，macro_v2 无法计算",
                "release": {"status": "stopped", "label": "数据不足，本期不判定", "reasons": ["月频序列不足"]}}
    months, MM = align_monthly(SER, ["iav", "ppi", "pmi"])
    inv = build_inventory(SER, MM, months)
    pos = build_position(SER, inv)
    pol = build_policy(SER)
    fac = build_factors(SER, MM)
    sty = build_style(SER)
    tr = build_trend(SER)
    erp = build_erp(SER)
    ind = build_indicators(SER, M, ctx["months"], ctx["price"], ctx["quantity"])
    budget = build_budget(fac, tr, pos)
    verdict = build_industry_verdict(industry, octant, inv)
    rel = build_release(axes, inv, pol, verdict, sty, budget)
    chk = verify_consistency(ind, axes, budget, verdict)

    # 行业原始明细保留（事件库表格要用），裁决结果挂在 verdict_block 下
    ind_merged = dict(industry or {})
    ind_merged["verdict_block"] = verdict
    if not industry:
        ind_merged = {"available": False, "note": "行业层未接入", "verdict_block": verdict}

    return {
        "available": True,
        "asof": months[-1],
        "release": rel,
        "indicators": ind,
        "checks": {"consistency": chk},
        "state": {"headline": ctx["headline"], "facts": ctx["facts"],
                  "credit_gate": ctx["quantity"], "stability": ctx["stability"]},
        "credit_gate": ctx["quantity"],
        "stability": ctx["stability"],
        "axes": axes,
        "octant": octant,
        "inventory": inv,
        "position": pos,
        "policy": pol,
        "factors": fac,
        "budget": budget,
        "style": sty,
        "trend": tr,
        "erp": erp,
        "industry": ind_merged,
        "industry_verdict": verdict,
    }


def main():
    with open(OUT, encoding="utf-8") as f:
        data = json.load(f)
    data["macro_v2"] = build(data.get("series") or {}, data.get("macro_v2", {}).get("industry"))
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    v = data["macro_v2"]
    if not v.get("available"):
        print("macro_v2 不可用：", v.get("note"))
        return
    print("卦限:", v["octant"]["id"], v["octant"]["name"], "进入", v["octant"]["since"])
    print("库存:", v["inventory"].get("stage"), v["inventory"].get("months_in"), "月")
    print("仓位:", v["position"].get("label"), "-", v["position"].get("reason"))
    print("政策:", v["policy"].get("index"), "分位", v["policy"].get("percentile"))
    print("六因子:", [(f["name"], f.get("score")) for f in v["factors"]])
    print("风格:", v["style"]["label"], v["style"]["score"], v["style"]["n_available"], "/9")
    print("趋势:", [(r["asset"], r.get("broken")) for r in v["trend"]["rows"]])
    print("ERP:", v["erp"].get("value"), v["erp"].get("pctile"))


if __name__ == "__main__":
    main()
