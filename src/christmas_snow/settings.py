"""JSON 配置持久化（原子写入，损坏时自动回退默认值）。"""
from __future__ import annotations

import json
import os
from copy import deepcopy
from pathlib import Path
from typing import Any

from .paths import config_path

DEFAULTS: dict[str, Any] = {
    "volume": 72,
    "muted": False,
    "snow_enabled": True,
    "snow_density": "normal",
    "playlist": [],
    "track_index": 0,
    "panel_x": None,
    "panel_y": None,
    "last_music_dir": "",
}

DENSITIES = ("light", "normal", "heavy")


class SettingsStore:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path is not None else config_path()
        self.data: dict[str, Any] = deepcopy(DEFAULTS)
        self.load()

    def load(self) -> None:
        data = deepcopy(DEFAULTS)
        try:
            if self.path.exists():
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    data = self._sanitize(raw)
        except (OSError, ValueError, TypeError):
            data = deepcopy(DEFAULTS)
        self.data = data

    @staticmethod
    def _sanitize(raw: dict[str, Any]) -> dict[str, Any]:
        out = deepcopy(DEFAULTS)
        vol = raw.get("volume", DEFAULTS["volume"])
        if isinstance(vol, (int, float)) and not isinstance(vol, bool):
            out["volume"] = max(0, min(100, int(round(vol))))
        for key in ("muted", "snow_enabled"):
            if isinstance(raw.get(key), bool):
                out[key] = raw[key]
        dens = raw.get("snow_density")
        if dens in DENSITIES:
            out["snow_density"] = dens
        pl = raw.get("playlist")
        if isinstance(pl, list):
            out["playlist"] = [str(p) for p in pl if isinstance(p, str) and p.strip()][:500]
        idx = raw.get("track_index")
        if isinstance(idx, int) and not isinstance(idx, bool) and idx >= 0:
            out["track_index"] = idx
        for key in ("panel_x", "panel_y"):
            val = raw.get(key)
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                out[key] = int(val)
            else:
                out[key] = None
        last_dir = raw.get("last_music_dir")
        out["last_music_dir"] = last_dir if isinstance(last_dir, str) else ""
        return out

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, DEFAULTS.get(key, default))

    def set(self, key: str, value: Any) -> None:
        self.data[key] = value

    def update(self, **kwargs: Any) -> None:
        self.data.update(kwargs)

    def save(self) -> bool:
        """原子写入，避免异常退出时配置文件损坏。"""
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)
            return True
        except OSError:
            try:
                if tmp.exists():
                    tmp.unlink()
            except OSError:
                pass
            return False
