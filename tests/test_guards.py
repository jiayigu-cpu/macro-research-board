# -*- coding: utf-8 -*-
"""P24 / P25：抓数管线的两道护栏。

这两条 bug 的共同点是「发生在自动任务里」——本地跑一次看不出来，只有线上
少了一半数据时才会发现。所以它们的属性必须能在不联网的情况下跑。
"""
import datetime
import os

import guard
from hypothesis import given, strategies as st

from .harness import prop


# ---------------------------------------------------------------------
# P24 残缺快照不许覆盖
# ---------------------------------------------------------------------
@prop("P24", "低于阈值必须保留旧快照，高于阈值必须接受")
@given(old=st.integers(min_value=1, max_value=200),
       new=st.integers(min_value=0, max_value=200),
       ratio=st.floats(min_value=0.5, max_value=1.0))
def p24_threshold(old, new, ratio):
    keep = guard.keep_old_snapshot(new, old, ratio)
    assert keep == (new < old * ratio), \
        "old=%d new=%d ratio=%.2f → %r" % (old, new, ratio, keep)


@prop("P24", "结果对本次序列数单调：抓得越多越不触发保留")
@given(old=st.integers(min_value=1, max_value=200),
       a=st.integers(min_value=0, max_value=200),
       b=st.integers(min_value=0, max_value=200))
def p24_monotone(old, a, b):
    lo, hi = min(a, b), max(a, b)
    if guard.keep_old_snapshot(hi, old):
        assert guard.keep_old_snapshot(lo, old), "抓得多的反而被判不完整"


@prop("P24", "没有旧基准时只能接受本次结果")
@given(new=st.integers(min_value=0, max_value=50),
       old=st.one_of(st.none(), st.just(0), st.just(""), st.just("abc")))
def p24_no_baseline(new, old):
    assert guard.keep_old_snapshot(new, old) is False, \
        "旧快照不可用时不该拦下本次结果（old=%r）" % (old,)


@prop("P24", "坏输入不抛异常，也不误拦")
@given(new=st.one_of(st.none(), st.just(""), st.just("x")),
       old=st.integers(min_value=0, max_value=100))
def p24_bad_input(new, old):
    assert guard.keep_old_snapshot(new, old) is False


# ---------------------------------------------------------------------
# P25 货币网查询窗口
# ---------------------------------------------------------------------
@prop("P25", "任意年月的查询窗口都不超过 31 天，且从 1 号开始")
@given(y=st.integers(min_value=2000, max_value=2100),
       m=st.integers(min_value=1, max_value=12))
def p25_window_span(y, m):
    start, end = guard.dr_month_window(y, m)
    d0 = datetime.date.fromisoformat(start)
    d1 = datetime.date.fromisoformat(end)
    span = (d1 - d0).days + 1
    assert d0.day == 1, "窗口必须从 1 号开始：%s" % start
    assert span <= guard.DR_MAX_SPAN_DAYS, "%s 的窗口跨度 %d 天，接口会返回空" % (m, span)
    assert span <= 31
    assert d1.year == y and d1.month == m, "窗口越月了：%s ~ %s" % (start, end)


@prop("P25", "非法月份直接报错，不静默生成空窗口")
@given(y=st.integers(min_value=2000, max_value=2100),
       m=st.one_of(st.integers(min_value=-5, max_value=0),
                   st.integers(min_value=13, max_value=30)))
def p25_bad_month(y, m):
    try:
        guard.dr_month_window(y, m)
    except ValueError:
        return
    raise AssertionError("月份 %d 应被拒绝" % m)


@prop("P25", "闰年二月窗口覆盖 29 天")
def p25_leap_february():
    start, end = guard.dr_month_window(2028, 2)
    assert (start, end) == ("2028-02-01", "2028-02-29")


@prop("P24", "workflow 里的阈值必须与 guard.py 一致")
def p24_workflow_threshold_in_sync():
    """CI 的门槛写在 YAML 里（改它需要 workflow 权限的 token，暂未收敛到 guard.py）。

    两边一旦各改各的，测试全绿而线上行为变了。所以这里直接读 YAML 对账：
    阈值数字必须与 SNAPSHOT_MIN_RATIO 对得上，且仍然只在抓取不完整时回滚快照。
    """
    import io
    import re
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        ".github", "workflows", "refresh.yml")
    src = io.open(path, encoding="utf-8").read()

    m = re.search(r"OLD \* (\d+) / 100", src)
    assert m, "workflow 里找不到完整性门槛的判定，规则可能被删掉了"
    pct, want = int(m.group(1)), round(guard.SNAPSHOT_MIN_RATIO * 100)
    assert pct == want, "YAML 阈值 %d%% 与 guard.SNAPSHOT_MIN_RATIO 的 %d%% 不一致" % (pct, want)

    assert "git checkout -- data.json public/data.json" in src, \
        "判定不完整后必须回滚快照，否则残缺数据照样提交"
