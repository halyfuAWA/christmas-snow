"""音频引擎集成测试（offscreen 平台；无声卡环境会自动跳过播放类用例）。"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from PySide6.QtCore import QEventLoop  # noqa: E402
from PySide6.QtMultimedia import QMediaDevices  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from christmas_snow.audio_engine import (  # noqa: E402
    AudioEngine,
    MSG_ALL_FAILED,
    MSG_NO_DEVICE,
    MSG_NO_TRACKS,
)
from christmas_snow.playlist import Track, load_bundled_tracks  # noqa: E402


def pump(timeout: float = 0.02) -> None:
    app = QApplication.instance()
    if app is not None:
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
    time.sleep(timeout)


def wait_until(predicate, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        pump(0.015)
        try:
            if predicate():
                return True
        except Exception:
            pass
    pump(0.02)
    try:
        return bool(predicate())
    except Exception:
        return False


class AudioEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.tracks = load_bundled_tracks()
        try:
            cls.has_audio = not QMediaDevices.defaultAudioOutput().isNull()
        except Exception:
            cls.has_audio = False

    def setUp(self):
        self.engine = AudioEngine(volume=72, muted=False)
        self.tmp = tempfile.TemporaryDirectory(prefix="xmas_engine_")
        self.tmp_dir = Path(self.tmp.name)

    def tearDown(self):
        try:
            self.engine.shutdown()
        finally:
            pump(0.03)
            self.tmp.cleanup()

    def _require_audio(self):
        if not self.has_audio:
            self.skipTest("当前环境没有可用音频输出设备")

    def _good_copy(self, name: str = "Good Copy.mp3") -> Path:
        dst = self.tmp_dir / name
        shutil.copyfile(Path(self.tracks[0].path), dst)
        return dst

    def _bad_file(self, name: str = "broken.mp3") -> Path:
        p = self.tmp_dir / name
        p.write_bytes(b"not an audio file " * 256)
        return p

    def test_empty_playlist_reports_no_tracks(self):
        errors = []
        self.engine.errorChanged.connect(lambda msg, kind: errors.append((msg, kind)))
        self.engine.set_playlist([], 0, autoplay=True)
        self.assertEqual(self.engine.error_kind, "no-tracks")
        self.assertEqual(self.engine.error_message, MSG_NO_TRACKS)
        self.assertFalse(self.engine.is_playing)
        self.assertTrue(errors)
        self.assertEqual(errors[-1], (MSG_NO_TRACKS, "no-tracks"))
        self.assertEqual(self.engine.tracks, [])
        self.assertIsNone(self.engine.current_track)
        # 再次按播放仍给出清晰提示，不崩溃
        self.engine.play()
        self.assertEqual(self.engine.error_kind, "no-tracks")

    def test_volume_and_mute_signals(self):
        events = []
        self.engine.volumeChanged.connect(lambda v, m: events.append((v, m)))
        self.engine.set_volume(35)
        self.engine.set_muted(True)
        self.engine.toggle_mute()
        self.engine.set_volume(35)  # 相同值不重复发信号
        self.engine.set_volume(500)  # 越界钳制
        self.assertEqual(events, [(35, False), (35, True), (35, False), (100, False)])
        self.assertEqual(self.engine.volume, 100)
        self.assertFalse(self.engine.muted)

    def test_autoplay_pause_resume_and_switch_tracks(self):
        self._require_audio()
        self.assertEqual(len(self.tracks), 4)
        self.engine.set_playlist(self.tracks, 0, autoplay=True)
        self.assertTrue(wait_until(lambda: self.engine.is_playing, 6.0), "首次播放未在超时内开始")
        self.assertTrue(wait_until(lambda: self.engine.duration_ms > 1000, 4.0))
        self.assertEqual(self.engine.error_kind, "")
        self.assertEqual(self.engine.error_message, "")
        self.assertIn("Jingle Bells", self.engine.current_track.title)

        self.engine.pause()
        self.assertTrue(wait_until(lambda: self.engine.is_paused and not self.engine.is_playing, 3.0))
        self.assertEqual(self.engine.state_key(), "已暂停")
        self.engine.play()
        self.assertTrue(wait_until(lambda: self.engine.is_playing, 4.0))

        self.engine.next_track()
        self.assertTrue(wait_until(lambda: self.engine.current_index == 1 and self.engine.is_playing, 5.0))
        self.assertIn("Silent Night", self.engine.current_track.title)
        self.engine.previous_track()
        self.assertTrue(wait_until(lambda: self.engine.current_index == 0 and self.engine.is_playing, 5.0))
        # 在首曲按上一首应回绕到最后一首
        self.engine.previous_track()
        self.assertTrue(wait_until(lambda: self.engine.current_index == 3 and self.engine.is_playing, 5.0))
        self.engine.next_track()
        self.assertTrue(wait_until(lambda: self.engine.current_index == 0 and self.engine.is_playing, 5.0))

    def test_end_of_track_auto_advances(self):
        self._require_audio()
        self.engine.set_playlist(self.tracks, 0, autoplay=True)
        self.assertTrue(wait_until(lambda: self.engine.is_playing and self.engine.duration_ms > 5000, 6.0))
        dur = self.engine.duration_ms
        self.engine.seek(max(0, dur - 1300))
        self.assertTrue(
            wait_until(lambda: self.engine.current_index == 1 and self.engine.is_playing, 6.0),
            f"播放结束后未自动切歌：index={self.engine.current_index} playing={self.engine.is_playing}",
        )
        self.assertIn("Silent Night", self.engine.current_track.title)
        self.assertEqual(self.engine.error_kind, "")

    def test_broken_track_is_skipped_automatically(self):
        self._require_audio()
        bad = self._bad_file()
        good = self._good_copy()
        tracks = [
            Track(str(bad), "Broken Track", "本地歌曲", False),
            Track(str(good), "Good Copy", "本地歌曲", False),
        ]
        seen_errors = []
        self.engine.errorChanged.connect(lambda msg, kind: seen_errors.append((msg, kind)))
        self.engine.set_playlist(tracks, 0, autoplay=True)
        self.assertTrue(
            wait_until(lambda: self.engine.current_index == 1 and self.engine.is_playing and not self.engine.error_message, 7.0),
            f"坏文件未被自动跳过：index={self.engine.current_index} err={self.engine.error_message!r}",
        )
        self.assertEqual(self.engine.current_track.title, "Good Copy")
        self.assertTrue(any("Broken Track" in m and k == "playback" for m, k in seen_errors))

    def test_all_tracks_broken_shows_persistent_error(self):
        self._require_audio()
        tracks = [
            Track(str(self._bad_file("bad1.mp3")), "Bad One", "本地歌曲", False),
            Track(str(self._bad_file("bad2.mp3")), "Bad Two", "本地歌曲", False),
        ]
        self.engine.set_playlist(tracks, 0, autoplay=True)
        self.assertTrue(
            wait_until(lambda: self.engine.error_message == MSG_ALL_FAILED, 8.0),
            f"全部失败提示未出现：err={self.engine.error_message!r} kind={self.engine.error_kind!r}",
        )
        self.assertEqual(self.engine.error_kind, "playback")
        self.assertFalse(self.engine.is_playing)
        self.assertFalse(self.engine._want_playing)
        self.assertEqual(self.engine.state_key(), "播放遇到问题")

    def test_audio_device_unavailable_and_recovery(self):
        self._require_audio()
        self.engine._probe_device = lambda: (None, False)  # 模拟没有可用输出设备
        self.engine.set_playlist(self.tracks, 0, autoplay=True)
        self.assertEqual(self.engine.error_kind, "no-device")
        self.assertEqual(self.engine.error_message, MSG_NO_DEVICE)
        self.assertFalse(self.engine.is_playing)
        self.assertEqual(self.engine.state_key(), "音频设备不可用")
        self.assertTrue(wait_until(lambda: self.engine.duration_ms > 1000, 3.0))

        # 模拟设备恢复：应自动清除提示并继续播放
        del self.engine._probe_device
        self.engine._on_audio_outputs_changed()
        self.assertTrue(
            wait_until(lambda: self.engine.is_playing and self.engine.error_message == "", 6.0),
            f"设备恢复后未自动续播：playing={self.engine.is_playing} err={self.engine.error_message!r}",
        )
        self.assertEqual(self.engine.error_kind, "")


if __name__ == "__main__":
    unittest.main()
