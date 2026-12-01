# -*- coding: utf-8 -*-
"""P23：服务端对抓数进程的成败判定。

判据在 JS 里（server.js 的 /api/refresh），所以属性测试交给 node 跑，
这里只负责调用并把输出转成人能读的失败信息。
"""
import os
import shutil
import subprocess

from .harness import prop

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(BASE, "tests", "js", "test_fetchstatus.js")


@prop("P23", "退出码 0 一律成功，非 0 一律带错误信息")
def p23_exit_status_property():
    node = shutil.which("node")
    if not node:
        raise AssertionError("找不到 node，P23 无法验证（这条属性不能跳过：它挡的是「抓数成功却报错」）")
    r = subprocess.run([node, SCRIPT], cwd=BASE, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, (r.stdout + r.stderr).strip()[:1500]
    assert "P23 通过" in r.stdout, "属性脚本没跑完：%s" % r.stdout[:400]


@prop("P23", "服务端确实调用统一判定，而不是自己写一套")
def p23_server_uses_shared_rule():
    src = open(os.path.join(BASE, "server.js"), encoding="utf-8").read()
    assert "statusFromExit" in src, "server.js 没有使用 lib/fetchstatus 的统一判定"
    assert "errBuf.trim() ||" not in src, "server.js 仍在内联拼错误信息"
