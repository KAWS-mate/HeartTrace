# -*- mode: python ; coding: utf-8 -*-
r"""PyInstaller one-directory packaging for HeartTrace.

Build with:
    .\.venv\Scripts\python.exe -m PyInstaller packaging\hearttrace.spec --noconfirm --clean

We intentionally use a one-directory layout (rather than --onefile):
startup is faster, Windows Bluetooth/winrt native modules are easier to inspect,
and application data is stored under %LOCALAPPDATA% instead of next to the exe.
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
ASSETS = ROOT / "assets" / "icons"

hiddenimports = collect_submodules("winrt") + [
    "bleak.backends.winrt.client",
    "bleak.backends.winrt.scanner",
]

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[
        (str(ROOT / "VERSION"), "."),
        (str(ASSETS / "hearttrace.ico"), "assets/icons"),
        (str(ASSETS / "hearttrace.png"), "assets/icons"),
        (str(ASSETS / "hearttrace-256.png"), "assets/icons"),
    ],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy", "pandas"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="HeartTrace",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ASSETS / "hearttrace.ico"),
    version=str(ROOT / "packaging" / "version_info.txt"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="HeartTrace",
)
