"""核心逻辑单元测试：配置、歌单与雪花模拟（不依赖 GUI）。"""
from __future__ import annotations

import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from christmas_snow.playlist import (  # noqa: E402
    Track,
    load_bundled_tracks,
    resolve_startup_playlist,
    title_from_filename,
    tracks_from_paths,
)
from christmas_snow.settings import DEFAULTS, SettingsStore  # noqa: E402
from christmas_snow.snow_sim import (  # noqa: E402
    DENSITY_CONFIG,
    DENSITY_ORDER,
    EDGE_MARGIN,
    SnowField,
    next_density,
)


class SettingsTests(unittest.TestCase):
    def test_defaults(self):
        with tempfile.TemporaryDirectory() as td:
            store = SettingsStore(Path(td) / "config.json")
            self.assertEqual(store.get("volume"), 72)
            self.assertTrue(store.get("snow_enabled"))
            self.assertEqual(store.get("snow_density"), "normal")
            self.assertEqual(store.get("playlist"), [])
            self.assertIsNone(store.get("panel_x"))

    def test_save_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "nested" / "config.json"
            store = SettingsStore(path)
            store.set("volume", 41)
            store.set("muted", True)
            store.set("snow_density", "heavy")
            store.set("playlist", ["C:/music/a.mp3", "C:/music/你好.mp3"])
            store.set("panel_x", 120)
            store.set("panel_y", 240)
            self.assertTrue(store.save())
            self.assertFalse(path.with_suffix(".json.tmp").exists())

            again = SettingsStore(path)
            self.assertEqual(again.get("volume"), 41)
            self.assertTrue(again.get("muted"))
            self.assertEqual(again.get("snow_density"), "heavy")
            self.assertEqual(again.get("playlist"), ["C:/music/a.mp3", "C:/music/你好.mp3"])
            self.assertEqual((again.get("panel_x"), again.get("panel_y")), (120, 240))

    def test_sanitize_bad_values(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "config.json"
            path.write_text(
                json.dumps(
                    {
                        "volume": 999,
                        "muted": "yes",
                        "snow_enabled": 0,
                        "snow_density": "storm",
                        "playlist": ["ok.mp3", 5, "", None],
                        "track_index": -3,
                        "panel_x": "abc",
                        "panel_y": 88.7,
                        "last_music_dir": 123,
                    }
                ),
                encoding="utf-8",
            )
            store = SettingsStore(path)
            self.assertEqual(store.get("volume"), 100)
            self.assertIs(store.get("muted"), False)
            self.assertIs(store.get("snow_enabled"), True)
            self.assertEqual(store.get("snow_density"), "normal")
            self.assertEqual(store.get("playlist"), ["ok.mp3"])
            self.assertEqual(store.get("track_index"), 0)
            self.assertIsNone(store.get("panel_x"))
            self.assertEqual(store.get("panel_y"), 88)
            self.assertEqual(store.get("last_music_dir"), "")

    def test_corrupted_file_falls_back(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "config.json"
            path.write_text("{ not valid json", encoding="utf-8")
            store = SettingsStore(path)
            self.assertEqual(store.data, DEFAULTS)


class PlaylistTests(unittest.TestCase):
    def test_title_from_filename(self):
        self.assertEqual(title_from_filename("01_jingle_bells.mp3"), "jingle bells")
        self.assertEqual(title_from_filename("02 - Silent Night.mp3"), "Silent Night")
        self.assertEqual(title_from_filename("03. Deck the Halls.flac"), "Deck the Halls")
        self.assertEqual(title_from_filename("雪夜铃声.wav"), "雪夜铃声")
        self.assertEqual(title_from_filename("07__We_Wish_You.mp3"), "We Wish You")
        long_title = title_from_filename("x" * 120 + ".mp3")
        self.assertLessEqual(len(long_title), 64)
        self.assertTrue(long_title.endswith("…"))

    def test_tracks_from_paths_filters_and_dedupes(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            a = d / "01 - First Song.mp3"
            b = d / "Second_Song.WAV"
            txt = d / "notes.txt"
            for p in (a, b, txt):
                p.write_bytes(b"data")
            tracks = tracks_from_paths(
                [str(a), str(a), str(d / "missing.mp3"), str(txt), str(b), ""]
            )
            self.assertEqual([t.title for t in tracks], ["First Song", "Second Song"])
            self.assertEqual(len(tracks), 2)
            self.assertTrue(all(not t.builtin for t in tracks))
            self.assertEqual(tracks[0].path, str(a.resolve()))

            p = d / "03 - Third Song.ogg"
            p.write_bytes(b"data")
            tracks2 = tracks_from_paths([str(a), str(p), str(a)])
            self.assertEqual([t.title for t in tracks2], ["First Song", "Third Song"])

    def test_bundled_tracks_are_present(self):
        tracks = load_bundled_tracks()
        self.assertEqual(len(tracks), 4)
        self.assertTrue(all(t.builtin for t in tracks))
        self.assertTrue(all(Path(t.path).is_file() for t in tracks))
        self.assertIn("Jingle Bells", tracks[0].title)
        self.assertIn("Silent Night", tracks[1].title)

    def test_resolve_startup_playlist(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            custom = d / "My Carol.mp3"
            custom.write_bytes(b"data")
            tracks, idx, fell_back = resolve_startup_playlist([str(custom)], 5)
            self.assertFalse(fell_back)
            self.assertEqual(idx, 0)
            self.assertEqual(tracks[0].title, "My Carol")
            self.assertFalse(tracks[0].builtin)

            missing = [str(d / "gone.mp3"), str(d / "gone2.wav")]
            tracks2, idx2, fell_back2 = resolve_startup_playlist(missing, 2)
            self.assertTrue(fell_back2)
            self.assertEqual(len(tracks2), 4)
            self.assertTrue(all(t.builtin for t in tracks2))
            self.assertEqual(idx2, 2 % len(tracks2))

            # 内置目录为空且无自定义歌曲：返回空歌单并标记回退
            empty_dir = d / "empty_songs"
            empty_dir.mkdir()
            tracks3, idx3, fell_back3 = resolve_startup_playlist([], 0, song_dir=empty_dir)
            self.assertEqual((tracks3, idx3, fell_back3), ([], 0, False))
            tracks4, idx4, fell_back4 = resolve_startup_playlist(missing, 0, song_dir=empty_dir)
            self.assertEqual((tracks4, idx4, fell_back4), ([], 0, True))


class SnowFieldTests(unittest.TestCase):
    def test_count_scales_with_area_and_density(self):
        f_normal = SnowField(1920, 1080, "normal", seed=1)
        self.assertEqual(f_normal.target_count, 112)
        self.assertEqual(len(f_normal.flakes), 112)
        f_light = SnowField(1920, 1080, "light", seed=1)
        f_heavy = SnowField(1920, 1080, "heavy", seed=1)
        self.assertLess(len(f_light.flakes), len(f_normal.flakes))
        self.assertGreater(len(f_heavy.flakes), len(f_normal.flakes))
        f_big = SnowField(2560, 1440, "normal", seed=1)
        self.assertEqual(len(f_big.flakes), round(112 * (2560 * 1440) / (1920 * 1080)))
        f_tiny = SnowField(100, 100, "light", seed=1)
        self.assertEqual(len(f_tiny.flakes), 18)  # 下限保护

    def test_flake_properties_vary_and_are_valid(self):
        f = SnowField(1920, 1080, "normal", seed=3)
        speeds = {round(p.speed, 2) for p in f.flakes}
        radii = {round(p.radius, 2) for p in f.flakes}
        alphas = {round(p.alpha, 2) for p in f.flakes}
        self.assertGreater(len(speeds), 50)
        self.assertGreater(len(radii), 50)
        self.assertGreater(len(alphas), 30)
        self.assertEqual({p.kind for p in f.flakes}, {"crystal", "soft"})
        for p in f.flakes:
            self.assertGreater(p.radius, 0.9)
            self.assertLess(p.radius, 9.0)
            self.assertGreater(p.speed, 15.0)
            self.assertLess(p.speed, 140.0)
            self.assertGreater(p.alpha, 0.2)
            self.assertLessEqual(p.alpha, 1.0)
            self.assertGreater(p.sway_amp, 2.0)
            self.assertGreater(p.sway_freq, 0.1)
            self.assertTrue(-EDGE_MARGIN - 1 <= p.x <= 1920 + EDGE_MARGIN + 1)
            self.assertTrue(-EDGE_MARGIN - 1 <= p.y <= 1080)
            self.assertTrue(0.0 <= f.alpha_at(p) <= 1.0)

    def test_falls_down_and_respawns_on_top(self):
        f = SnowField(1920, 1080, "normal", seed=7)
        before = [(p.x, p.y, p.speed) for p in f.flakes]
        f.step(0.033)
        moved = sum(1 for (x, y, sp), p in zip(before, f.flakes) if p.y > y + 0.5)
        self.assertGreaterEqual(moved, len(f.flakes) - 1)

        # 将所有雪花放到屏幕下方，下一步应全部回到顶部
        for p in f.flakes:
            p.x = 900.0
            p.y = 1080.0 + EDGE_MARGIN + 5.0
        count = len(f.flakes)
        f.step(0.033)
        self.assertEqual(len(f.flakes), count)
        self.assertTrue(all(p.y < 0.0 for p in f.flakes))

    def test_horizontal_sway_stays_bounded_over_long_run(self):
        f = SnowField(800, 600, "heavy", seed=11)
        # 记录初始位置，避免 respawn 重置造成干扰：跑足够多帧
        for _ in range(2400):
            f.step(1.0 / 30.0)
            for p in f.flakes:
                self.assertGreaterEqual(p.x, -EDGE_MARGIN - 8.0)
                self.assertLessEqual(p.x, 800 + EDGE_MARGIN + 8.0)
                self.assertGreaterEqual(p.y, -EDGE_MARGIN * 1.6 - 2.0)
                self.assertLessEqual(p.y, 600 + EDGE_MARGIN + 6.0)
        self.assertEqual(len(f.flakes), f.target_count)

    def test_dt_is_clamped_for_sleep_resume(self):
        f = SnowField(1920, 1080, "normal", seed=5)
        for p in f.flakes:
            p.y = 500.0
            p.speed = 100.0
            p.sway_amp = 0.0
        f.step(30.0)  # 模拟休眠恢复后的超大 dt
        for p in f.flakes:
            self.assertLessEqual(p.y - 500.0, 100.0 * 0.05 + 1e-6)
            self.assertGreater(p.y, 500.0)
        f.step(0.0)
        f.step(-1.0)

    def test_set_density_adjusts_count_and_speed(self):
        f = SnowField(1920, 1080, "normal", seed=9)
        n_normal = len(f.flakes)
        avg_speed_normal = sum(p.speed for p in f.flakes) / n_normal
        f.set_density("heavy")
        self.assertEqual(f.density, "heavy")
        self.assertEqual(len(f.flakes), f.target_count)
        self.assertGreater(len(f.flakes), n_normal)
        avg_speed_heavy = sum(p.speed for p in f.flakes[:n_normal]) / n_normal
        self.assertAlmostEqual(avg_speed_heavy / avg_speed_normal, DENSITY_CONFIG["heavy"]["speed"], places=2)
        f.set_density("light")
        self.assertEqual(len(f.flakes), f.target_count)
        self.assertLess(len(f.flakes), n_normal)
        f.set_density("not-a-density")
        self.assertEqual(f.density, "light")

    def test_resize_rebuilds_for_new_screen(self):
        f = SnowField(1920, 1080, "normal", seed=13)
        f.resize(960, 540)
        self.assertEqual((f.width, f.height), (960.0, 540.0))
        self.assertEqual(len(f.flakes), f.target_count)
        self.assertTrue(all(p.x <= 960 + EDGE_MARGIN + 1 for p in f.flakes))
        f.resize(960, 540)  # 尺寸未变不应重建
        first_id = id(f.flakes[0])
        f.resize(960.0, 540.0)
        self.assertEqual(id(f.flakes[0]), first_id)

    def test_deterministic_with_seed(self):
        a = SnowField(1280, 720, "normal", seed=2026)
        b = SnowField(1280, 720, "normal", seed=2026)
        for _ in range(30):
            a.step(0.033)
            b.step(0.033)
        for pa, pb in zip(a.flakes, b.flakes):
            self.assertAlmostEqual(pa.x, pb.x, places=9)
            self.assertAlmostEqual(pa.y, pb.y, places=9)
            self.assertAlmostEqual(pa.angle, pb.angle, places=9)

    def test_next_density_cycles(self):
        self.assertEqual(next_density("light"), "normal")
        self.assertEqual(next_density("normal"), "heavy")
        self.assertEqual(next_density("heavy"), "light")
        self.assertEqual(next_density("bogus"), "normal")
        self.assertEqual(set(DENSITY_ORDER), {"light", "normal", "heavy"})
        for key in DENSITY_ORDER:
            self.assertIn("label", DENSITY_CONFIG[key])


if __name__ == "__main__":
    unittest.main()
