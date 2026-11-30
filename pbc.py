# -*- coding: utf-8 -*-
"""央行货币政策操作数据抓取（公开市场 / MLF / 各项工具月度投放）。

数据源全部为央行官网 pbc.gov.cn，不依赖第三方：
  1. 公开市场业务交易公告（日频）—— 每日逆回购/买断式操作量与利率
     https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125431/125475/
  2. 中央银行各项工具操作情况（月频）—— 各工具投放/回笼/净投放
     https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/5727710/
  3. 中期借贷便利招标公告（月频）—— MLF 操作量与期限
     https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125437/125446/

净投放 = 当日操作量 − 当日到期量。到期量不在公告里，由历史操作按「到期日 =
起息日 + 期限（自然日），遇非交易日顺延」自行推算，因此需要一段历史做回填。
"""
import json
import os
import re
from datetime import date, datetime, timedelta

import pandas as pd
import requests
from bs4 import BeautifulSoup

BASE = "https://www.pbc.gov.cn"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"}

COL_OMO = "/zhengcehuobisi/125207/125213/125431/125475"
COL_TOOLS = "/zhengcehuobisi/125207/125213/5727710"
COL_MLF = "/zhengcehuobisi/125207/125213/125437/125446"

# 期限文本 → 自然日
TERM_DAYS = {"隔夜": 1, "1天": 1, "7天": 7, "14天": 14, "21天": 21, "28天": 28,
             "63天": 63, "91天": 91, "3个月": 91, "6个月": 182, "1年": 365}

_CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "omo_cache.json")


def _get(url, timeout=25):
    r = requests.get(url, headers=UA, timeout=timeout)
    r.encoding = "utf-8"
    r.raise_for_status()
    return r.text


def _text(html, _id="zoom"):
    """返回 (正文文字, 正文节点)。表格一律在正文节点内找，避免把导航表格当成数据。"""
    soup = BeautifulSoup(html, "html.parser")
    box = soup.find(id=_id) or soup.find(class_="content") or soup
    txt = box.get_text("\n")
    return "\n".join(l.strip() for l in txt.splitlines() if l.strip()), box


def _id_date(href):
    m = re.search(r"/(\d{14,})/", href)
    if not m:
        return None
    s = m.group(1)
    try:
        return date(int(s[:4]), int(s[4:6]), int(s[6:8])).isoformat()
    except ValueError:
        return None


def list_column(col, pages=6, pattern=None):
    """读栏目列表页，返回 [(标题, 完整链接)]，按发布时间倒序。

    央行栏目的翻页是 /<col>/<栏目号>-<页码>.html（页码从 2 开始），
    页码上限写在「尾页」链接里，这里直接读出来，避免猜。
    """
    out, seen = [], set()
    root = col if col.startswith("http") else BASE + col
    try:
        first = _get(root + "/index.html")
    except Exception:
        return []

    tmpl, last_page = None, 1
    m = re.search(r'tagname="([^"]*?)-(\d+)\.html"', first)
    if m:
        prefix = m.group(1)
        nums = [int(x) for x in re.findall(re.escape(prefix) + r"-(\d+)\.html", first)]
        if nums:
            tmpl, last_page = prefix + "-%d.html", max(nums)

    page_urls = [root + "/index.html"]
    if tmpl:
        for n in range(2, min(last_page, pages) + 1):
            page_urls.append(BASE + tmpl % n if tmpl.startswith("/") else tmpl % n)

    for i, url in enumerate(page_urls):
        try:
            html = first if i == 0 else _get(url)
        except Exception:
            break
        soup = BeautifulSoup(html, "html.parser")
        got = 0
        for a in soup.find_all("a", href=True):
            h, t = a["href"], a.get_text(strip=True)
            if not re.search(r"/\d{14,}/", h) or h in seen:
                continue
            if not t or (pattern and not re.search(pattern, t)):
                continue
            seen.add(h)
            out.append((t, h if h.startswith("http") else BASE + h))
            got += 1
        if got == 0:
            break
    return out


def parse_omo(html, day):
    """解析一期公开市场业务交易公告，返回操作列表。"""
    txt, box = _text(html)
    flat = re.sub(r"\s+", "", txt)

    ops = []
    # 分句，每句只对应一种操作
    for sent in re.split(r"[。；]", flat):
        if "逆回购" not in sent and "国库现金" not in sent:
            continue
        # 操作量为零的日子
        if "操作量为零" in sent:
            m = re.search(r"(\d+天|隔夜)期?逆回购操作量为零", sent)
            if m:
                ops.append({"date": day, "term": m.group(1), "days": TERM_DAYS.get(m.group(1).rstrip("期"), 7),
                            "amount": 0.0, "rate": None, "kind": "逆回购"})
            continue
        m = re.search(r"开展了?(\d+(?:\.\d+)?)亿元(.{0,8}?)逆回购", sent)
        if not m:
            m2 = re.search(r"(\d+(?:\.\d+)?)亿元(.{0,8}?)逆回购", sent)
            m = m2
        if not m:
            continue
        amt = float(m.group(1))
        seg = m.group(2)
        if "买断式" in seg or "买断式" in sent:
            kind = "买断式逆回购"
            md = re.search(r"期限(?:为)?(\d+个月|\d+天|1年)", sent)
            term = md.group(1) if md else "3个月"
        else:
            kind = "逆回购"
            term = None
            for k in ("隔夜", "7天", "14天", "21天", "28天", "63天", "91天"):
                if k in seg or k in sent[:60]:
                    term = k
                    break
            term = term or "7天"
        ops.append({"date": day, "term": term, "days": TERM_DAYS.get(term, 7),
                    "amount": amt, "rate": None, "kind": kind})

    # 利率：从表格里逐行取（表格形如 期限 | 操作利率 | 投标量 | 中标量）
    rates = []
    for tb in box.find_all("table"):
        for tr in tb.find_all("tr"):
            cells = [c.get_text("", strip=True) for c in tr.find_all(["td", "th"])]
            joined = "".join(cells)
            rm = re.search(r"(\d\.\d{1,2})%", joined)
            if rm:
                rates.append((joined, float(rm.group(1))))
    if rates and ops:
        # 行内出现的期限关键字与操作对应，取不到就按顺序兜底
        for op in ops:
            for joined, v in rates:
                if op["term"] in joined:
                    op["rate"] = v
                    break
        for op in ops:
            if op["rate"] is None and len(rates) == 1:
                op["rate"] = rates[0][1]

    # 同日同期限合并（极少数公告分两笔）
    merged = {}
    for op in ops:
        k = (op["date"], op["term"], op["kind"])
        if k in merged:
            merged[k]["amount"] += op["amount"]
            merged[k]["rate"] = merged[k]["rate"] or op["rate"]
        else:
            merged[k] = dict(op)
    return list(merged.values())


def load_cache():
    if os.path.isfile(_CACHE):
        try:
            with open(_CACHE, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_cache(c):
    try:
        with open(_CACHE, "w", encoding="utf-8") as f:
            json.dump(c, f, ensure_ascii=False, sort_keys=True)
    except Exception:
        pass


def collect_omo(need_days=200, max_pages=14):
    """回填并增量更新日频操作缓存，返回 {日期: [操作]}。"""
    cache = load_cache()
    items = list_column(COL_OMO, pages=max_pages, pattern=r"公开市场业务交易公告")
    cutoff = (date.today() - timedelta(days=int(need_days * 1.9) + 30)).isoformat()
    fetched = 0
    for title, url in items:
        day = _id_date(url)
        if not day or day < cutoff:
            continue
        if day in cache:
            continue
        try:
            ops = parse_omo(_get(url), day)
        except Exception:
            continue
        cache[day] = ops
        fetched += 1
        if fetched >= 260:
            break
    if fetched:
        save_cache(cache)
    return cache


def build_net(cache, trade_days=None):
    """由操作明细推算每日到期与净投放。trade_days 为交易日集合（str）。"""
    rows = []
    for day, ops in cache.items():
        for op in ops:
            rows.append(op)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"])
    df["maturity"] = df.apply(lambda r: r["date"] + pd.Timedelta(days=int(r["days"])), axis=1)

    def roll(d):
        """到期日遇非交易日顺延到下一交易日。"""
        if trade_days:
            for _ in range(12):
                s = d.date().isoformat()
                if s in trade_days:
                    return d
                d = d + pd.Timedelta(days=1)
            return d
        while d.weekday() >= 5:
            d = d + pd.Timedelta(days=1)
        return d

    df["maturity"] = df["maturity"].apply(roll)
    inj = df.groupby("date")["amount"].sum()
    mat = df.groupby("maturity")["amount"].sum()
    idx = sorted(set(inj.index) | set(mat.index))
    out = pd.DataFrame(index=pd.DatetimeIndex(idx))
    out["inject"] = inj.reindex(out.index).fillna(0.0)
    out["mature"] = mat.reindex(out.index).fillna(0.0)
    out["net"] = out["inject"] - out["mature"]
    # 分项
    for term in ["隔夜", "7天", "14天"]:
        s = df[df["term"] == term].groupby("date")["amount"].sum()
        out["op_" + term] = s.reindex(out.index).fillna(0.0)
    r7 = df[(df["term"] == "7天") & df["rate"].notna()].sort_values("date")
    out["rate_7d"] = None
    if len(r7):
        ser = r7.set_index("date")["rate"]
        out["rate_7d"] = ser.reindex(out.index).ffill()
    out = out.sort_index()
    # 最后一天之后没有公告，那天的「到期」还没发生，不能算进去
    if len(cache):
        last = pd.Timestamp(max(cache))
        out = out[out.index <= last]
    return out


def _parse_tools(html, title):
    """解析一期「中央银行各项工具操作情况」表。工具类型列有 rowspan，按行继承。"""
    txt, box = _text(html)
    rows, group = [], ""

    def num(x):
        x = x.replace(",", "").strip()
        try:
            return float(x)
        except ValueError:
            return None

    for tb in box.find_all("table"):
        for tr in tb.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
            if len(cells) < 4 or cells[0] == "工具类型":
                continue
            if len(cells) >= 5:
                group, tool, vals = cells[0], cells[1], cells[2:5]
            else:
                tool, vals = cells[0], cells[1:4]
            v = [num(x) for x in vals]
            if all(x is None for x in v):
                continue
            rows.append({"group": group, "tool": tool,
                         "inject": v[0], "drain": v[1], "net": v[2]})
    m = re.search(r"(\d{4})年(\d{1,2})月", title)
    return {"month": "%s-%02d" % (m.group(1), int(m.group(2))) if m else None,
            "title": title, "rows": rows, "src": "中国人民银行"}


def latest_tools():
    """最近一期「中央银行各项工具操作情况」表。"""
    items = list_column(COL_TOOLS, pages=2, pattern=r"各项工具流动性投放情况")
    if not items:
        return None
    title, url = items[0]
    return _parse_tools(_get(url), title)


def tools_history(months=14):
    """近若干期的各工具投放/回笼/净投放，用于月度序列。"""
    items = list_column(COL_TOOLS, pages=2, pattern=r"各项工具流动性投放情况")
    out = []
    for title, url in items[:months]:
        try:
            t = _parse_tools(_get(url), title)
        except Exception:
            continue
        if t.get("rows"):
            out.append(t)
    out.sort(key=lambda x: x.get("month") or "")
    return out


def latest_mlf():
    """最近一期 MLF 招标公告：操作量、期限、日期。"""
    items = list_column(COL_MLF, pages=2, pattern=r"中期借贷便利招标公告")
    if not items:
        return None
    out = []
    for title, url in items[:6]:
        day = _id_date(url)
        try:
            txt, _ = _text(_get(url))
        except Exception:
            continue
        flat = re.sub(r"\s+", "", txt)
        m = re.search(r"(\d+(?:\.\d+)?)亿元MLF操作", flat) or re.search(r"开展(\d+(?:\.\d+)?)亿元", flat)
        md = re.search(r"期限为?(1年期|6个月|3个月)", flat)
        out.append({"date": day, "title": title,
                    "amount": float(m.group(1)) if m else None,
                    "term": md.group(1) if md else None})
    if not out:
        return None
    return {"latest": out[0], "history": out}
