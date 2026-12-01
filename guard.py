# -*- coding: utf-8 -*-
"""数据管线护栏。

这些判定原先分别写死在 GitHub Actions 的 YAML 里和 fetch_data.py 的循环里，
既没法单测、也没法被属性测试覆盖，所以三次事故都是「改一次、只能挡一次」。
抽成纯函数后，对应属性写在 tests/test_guards.py。

历史事故：
  G1  境外 runner 只抓回 43 条里 19 条，仍用残缺数据覆盖旧快照 → 线上看板缺数据
      （修复见 c6e2498）
  G2  中国货币网 FrrHis 接口单次跨度超过约一个月返回 0 条，DR007 整条序列为空
      （修复见 01ed025：按月拉取）
"""
import calendar

SNAPSHOT_MIN_RATIO = 0.85   # 本次序列数低于上次的该比例即判定抓取不完整
DR_MAX_SPAN_DAYS = 31       # 货币网接口单次查询的安全跨度上限


def keep_old_snapshot(new_n, old_n, ratio=SNAPSHOT_MIN_RATIO):
    """抓取不完整时是否保留旧快照。

    宁可数据不更新，也不让线上变成一个缺数据的看板。
    旧快照不存在（old_n 为 0/None）时没有可比基准，只能接受本次结果。
    """
    try:
        new_n, old_n = int(new_n), int(old_n or 0)
    except (TypeError, ValueError):
        return False
    if old_n <= 0:
        return False
    return new_n < old_n * ratio


def dr_month_window(y, m):
    """货币网 FrrHis 的单次查询窗口：整月，起点固定在 1 号。

    跨度必须留在一个月内——接口对大跨度静默返回 0 条，不报错。
    """
    y, m = int(y), int(m)
    if not 1 <= m <= 12:
        raise ValueError("月份必须在 1–12 之间：%r" % (m,))
    last = calendar.monthrange(y, m)[1]
    return "%04d-%02d-01" % (y, m), "%04d-%02d-%02d" % (y, m, last)


def main(argv):
    """workflow 用：校验 data.json 的序列数是否够格覆盖旧快照。

    退出码 0 = 应保留旧快照（抓取不完整）；1 = 可以接受本次结果。
    """
    import json
    import sys

    if len(argv) < 2 or argv[0] != "verify":
        print("用法: python3 guard.py verify <data.json> <旧序列数>", file=sys.stderr)
        return 2
    path = argv[1]
    old_n = argv[2] if len(argv) > 2 else 0
    try:
        with open(path, encoding="utf-8") as f:
            new_n = len(json.load(f).get("series") or {})
    except Exception as e:                                    # 文件坏了也等于不完整
        print("读取失败：%s" % e)
        return 0
    keep = keep_old_snapshot(new_n, old_n)
    print("本次 %d 条，上次 %s 条，%s" % (new_n, old_n or "—",
                                        "判定不完整，保留旧快照" if keep else "判定完整"))
    return 0 if keep else 1


if __name__ == "__main__":
    import sys

    raise SystemExit(main(sys.argv[1:]))
