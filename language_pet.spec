# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ["src/qt_desk_pet.py"],
    pathex=[".", "src"],
    binaries=[],
    datas=[],
    hiddenimports=["pyperclip"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["AppKit", "Foundation", "objc", "PyObjCTools"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LanguagePet",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    name="LanguagePet",
)
