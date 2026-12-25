"""资源与数据目录定位。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from . import APP_ID


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_root() -> Path:
    """打包后资源位于 PyInstaller 的解包目录，开发时位于项目根目录。"""
    if is_frozen():
        base = getattr(sys, "_MEIPASS", None)
        if base:
            return Path(base)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def resource_path(*parts: str) -> Path:
    return resource_root().joinpath(*parts)


def data_dir() -> Path:
    """配置与日志目录；可用 CHRISTMAS_SNOW_DATA_DIR 覆盖（便于测试与便携使用）。"""
    override = os.environ.get("CHRISTMAS_SNOW_DATA_DIR", "").strip()
    if override:
        path = Path(override).expanduser()
    else:
        appdata = os.environ.get("APPDATA", "").strip()
        if appdata:
            path = Path(appdata) / APP_ID
        else:
            path = Path.home() / ".christmas_snow"
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_path() -> Path:
    return data_dir() / "config.json"


def log_dir() -> Path:
    path = data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path
