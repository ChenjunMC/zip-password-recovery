# -*- coding: utf-8 -*-
"""无头 GUI 冒烟测试：验证拖拽注册与拖入 ZIP / TXT 的处理链路。

用 xvfb-run 运行：xvfb-run -a python3.11 tools/gui_smoke.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import zip_recover as zr


class FakeEvent:
    def __init__(self, data):
        self.data = data


def main():
    assert zr.HAS_DND, "tkinterdnd2 未生效，拖拽功能不可用"

    root = zr.create_root()
    root.withdraw()
    app = zr.App(root)
    root.update()

    sample = os.path.join(ROOT, "samples", "zipcrypto_abc.zip")
    dict_file = os.path.join(ROOT, "samples", "dict2.txt")
    assert os.path.isfile(sample), sample
    assert os.path.isfile(dict_file), dict_file

    # 1) 拖入 ZIP：应自动解析并回填
    app._on_drop(FakeEvent("{%s}" % sample))
    root.update()
    assert app.zip_path == sample, "zip_path 未更新: %r" % app.zip_path
    assert os.path.basename(sample) in app.var_path.get()
    info = app.var_info.get()
    assert "加密类型" in info, info
    print("[PASS] 拖入 ZIP -> %s" % info)

    # 2) 拖入 TXT：应作为字典载入并切到字典页
    app._on_drop(FakeEvent("{%s}" % dict_file))
    root.update()
    assert app.var_dict.get() == dict_file, app.var_dict.get()
    print("[PASS] 拖入 TXT -> 字典 = %s" % os.path.basename(app.var_dict.get()))

    # 3) 拖入不支持的类型：应有提示而不是崩溃（用 monkeypatch 拦截弹窗）
    shown = {}
    zr.messagebox.showinfo = lambda t, m, **k: shown.update(t=t, m=m)
    app._on_drop(FakeEvent("{%s}" % __file__))
    root.update()
    assert shown.get("t") == "不支持的文件", shown
    print("[PASS] 拖入不支持类型 -> 弹窗: %s" % shown["t"])

    # 4) 拖拽进入/离开的提示切换
    app._on_drag_enter(None)
    assert "松开鼠标" in app.var_info.get()
    app._on_drag_leave(None)
    assert "松开鼠标" not in app.var_info.get()
    print("[PASS] 拖拽进/出提示正常")

    # 5) 命令行参数（拖到 exe 图标上启动）
    assert zr._initial_target_from_argv(["--flag", sample]) == sample
    assert zr._initial_target_from_argv(["/nonexistent/a.zip"]) is None
    print("[PASS] 命令行参数解析正常")

    print("registered widgets:", sum(1 for _ in app._walk_widgets(root)))
    root.destroy()
    print("ALL GUI CHECKS PASSED")


if __name__ == "__main__":
    main()
