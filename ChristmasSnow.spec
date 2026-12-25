# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：生成单文件圣诞雪夜.exe。

打包命令（在本项目根目录执行）：
    .venv/Scripts/python.exe -m PyInstaller --noconfirm --clean ChristmasSnow.spec
"""
from pathlib import Path

from PyInstaller.utils.hooks import collect_dynamic_libs

ROOT = Path(SPECPATH).resolve()
SRC = ROOT / "src"

# --- 资源文件：歌曲、歌单清单、图标 ---
datas = [(str(ROOT / "assets"), "assets")]

# --- QtMultimedia 的 FFmpeg 后端动态库（PyInstaller 默认钩子不会自动收集）---
binaries = []
for _src, _dest in collect_dynamic_libs("PySide6"):
    _base = Path(_src).name.lower()
    if _base.startswith(("avcodec", "avformat", "avutil", "swresample", "swscale")):
        # 放在解包根目录（与 exe / Qt6Multimedia.dll 同级），确保插件能按默认搜索路径找到
        binaries.append((_src, "."))

# 仅保留实际用到的 Qt 模块，排除体积巨大且无关的绑定，减小可执行文件体积
excludes = [
    "tkinter",
    "unittest",
    "pydoc",
    "doctest",
    "numpy",
    "PIL",
    "imageio",
    "imageio_ffmpeg",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtQuickControls2",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "PySide6.QtSvg",
    "PySide6.QtSvgWidgets",
    "PySide6.QtPrintSupport",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtXml",
    "PySide6.QtDBus",
    "PySide6.QtDesigner",
    "PySide6.QtHelp",
    "PySide6.QtUiTools",
    "PySide6.QtBluetooth",
    "PySide6.QtNfc",
    "PySide6.QtPositioning",
    "PySide6.QtLocation",
    "PySide6.QtSerialPort",
    "PySide6.QtSensors",
    "PySide6.QtWebChannel",
    "PySide6.QtWebSockets",
    "PySide6.QtHttpServer",
    "PySide6.QtSpatialAudio",
    "PySide6.QtTextToSpeech",
    "PySide6.QtStateMachine",
    "PySide6.QtScxml",
    "PySide6.QtRemoteObjects",
    "PySide6.QtMultimediaWidgets",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DAnimation",
    "PySide6.Qt3DExtras",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtGraphs",
    "PySide6.QtNetworkAuth",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
]

a = Analysis(
    [str(ROOT / "run.py")],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=1,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="ChristmasSnow",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "assets" / "icon" / "app.ico"),
    version=str(ROOT / "tools" / "version_info.txt"),
)
