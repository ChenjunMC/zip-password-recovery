# -*- coding: utf-8 -*-
"""构建产物自检。

打包配置里任何一项（图标 / 版本资源 / 清单 / 关 UPX）失效都不会让构建报错，
但会静默地把误报风险带回来，所以在 CI 里直接翻二进制验证。

用法：
    python tools/verify_exe.py dist/onefile/zip_recover.exe --mode onefile
    python tools/verify_exe.py dist/onedir/zip_recover/zip_recover.exe --mode onedir
"""

import argparse
import os
import sys


BINARY_SUFFIX = (".dll", ".so", ".dylib")
SCRIPT_SUFFIX = (".tcl", ".tk")


def fail(msg):
    print("ERROR: %s" % msg)
    sys.exit(1)


def read_pe(path):
    with open(path, "rb") as f:
        return f.read()


def check_pe_metadata(exe, version):
    data = read_pe(exe)
    print("exe 体积: %.1f MB" % (len(data) / 1024 / 1024))

    # 1) UPX 节名。PyInstaller 开着 upx=True 时会出现 UPX0/UPX1 节，
    #    这是杀软启发式最敏感的特征之一。
    for tag in (b"UPX0", b"UPX1", b"UPX!"):
        if tag in data:
            fail("检测到 UPX 特征 %s：upx 未关闭，误报风险高" % tag.decode())

    # 2) 自定义清单。asInvoker 缺失时 Windows 可能按兼容模式猜执行级别。
    if b"asInvoker" not in data:
        fail("清单未写入 asInvoker")
    if b"ChenjunMC.ZipPasswordRecovery" not in data:
        fail("自定义清单未生效（找不到 assemblyIdentity）")

    # 3) 版本资源。字符串资源以 UTF-16LE 存放。
    if version.encode("utf-16-le") not in data:
        fail("版本资源缺失：找不到 %s" % version)
    # 版本资源里的字符串以 UTF-16LE 存放，不能按 ASCII 搜
    if "ChenjunMC".encode("utf-16-le") not in data:
        fail("版本资源里没有 CompanyName")

    print("PE 元数据 OK：无 UPX / asInvoker / 版本资源齐全")


def check_onefile(exe):
    from PyInstaller.archive.readers import CArchiveReader

    archive = CArchiveReader(exe)
    toc = archive.toc
    names = list(toc.keys()) if hasattr(toc, "keys") else [t[0] for t in toc]
    hits = [n for n in names if "tkdnd" in n.lower()]
    # tkdnd 的二进制在各平台命名不同（win 上常带 lib 前缀），
    # 只按 "tkdnd*.dll" 匹配会漏，这里统一按「路径含 tkdnd + 二进制后缀」判断
    dlls = [n for n in hits if n.lower().endswith(BINARY_SUFFIX)]
    print("归档条目: %d，tkdnd 相关: %d（dll %d）" % (len(names), len(hits), len(dlls)))
    for n in hits[:5]:
        print("   ", n)
    if not hits or not dlls:
        fail("tkdnd 未打包，exe 中的拖拽会静默失效")
    if not any("app.ico" in n.lower().replace("\\", "/") for n in names):
        print("WARN: 归档里没有 assets/app.ico，窗口图标会退回默认")


def check_onedir(exe, version):
    root = os.path.dirname(exe)
    internal = os.path.join(root, "_internal")
    if not os.path.isdir(internal):
        fail("onedir 缺少 _internal 目录：%s" % root)

    hits = []
    for dirpath, _dirnames, filenames in os.walk(internal):
        for fn in filenames:
            full = os.path.join(dirpath, fn)
            if "tkdnd" in full.lower():
                hits.append(full)
    dlls = [p for p in hits if p.lower().endswith(BINARY_SUFFIX)]
    scripts = [p for p in hits if p.lower().endswith(SCRIPT_SUFFIX)]
    print("onedir: tkdnd 相关 %d 个，二进制 %d 个，tcl %d 个" % (len(hits), len(dlls), len(scripts)))
    for p in dlls[:4]:
        print("   ", os.path.relpath(p, root))
    if not dlls or not scripts:
        fail("onedir 里 tkdnd 不完整，拖拽会失效")

    ico = os.path.join(internal, "assets", "app.ico")
    if not os.path.exists(ico):
        print("WARN: _internal/assets/app.ico 缺失，窗口图标会退回默认")

    wordlist = os.path.join(internal, "wordlists", "builtin_common.txt")
    if not os.path.exists(wordlist):
        fail("内置字典未打包")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("exe")
    ap.add_argument("--mode", choices=("onefile", "onedir"), default="onefile")
    ap.add_argument("--version", default="1.5.0.0")
    args = ap.parse_args()

    if not os.path.exists(args.exe):
        fail("找不到产物：%s" % args.exe)

    check_pe_metadata(args.exe, args.version)
    if args.mode == "onefile":
        check_onefile(args.exe)
    else:
        check_onedir(args.exe, args.version)
    print("产物自检通过：%s" % args.exe)


if __name__ == "__main__":
    main()
