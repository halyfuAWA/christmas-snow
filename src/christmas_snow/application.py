"""应用控制器：串联音频引擎、雪花层、控制面板、系统托盘与配置持久化。"""
from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QStandardPaths, QTimer, Qt
from PySide6.QtGui import QAction, QActionGroup, QColor
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QSystemTrayIcon

from . import APP_NAME, __version__
from .audio_engine import AudioEngine, MSG_ALL_FAILED
from .control_panel import ControlPanel
from .icons import app_icon, tray_icon
from .playlist import AUDIO_FILTER, Track, resolve_startup_playlist, tracks_from_paths
from .settings import DENSITIES, SettingsStore
from .snow_overlay import SnowOverlayManager
from .snow_sim import DENSITY_CONFIG, DENSITY_ORDER, next_density
from .theme import DANGER, GOLD, MUTED, OK_GREEN

log = logging.getLogger(__name__)

TRAY_MENU_STYLE = """
QMenu {
    background-color: #0E2626;
    color: #E9F1EC;
    border: 1px solid #36534C;
    padding: 6px 4px;
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", sans-serif;
    font-size: 12px;
}
QMenu::item {
    padding: 7px 30px 7px 16px;
    border-radius: 5px;
    margin: 1px 4px;
}
QMenu::item:selected {
    background-color: #1D4741;
    color: #FFE9BF;
}
QMenu::item:disabled {
    color: #6F8B81;
}
QMenu::separator {
    height: 1px;
    background: #2C4641;
    margin: 5px 10px;
}
QMenu::indicator {
    width: 14px;
    height: 14px;
    margin-left: 6px;
}
"""


class ChristmasSnowApplication(QObject):
    def __init__(self, qt_app: QApplication, settings: SettingsStore | None = None, local_server=None):
        super().__init__(qt_app)
        self.app = qt_app
        self.settings = settings if settings is not None else SettingsStore()
        self._server = local_server
        self._quitting = False
        self._cleaned = False
        self._dialog_open = False
        self._tray_hint_shown = False
        self._notified_errors: set[str] = set()
        self._fallback_notice = ""

        # ---- 配置读取 ----
        self._density_key = self.settings.get("snow_density")
        if self._density_key not in DENSITIES:
            self._density_key = "normal"
        saved_playlist = list(self.settings.get("playlist") or [])
        saved_index = int(self.settings.get("track_index") or 0)
        tracks, start_index, fell_back = resolve_startup_playlist(saved_playlist, saved_index)
        self._using_custom = bool(saved_playlist) and not fell_back and bool(tracks)
        if fell_back:
            self._fallback_notice = "原歌单中的音频文件已不存在，已为你切回内置圣诞歌曲"
            self.settings.set("playlist", [])
            self.settings.set("track_index", 0)
            saved_index = 0
            log.warning(self._fallback_notice)
        self._tracks: list[Track] = tracks

        # ---- 核心组件 ----
        self.engine = AudioEngine(volume=self.settings.get("volume"), muted=self.settings.get("muted"))
        self.snow = SnowOverlayManager(enabled=bool(self.settings.get("snow_enabled")), density=self._density_key)
        self.panel = ControlPanel()
        self.panel.place_initial(self.settings.get("panel_x"), self.settings.get("panel_y"))

        # 用于合并短时间内的多次配置写入
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(350)
        self._save_timer.timeout.connect(self._save_settings_now)

        self._init_tray()
        self._connect_signals()

        self.panel.set_snow_enabled(self.snow.enabled)
        self.panel.set_density_label(str(DENSITY_CONFIG[self._density_key]["label"]))
        self.panel.set_volume(self.engine.volume, self.engine.muted)
        self._refresh_panel_meta()
        self._update_tray_menu()

        # ---- 展示面板并自动播放 ----
        self.panel.show()
        self.panel.raise_()
        self.panel.activateWindow()
        self.engine.set_playlist(self._tracks, start_index, autoplay=True)
        log.info(
            "启动完成：version=%s tracks=%d start=%d custom=%s snow=%s density=%s screens=%d",
            __version__, len(self._tracks), self.engine.current_index, self._using_custom,
            self.snow.enabled, self._density_key, len(self.snow.overlays()),
        )
        if self._fallback_notice:
            QTimer.singleShot(700, lambda: self._tray_message(self._fallback_notice, warning=False))
        self.app.aboutToQuit.connect(self._cleanup)

    # ------------------------------------------------------------------ 托盘
    def _init_tray(self) -> None:
        self._tray_available = bool(QSystemTrayIcon.isSystemTrayAvailable())
        self._tray = QSystemTrayIcon(tray_icon(), self)
        self._tray.setToolTip(f"{APP_NAME} · 桌面雪花与圣诞歌")
        self._tray_menu = QMenu()
        self._tray_menu.setStyleSheet(TRAY_MENU_STYLE)

        self._act_panel = self._tray_menu.addAction("隐藏控制面板")
        self._act_panel.triggered.connect(self._toggle_panel_from_tray)
        self._tray_menu.addSeparator()
        self._act_play = self._tray_menu.addAction("播放")
        self._act_play.triggered.connect(self.engine.toggle_play)
        self._act_prev = self._tray_menu.addAction("上一首")
        self._act_prev.triggered.connect(self.engine.previous_track)
        self._act_next = self._tray_menu.addAction("下一首")
        self._act_next.triggered.connect(self.engine.next_track)
        self._act_choose = self._tray_menu.addAction("选择本地歌曲…")
        self._act_choose.triggered.connect(self.choose_local_songs)
        self._tray_menu.addSeparator()
        self._act_snow = self._tray_menu.addAction("桌面雪花")
        self._act_snow.setCheckable(True)
        self._act_snow.setChecked(self.snow.enabled)
        self._act_snow.triggered.connect(self.set_snow_enabled)
        density_menu = self._tray_menu.addMenu("雪花浓度")
        self._density_group = QActionGroup(self)
        self._density_group.setExclusive(True)
        self._density_actions: dict[str, QAction] = {}
        for key in DENSITY_ORDER:
            label = str(DENSITY_CONFIG[key]["label"])
            act = QAction(label, self)
            act.setCheckable(True)
            act.setData(key)
            act.triggered.connect(lambda checked=False, k=key: self.set_snow_density(k))
            self._density_group.addAction(act)
            density_menu.addAction(act)
            self._density_actions[key] = act
        self._tray_menu.addSeparator()
        self._act_quit = self._tray_menu.addAction("退出圣诞雪夜")
        self._act_quit.triggered.connect(self.quit_app)

        self._tray.setContextMenu(self._tray_menu)
        self._tray.activated.connect(self._on_tray_activated)
        if self._tray_available:
            self._tray.show()
        else:
            log.warning("系统托盘不可用，将仅通过控制面板操作")

    def _update_tray_menu(self) -> None:
        if not hasattr(self, "_act_panel"):
            return
        self._act_panel.setText("隐藏控制面板" if self.panel.isVisible() else "显示控制面板")
        self._act_play.setText("暂停" if self.engine.is_playing else "播放")
        has_tracks = bool(self.engine.tracks)
        self._act_prev.setEnabled(has_tracks)
        self._act_next.setEnabled(has_tracks)
        self._act_snow.blockSignals(True)
        self._act_snow.setChecked(self.snow.enabled)
        self._act_snow.blockSignals(False)
        for key, act in self._density_actions.items():
            act.blockSignals(True)
            act.setChecked(key == self._density_key)
            act.blockSignals(False)

    def _on_tray_activated(self, reason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
            QSystemTrayIcon.ActivationReason.MiddleClick,
        ):
            self.show_panel()

    def _tray_message(self, text: str, *, warning: bool = True) -> None:
        if not self._tray_available:
            return
        try:
            if not self._tray.supportsMessages():
                return
            icon = QSystemTrayIcon.MessageIcon.Warning if warning else QSystemTrayIcon.MessageIcon.Information
            self._tray.showMessage(APP_NAME, text, icon, 6500)
        except Exception:  # pragma: no cover
            log.exception("显示托盘通知失败")

    def _toggle_panel_from_tray(self) -> None:
        if self.panel.isVisible():
            self.hide_to_tray()
        else:
            self.show_panel()

    # ------------------------------------------------------------------ 单实例唤醒
    def _on_second_instance(self) -> None:
        if self._server is None:
            return
        try:
            while self._server.hasPendingConnections():
                sock = self._server.nextPendingConnection()
                if sock is not None:
                    try:
                        sock.readAll()
                        sock.disconnectFromServer()
                        sock.deleteLater()
                    except Exception:
                        pass
        except Exception:
            log.exception("处理第二实例连接失败")
        self.show_panel()

    # ------------------------------------------------------------------ 面板显示/隐藏
    def show_panel(self) -> None:
        self.panel.show_panel()
        self.panel.raise_()
        self._update_tray_menu()
        log.info("显示控制面板")

    def hide_to_tray(self) -> None:
        if not self._tray_available:
            # 没有系统托盘时隐藏后将无法找回，保持面板可见更安全
            self.panel.show_panel()
            self._update_tray_menu()
            return
        self.panel.hide()
        self._update_tray_menu()
        log.info("隐藏到系统托盘")
        if not self._tray_hint_shown:
            self._tray_hint_shown = True
            self._tray_message("圣诞雪夜仍在后台运行，桌面雪花与音乐继续。\n点击托盘图标可重新打开控制面板。", warning=False)

    # ------------------------------------------------------------------ 信号连接
    def _connect_signals(self) -> None:
        e = self.engine
        e.nowPlayingChanged.connect(self._refresh_panel_meta)
        e.playbackChanged.connect(self._on_playback_changed)
        e.progressChanged.connect(self.panel.set_progress)
        e.errorChanged.connect(self._on_error_changed)
        e.volumeChanged.connect(self._on_engine_volume_changed)

        p = self.panel
        p.sigPlayPause.connect(e.toggle_play)
        p.sigPrev.connect(e.previous_track)
        p.sigNext.connect(e.next_track)
        p.sigMute.connect(e.toggle_mute)
        p.sigVolume.connect(self._on_panel_volume)
        p.sigSeek.connect(e.seek)
        p.sigSnowToggled.connect(self.set_snow_enabled)
        p.sigDensityCycle.connect(self.cycle_density)
        p.sigChooseSongs.connect(self.choose_local_songs)
        p.sigHideToTray.connect(self.hide_to_tray)
        p.sigQuit.connect(self.quit_app)
        p.sigMoved.connect(self._on_panel_moved)

    def _on_panel_moved(self, pos: QPoint) -> None:
        self.settings.set("panel_x", int(pos.x()))
        self.settings.set("panel_y", int(pos.y()))
        self._schedule_save()

    # ------------------------------------------------------------------ 界面状态同步
    def _refresh_panel_meta(self) -> None:
        engine = self.engine
        tracks = engine.tracks
        if engine.error_kind in ("no-tracks", "no-device", "playback"):
            color = QColor(DANGER)
        elif engine.is_playing:
            color = QColor(OK_GREEN)
        elif tracks:
            color = QColor(GOLD)
        else:
            color = QColor(MUTED)
        track = engine.current_track
        title = track.title if track is not None else "还没有圣诞歌曲"
        self.panel.set_now_playing(engine.current_index, len(tracks), title, engine.state_key(), color, engine.is_playing)

        new_index = engine.current_index if tracks else 0
        if self.settings.get("track_index") != new_index:
            self.settings.set("track_index", int(new_index))
            self._schedule_save()
        self._update_tray_menu()

    def _on_playback_changed(self, playing: bool) -> None:
        if playing:
            self._notified_errors.clear()
        self._refresh_panel_meta()
        log.info("播放状态更新：%s", "playing" if playing else "not-playing")

    def _on_error_changed(self, message: str, kind: str) -> None:
        self.panel.set_banner(message)
        if not message:
            return
        persistent = kind in ("no-tracks", "no-device") or message == MSG_ALL_FAILED or (
            kind == "playback" and not self.engine.is_playing and "正在尝试" not in message
        )
        if persistent and message not in self._notified_errors:
            self._notified_errors.add(message)
            if len(self._notified_errors) > 40:
                self._notified_errors.clear()
            self._tray_message(message, warning=True)

    def _on_panel_volume(self, value: int) -> None:
        value = max(0, min(100, int(value)))
        if self.engine.muted and value > 0:
            self.engine.set_muted(False)
        self.engine.set_volume(value)

    def _on_engine_volume_changed(self, volume: int, muted: bool) -> None:
        self.panel.set_volume(volume, muted)
        self.settings.set("volume", int(volume))
        self.settings.set("muted", bool(muted))
        self._schedule_save()

    # ------------------------------------------------------------------ 雪花控制
    def set_snow_enabled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if self.snow.enabled != enabled:
            self.snow.set_enabled(enabled)
        self.settings.set("snow_enabled", enabled)
        self.panel.set_snow_enabled(enabled)
        if enabled and self.panel.isVisible():
            self.panel.raise_()
        self._schedule_save()
        self._update_tray_menu()

    def set_snow_density(self, key: str) -> None:
        if key not in DENSITY_CONFIG:
            return
        self._density_key = key
        self.snow.set_density(key)
        self.panel.set_density_label(str(DENSITY_CONFIG[key]["label"]))
        self.settings.set("snow_density", key)
        self._schedule_save()
        self._update_tray_menu()
        log.info("雪花浓度：%s", key)

    def cycle_density(self) -> None:
        self.set_snow_density(next_density(self._density_key))

    # ------------------------------------------------------------------ 本地歌曲
    def choose_local_songs(self) -> None:
        if self._dialog_open:
            return
        if not self.panel.isVisible():
            self.show_panel()
        start_dir = str(self.settings.get("last_music_dir") or "")
        if not start_dir or not Path(start_dir).is_dir():
            track = self.engine.current_track if self.engine.tracks else None
            if track is not None and Path(track.path).parent.is_dir():
                start_dir = str(Path(track.path).parent)
            else:
                music = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MusicLocation)
                start_dir = music if music and Path(music).is_dir() else str(Path.home())
        self._dialog_open = True
        try:
            files, _filter = QFileDialog.getOpenFileNames(
                self.panel, "选择本地圣诞歌曲（可多选）", start_dir, AUDIO_FILTER
            )
        finally:
            self._dialog_open = False
        if files:
            self.load_custom_songs(list(files))

    def load_custom_songs(self, paths: list[str]) -> bool:
        """载入用户选择的本地歌曲（也供自动化测试直接调用）。"""
        tracks = tracks_from_paths(list(paths))
        if not tracks:
            log.warning("选择的文件中没有可用的音频文件")
            return False
        self._tracks = tracks
        self._using_custom = True
        self.settings.set("playlist", [t.path for t in tracks])
        self.settings.set("track_index", 0)
        last_dir = str(Path(tracks[0].path).parent)
        self.settings.set("last_music_dir", last_dir)
        self.engine.set_playlist(tracks, 0, autoplay=True)
        self._save_timer.stop()
        self._save_settings_now()
        self.show_panel()
        log.info("选择本地歌曲：%d 首，首首 %s", len(tracks), tracks[0].title)
        return True

    # ------------------------------------------------------------------ 配置持久化
    def _schedule_save(self) -> None:
        if not self._quitting:
            self._save_timer.start()

    def _save_settings_now(self) -> None:
        try:
            self.settings.update(
                volume=int(self.engine.volume),
                muted=bool(self.engine.muted),
                snow_enabled=bool(self.snow.enabled),
                snow_density=self._density_key,
                track_index=int(self.engine.current_index) if self.engine.tracks else 0,
            )
            if hasattr(self, "panel"):
                self.settings.set("panel_x", int(self.panel.x()))
                self.settings.set("panel_y", int(self.panel.y()))
            if not self.settings.save():
                log.warning("写入配置文件失败：%s", self.settings.path)
        except Exception:
            log.exception("保存配置时发生异常")

    # ------------------------------------------------------------------ 退出与清理
    def quit_app(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        self._cleanup()
        self.app.quit()

    def _cleanup(self) -> None:
        if self._cleaned:
            return
        self._cleaned = True
        log.info("正在退出圣诞雪夜")
        try:
            self._save_timer.stop()
        except Exception:
            pass
        self._save_settings_now()
        try:
            self._tray.hide()
            self._tray_menu.close()
        except Exception:
            pass
        try:
            self.engine.shutdown()
        except Exception:
            log.exception("关闭音频引擎失败")
        try:
            self.panel.allow_close(True)
            self.panel.close()
        except Exception:
            pass
        try:
            self.snow.shutdown()
        except Exception:
            log.exception("关闭雪花层失败")
        try:
            if self._server is not None:
                self._server.close()
        except Exception:
            pass
