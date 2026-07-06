# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['mc_backup_guard.py'],
    pathex=[],
    binaries=[],
    datas=[('mc_icon.ico', '.'), ('bg_dirt.png', '.'), ('bg_stone.png', '.'), ('btn_normal.png', '.'), ('btn_hover.png', '.'), ('progress_bg.png', '.'), ('progress_fill.png', '.'), ('icon_grass.png', '.')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='MCBackupGuard',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['mc_icon.ico'],
)
