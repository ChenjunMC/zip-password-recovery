# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 打包配置: pyinstaller --noconfirm --clean zip_recover.spec

import os

block_cipher = None

# tkinterdnd2 自带各平台的 tkdnd 二进制，必须一并打包，否则拖拽在 exe 里会失效
datas = [
    ('wordlists/builtin_common.txt', 'wordlists'),
]
try:
    from PyInstaller.utils.hooks import collect_data_files
    datas += collect_data_files('tkinterdnd2')
except Exception as exc:  # 未安装 tkinterdnd2 时仍可构建，只是没有拖拽
    print('WARN: tkinterdnd2 数据未收集 ->', exc)

a = Analysis(
    ['zip_recover.py'],
    pathex=[os.path.abspath('.')],
    binaries=[],
    datas=datas,
    hiddenimports=['pyzipper', 'tkinterdnd2'],
    hookspath=[],
    runtime_hooks=[],
    excludes=['numpy', 'pandas', 'matplotlib', 'PIL', 'scipy'],
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='zip_recover',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,          # 无控制台窗口
    disable_windowed_traceback=False,
    icon=None,              # 有 .ico 图标时填入路径
)
