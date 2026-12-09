# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 打包配置
#
#   pyinstaller --noconfirm --clean zip_recover.spec               # 单文件 exe
#   ZR_ONEDIR=1 pyinstaller --noconfirm --clean zip_recover.spec  # 免安装文件夹
#
# 两种产物都给，是因为它们触发安全提示的程度不同：
# 单文件版每次启动都要把自己解压到 %TEMP%\_MEIxxxx，这个「落地再执行」的
# 行为和很多下载器木马一致，杀软启发式更容易盯上它；文件夹版直接跑，
# 误报率明显更低，启动也快得多（省掉每次解压十几 MB）。

import os

# 关掉 UPX 是有意为之：UPX 压缩过的可执行文件是被杀软误报的重灾区，
# 大量恶意样本靠 UPX 藏身，启发式模型对 UPX 特征几乎是负分。
# 代价只是体积大几 MB，换来少几次拦截，值得。
ONEDIR = os.environ.get("ZR_ONEDIR") == "1"

datas = [
    ("wordlists/builtin_common.txt", "wordlists"),
    ("assets/app.ico", "assets"),
]
try:
    from PyInstaller.utils.hooks import collect_data_files
    datas += collect_data_files("tkinterdnd2")
except Exception as exc:  # 未安装 tkinterdnd2 时仍可构建，只是没有拖拽
    print("WARN: tkinterdnd2 数据未收集 ->", exc)

a = Analysis(
    ["zip_recover.py"],
    pathex=[os.path.abspath(".")],
    binaries=[],
    datas=datas,
    hiddenimports=["pyzipper", "tkinterdnd2"],
    hookspath=[],
    runtime_hooks=[],
    excludes=["numpy", "pandas", "matplotlib", "PIL", "scipy", "pytest"],
    noarchive=False,
)

pyz = PYZ(a.pure)

EXE_KWARGS = dict(
    name="zip_recover",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,              # 见文件头说明：宁可大一点也不要 UPX 特征
    console=False,          # 无控制台窗口
    disable_windowed_traceback=False,
    icon="assets/app.ico",
    version="version_info.txt",
    manifest="app.manifest",
)

if ONEDIR:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **EXE_KWARGS)
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        name="zip_recover",
    )
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], **EXE_KWARGS)
