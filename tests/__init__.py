# -*- coding: utf-8 -*-
"""宏观看板的属性测试包。

每个已修 bug 对应至少一条属性（tests/bugs.py 是登记表，test_meta.py 强制对账）。
运行：python3 run_props.py
"""
from hypothesis import HealthCheck, settings

# derandomize：让失败可复现（同一份代码的失败样本固定），CI 里不会「这次过下次挂」。
# deadline=None：这里测的是判定逻辑，不是性能，慢一点不算失败。
settings.register_profile(
    "macro",
    max_examples=150,
    deadline=None,
    derandomize=True,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.filter_too_much],
)
settings.load_profile("macro")
