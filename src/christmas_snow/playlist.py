"""歌单模型：内置圣诞歌曲与用户本地歌曲。"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .paths import resource_path

AUDIO_EXTENSIONS = (".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".wma", ".opus")
AUDIO_FILTER = "音频文件 (" + " ".join(f"*{ext}" for ext in AUDIO_EXTENSIONS) + ");;所有文件 (*.*)"
MAX_TITLE_LEN = 64


@dataclass(frozen=True)
class Track:
    path: str
    title: str
    mood: str = "本地歌曲"
    builtin: bool = False


def is_audio_file(path: str | Path) -> bool:
    p = Path(path)
    return p.suffix.lower() in AUDIO_EXTENSIONS and p.is_file()


def title_from_filename(path: str | Path) -> str:
    stem = Path(path).stem
    stem = stem.replace("_", " ").replace(".", " ")
    stem = re.sub(r"^\s*\d{1,3}\s*[-–—.)\]]?\s*", "", stem)
    stem = re.sub(r"\s+", " ", stem).strip(" -–—_")
    if not stem:
        stem = Path(path).stem or "未命名歌曲"
    if len(stem) > MAX_TITLE_LEN:
        stem = stem[: MAX_TITLE_LEN - 1].rstrip() + "…"
    return stem


def bundled_song_dir() -> Path:
    return resource_path("assets", "songs")


def load_bundled_tracks(song_dir: Path | None = None) -> list[Track]:
    """读取随程序分发的内置歌曲；清单缺失时退化为扫描目录。"""
    folder = Path(song_dir) if song_dir is not None else bundled_song_dir()
    tracks: list[Track] = []
    manifest = folder / "manifest.json"
    if manifest.is_file():
        try:
            raw = json.loads(manifest.read_text(encoding="utf-8"))
            entries = raw.get("tracks", []) if isinstance(raw, dict) else []
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                file_name = entry.get("file")
                if not isinstance(file_name, str):
                    continue
                audio = folder / file_name
                if not is_audio_file(audio):
                    continue
                title = str(entry.get("title") or title_from_filename(audio)).strip()[:MAX_TITLE_LEN]
                mood = str(entry.get("mood") or "内置精选").strip()[:24]
                tracks.append(Track(str(audio.resolve()), title, mood, True))
        except (OSError, ValueError):
            tracks = []
    if not tracks and folder.is_dir():
        for audio in sorted(folder.iterdir()):
            if is_audio_file(audio):
                tracks.append(Track(str(audio.resolve()), title_from_filename(audio), "内置精选", True))
    return tracks


def tracks_from_paths(paths: list[str]) -> list[Track]:
    """将用户选择的路径转为去重后的本地歌单，仅保留存在且扩展名受支持的文件。"""
    seen: set[str] = set()
    tracks: list[Track] = []
    for raw in paths:
        try:
            audio = Path(str(raw)).expanduser()
            if not is_audio_file(audio):
                continue
            resolved = str(audio.resolve())
        except OSError:
            continue
        key = resolved.lower()
        if key in seen:
            continue
        seen.add(key)
        tracks.append(Track(resolved, title_from_filename(audio), "本地歌曲", False))
    return tracks


def resolve_startup_playlist(saved_paths: list[str], saved_index: int, song_dir: Path | None = None) -> tuple[list[Track], int, bool]:
    """决定启动歌单：有效的自定义歌单优先，否则回退内置歌单。

    返回 (tracks, start_index, fell_back_from_custom)。
    """
    custom = tracks_from_paths(saved_paths or [])
    if custom:
        idx = saved_index % len(custom) if isinstance(saved_index, int) else 0
        return custom, idx, False
    builtin = load_bundled_tracks(song_dir)
    if builtin:
        idx = saved_index % len(builtin) if isinstance(saved_index, int) else 0
        return builtin, idx, bool(saved_paths)
    return [], 0, bool(saved_paths)
