"""控制面板与自绘控件测试（offscreen 渲染）。"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from christmas_snow.control_panel import (  # noqa: E402
    BANNER_EXTRA,
    BASE_H,
    FOOTER_CENTER_Y,
    WINDOW_W,
    ControlPanel,
    format_time,
)
from christmas_snow.theme import GOLD  # noqa: E402
from christmas_snow.widgets import SnowGlobe  # noqa: E402


class PanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.panel = ControlPanel()
        self.panel._allow_close = True

    def tearDown(self):
        self.panel.close()
        self.panel.deleteLater()
        self.app.processEvents()

    def test_initial_geometry_and_children(self):
        self.assertEqual((self.panel.width(), self.panel.height()), (WINDOW_W, BASE_H))
        self.assertEqual(self.panel.choose_btn.geometry().top(), FOOTER_CENTER_Y - 17)
        self.assertFalse(self.panel.progress.isEnabled())
        self.assertEqual(self.panel.progress.value(), 0)
        self.assertEqual(self.panel.volume.value(), 72)

    def test_banner_expands_and_collapses_panel(self):
        self.panel.place_initial(None, None)
        self.panel.set_banner("未找到圣诞歌曲，请点击「选择歌曲」添加本地音频")
        self.assertEqual(self.panel.banner_text(), "未找到圣诞歌曲，请点击「选择歌曲」添加本地音频")
        self.assertEqual(self.panel.height(), BASE_H + BANNER_EXTRA)
        self.assertEqual(self.panel.choose_btn.geometry().top(), FOOTER_CENTER_Y + BANNER_EXTRA - 17)
        self.assertTrue(self.panel.snow_toggle.geometry().bottom() <= self.panel.height())
        # 横幅出现时窗口不应超出所在屏幕可用区域
        screen = QApplication.primaryScreen()
        if screen is not None:
            self.assertTrue(screen.availableGeometry().contains(self.panel.frameGeometry().topLeft()))
            self.assertLessEqual(self.panel.frameGeometry().bottom(), screen.availableGeometry().bottom())

        self.panel.set_banner("")
        self.assertEqual(self.panel.height(), BASE_H)
        self.assertEqual(self.panel.choose_btn.geometry().top(), FOOTER_CENTER_Y - 17)
        self.assertIsNone(self.panel._banner_text or None)

    def test_now_playing_and_progress(self):
        self.panel.set_now_playing(1, 4, "Silent Night · 平安夜", "正在播放", QColor("#8FD3B6"), True)
        self.assertTrue(self.panel.play_btn._playing)
        self.assertEqual(self.panel._index_text, "02 / 04")
        self.panel.set_progress(5000, 100000)
        self.assertTrue(self.panel.progress.isEnabled())
        self.assertEqual(self.panel.progress.maximum(), 100000)
        self.assertEqual(self.panel.progress.value(), 5000)
        self.assertEqual(self.panel._display_pos_ms(), 5000)
        # 拖动预览期间不被引擎进度覆盖
        self.panel._on_seek_started()
        self.panel.progress.setValue(42000)
        self.panel.set_progress(6000, 100000)
        self.assertEqual(self.panel._display_pos_ms(), 42000)
        seeked = []
        self.panel.sigSeek.connect(seeked.append)
        self.panel._on_seek_finished()
        self.assertEqual(seeked, [42000])
        self.assertEqual(self.panel._pos_ms, 42000)
        # 无时长时禁用
        self.panel.set_progress(0, 0)
        self.assertFalse(self.panel.progress.isEnabled())
        self.assertEqual(self.panel.progress.value(), 0)

    def test_volume_and_mute_icon_states(self):
        self.panel.set_volume(72, False)
        self.assertEqual(self.panel.mute_btn._icon_name, "volume")
        self.panel.set_volume(30, False)
        self.assertEqual(self.panel.mute_btn._icon_name, "volume_low")
        self.panel.set_volume(0, False)
        self.assertEqual(self.panel.mute_btn._icon_name, "mute")
        self.panel.set_volume(65, True)
        self.assertEqual(self.panel.mute_btn._icon_name, "mute")
        self.assertEqual(self.panel.volume.value(), 65)
        self.assertEqual(self.panel._volume, 65)
        # 通过滑杆修改音量会触发信号
        got = []
        self.panel.sigVolume.connect(got.append)
        self.panel.volume.setValue(48)
        self.assertEqual(got, [48])

    def test_snow_toggle_emits_only_on_user_action(self):
        got = []
        self.panel.sigSnowToggled.connect(got.append)
        self.panel.set_snow_enabled(True)  # 程序同步状态：静默
        self.assertEqual(got, [])
        self.panel.snow_toggle.click()
        self.assertEqual(got, [False])
        self.panel.snow_toggle.click()
        self.assertEqual(got, [False, True])
        self.panel.set_snow_enabled(False)
        self.assertEqual(got, [False, True])
        self.assertFalse(self.panel.snow_toggle.isChecked())

    def test_buttons_emit_signals(self):
        fired = []
        p = self.panel
        p.sigPlayPause.connect(lambda: fired.append("play"))
        p.sigPrev.connect(lambda: fired.append("prev"))
        p.sigNext.connect(lambda: fired.append("next"))
        p.sigMute.connect(lambda: fired.append("mute"))
        p.sigDensityCycle.connect(lambda: fired.append("density"))
        p.sigChooseSongs.connect(lambda: fired.append("choose"))
        p.sigHideToTray.connect(lambda: fired.append("tray"))
        p.sigQuit.connect(lambda: fired.append("quit"))
        p.play_btn.click()
        p.prev_btn.click()
        p.next_btn.click()
        p.mute_btn.click()
        p.density_btn.click()
        p.choose_btn.click()
        p.tray_btn.click()
        p.close_btn.click()
        self.assertEqual(fired, ["play", "prev", "next", "mute", "density", "choose", "tray", "quit"])

    def test_close_hides_to_tray_unless_allowed(self):
        self.panel._allow_close = False
        hidden = []
        self.panel.sigHideToTray.connect(lambda: hidden.append(True))
        self.panel.show()
        self.app.processEvents()
        self.panel.close()
        self.assertEqual(hidden, [True])
        self.assertFalse(self.panel.isVisible())
        self.panel._allow_close = True
        self.panel.close()
        self.assertFalse(self.panel.isVisible())

    def test_widgets_render_without_errors(self):
        self.panel.set_now_playing(0, 4, "Jingle Bells · 铃儿响叮当", "正在播放", GOLD, True)
        self.panel.set_progress(42000, 108000)
        self.panel.set_banner("未检测到可用的音频输出设备，请检查扬声器或耳机连接")
        self.panel.show()
        self.app.processEvents()
        pix = self.panel.grab()
        self.assertFalse(pix.isNull())
        self.assertEqual((pix.width(), pix.height()), (WINDOW_W, BASE_H + BANNER_EXTRA))
        image = pix.toImage()
        # 面板不应是空白：中心区域应为不透明且存在明显亮色像素
        opaque = sum(1 for y in range(40, self.panel.height() - 30, 12) for x in range(40, WINDOW_W - 30, 12)
                     if image.pixelColor(x, y).alpha() > 200)
        self.assertGreater(opaque, 100)

        globe = SnowGlobe()
        globe.resize(122, 122)
        globe.show()
        self.app.processEvents()
        gpix = globe.grab()
        self.assertEqual((gpix.width(), gpix.height()), (122, 122))
        globe.close()

    def test_format_time(self):
        self.assertEqual(format_time(0), "00:00")
        self.assertEqual(format_time(-500), "00:00")
        self.assertEqual(format_time(65_000), "01:05")
        self.assertEqual(format_time(3_661_000), "1:01:01")


if __name__ == "__main__":
    unittest.main()
