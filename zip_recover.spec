# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 打包配置: pyinstaller --noconfirm --clean zip_recover.spec

import os

block_cipher = None

a = Analysis(
    ['zip_recover.py'],
    pathex=[os.path.abspath('.')],
    binaries=[],
    datas=[
        ('wordlists/builtin_common.txt', 'wordlists'),
    ],
    hiddenimports=['pyzipper'],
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
