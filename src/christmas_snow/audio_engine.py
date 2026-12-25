"""音频播放引擎：自动连播、切歌、音量/静音、设备热插拔与清晰的错误提示。"""
from __future__ import annotations

import logging

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaDevices, QMediaPlayer

from .playlist import Track

log = logging.getLogger(__name__)

MSG_NO_TRACKS = "未找到圣诞歌曲，请点击「选择歌曲」添加本地音频"
MSG_NO_DEVICE = "未检测到可用的音频输出设备，请检查扬声器或耳机连接"
MSG_ALL_FAILED = "歌单中的歌曲均无法播放，请检查文件或重新选择本地歌曲"
MSG_BAD_FILE = "文件可能已损坏或格式不受支持"


def _friendly_error(error, error_string: str) -> str:
    text = (error_string or "").lower()
    if "device" in text or "audio output" in text or ("open" in text and "audio" in text):
        return MSG_NO_DEVICE
    return MSG_BAD_FILE


class AudioEngine(QObject):
    nowPlayingChanged = Signal()
    playbackChanged = Signal(bool)
    progressChanged = Signal(int, int)  # position_ms, duration_ms
    errorChanged = Signal(str, str)     # message, kind: "" | "no-tracks" | "no-device" | "playback"
    volumeChanged = Signal(int, bool)   # volume 0-100, muted

    def __init__(self, parent: QObject | None = None, *, volume: int = 72, muted: bool = False):
        super().__init__(parent)
        self._tracks: list[Track] = []
        self._index = 0
        self._volume = max(0, min(100, int(volume)))
        self._muted = bool(muted)
        self._error_message = ""
        self._error_kind = ""
        self._want_playing = False
        self._device_ok = True
        self._handling_failure = False
        self._consecutive_failures = 0
        self._generation = 0
        self._end_advance_pending = False
        self._last_device_desc = ""

        self._player = QMediaPlayer(self)
        self._output = QAudioOutput(self)
        self._player.setAudioOutput(self._output)
        self._apply_volume()

        self._progress_timer = QTimer(self)
        self._progress_timer.setInterval(250)
        self._progress_timer.timeout.connect(self._emit_progress)

        self._player.playbackStateChanged.connect(self._on_playback_state_changed)
        self._player.mediaStatusChanged.connect(self._on_media_status_changed)
        self._player.errorOccurred.connect(self._on_player_error)
        self._media_devices = QMediaDevices(self)
        self._player.positionChanged.connect(self._on_position_changed)
        self._player.durationChanged.connect(self._on_duration_changed)
        try:
            self._media_devices.audioOutputsChanged.connect(self._on_audio_outputs_changed)
        except Exception:  # pragma: no cover
            log.exception("监听音频设备变化失败")
        self._refresh_audio_device(initial=True)

    # ------------------------------------------------------------------ 属性
    @property
    def tracks(self) -> list[Track]:
        return list(self._tracks)

    @property
    def current_index(self) -> int:
        return self._index

    @property
    def current_track(self) -> Track | None:
        if 0 <= self._index < len(self._tracks):
            return self._tracks[self._index]
        return None

    @property
    def volume(self) -> int:
        return self._volume

    @property
    def muted(self) -> bool:
        return self._muted

    @property
    def error_message(self) -> str:
        return self._error_message

    @property
    def error_kind(self) -> str:
        return self._error_kind

    @property
    def duration_ms(self) -> int:
        try:
            d = int(self._player.duration())
        except Exception:
            d = 0
        return max(0, d)

    @property
    def position_ms(self) -> int:
        try:
            p = int(self._player.position())
        except Exception:
            p = 0
        return max(0, p)

    @property
    def is_playing(self) -> bool:
        return self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    @property
    def is_paused(self) -> bool:
        return self._player.playbackState() == QMediaPlayer.PlaybackState.PausedState

    @property
    def device_ok(self) -> bool:
        return self._device_ok

    def state_key(self) -> str:
        """供界面显示的简短状态文案。"""
        if self._error_kind == "no-tracks":
            return "尚未添加歌曲"
        if self._error_kind == "no-device" or not self._device_ok:
            return "音频设备不可用"
        if self._error_kind == "playback":
            return "播放遇到问题"
        if self.is_playing:
            return "正在播放"
        if self._error_message:
            return "播放遇到问题"
        return "已暂停" if self._tracks else "等待播放"

    # ------------------------------------------------------------------ 错误提示
    def _set_error(self, message: str, kind: str) -> None:
        if message == self._error_message and kind == self._error_kind:
            return
        self._error_message = message
        self._error_kind = kind
        if message:
            log.warning("提示[%s]: %s", kind, message)
        self.errorChanged.emit(message, kind)
        self.nowPlayingChanged.emit()

    def _clear_error(self, kind: str | None = None) -> None:
        if not self._error_message:
            return
        if kind is None or self._error_kind == kind:
            self._error_message = ""
            self._error_kind = ""
            self.errorChanged.emit("", "")
            self.nowPlayingChanged.emit()

    # ------------------------------------------------------------------ 音量
    def _apply_volume(self) -> None:
        self._output.setVolume(self._volume / 100.0)
        self._output.setMuted(self._muted)

    def set_volume(self, volume: int) -> None:
        volume = max(0, min(100, int(volume)))
        if volume == self._volume:
            return
        self._volume = volume
        self._output.setVolume(volume / 100.0)
        self.volumeChanged.emit(self._volume, self._muted)

    def set_muted(self, muted: bool) -> None:
        muted = bool(muted)
        if muted == self._muted:
            return
        self._muted = muted
        self._output.setMuted(muted)
        self.volumeChanged.emit(self._volume, self._muted)

    def toggle_mute(self) -> None:
        self.set_muted(not self._muted)

    # ------------------------------------------------------------------ 音频设备
    def _probe_device(self):
        try:
            device = QMediaDevices.defaultAudioOutput()
        except Exception:  # pragma: no cover
            log.exception("查询默认音频输出设备失败")
            return None, False
        ok = (not device.isNull()) and bool(device.id())
        return device, ok

    def _refresh_audio_device(self, initial: bool = False) -> bool:
        device, ok = self._probe_device()
        changed = ok != self._device_ok
        self._device_ok = ok
        if ok:
            desc = device.description() or "默认输出设备"
            if initial or changed or desc != self._last_device_desc:
                try:
                    self._output.setDevice(device)
                except Exception:  # pragma: no cover
                    log.exception("设置音频输出设备失败")
                self._last_device_desc = desc
                log.info("音频输出设备：%s", desc)
        elif initial or changed:
            log.warning("未检测到可用的音频输出设备")
        return ok

    def _on_audio_outputs_changed(self, *_args) -> None:
        was_ok = self._device_ok
        was_playing = self.is_playing
        ok = self._refresh_audio_device()
        if not ok:
            if was_playing:
                try:
                    self._player.pause()
                except Exception:
                    pass
            self._progress_timer.stop()
            self._set_error(MSG_NO_DEVICE, "no-device")
            return
        # 设备恢复
        if not was_ok:
            if self._error_kind == "no-device":
                self._clear_error("no-device")
            if self._want_playing and self._tracks:
                self._load_current(autoplay=True)
        elif self._error_kind == "no-device":
            self._clear_error("no-device")
            if self._want_playing and self._tracks and not self.is_playing:
                self._load_current(autoplay=True)

    # ------------------------------------------------------------------ 歌单
    def set_playlist(self, tracks: list[Track], start_index: int = 0, autoplay: bool = True) -> None:
        self._generation += 1
        self._tracks = list(tracks)
        self._index = start_index % len(self._tracks) if self._tracks else 0
        self._handling_failure = False
        self._consecutive_failures = 0
        self._end_advance_pending = False
        self._want_playing = bool(autoplay) and bool(self._tracks)
        self._progress_timer.stop()

        if not self._tracks:
            self._index = 0
            try:
                self._player.stop()
                self._player.setSource(QUrl())
            except Exception:
                pass
            self._set_error(MSG_NO_TRACKS, "no-tracks")
            self.nowPlayingChanged.emit()
            self.progressChanged.emit(0, 0)
            self.playbackChanged.emit(False)
            return

        # 新歌单：清空旧的播放错误 / 无设备错误（设备状态会重新探测）
        if self._error_kind in ("playback", "no-tracks", "no-device"):
            self._error_message = ""
            self._error_kind = ""
            self.errorChanged.emit("", "")
        self.nowPlayingChanged.emit()
        self._load_current(autoplay=bool(autoplay))
        self.playbackChanged.emit(self.is_playing)

    def _load_current(self, autoplay: bool = True) -> None:
        track = self.current_track
        if track is None:
            return
        self._handling_failure = False
        self._end_advance_pending = False
        self._progress_timer.stop()
        self._want_playing = bool(autoplay)
        try:
            self._player.stop()
            self._player.setSource(QUrl.fromLocalFile(track.path))
        except Exception:
            log.exception("加载音频失败：%s", track.path)
            self._fail_current(MSG_BAD_FILE)
            return
        log.info("载入曲目 #%d：%s", self._index + 1, track.path)
        self.nowPlayingChanged.emit()
        self.progressChanged.emit(0, 0)

        if not self._refresh_audio_device():
            self._set_error(MSG_NO_DEVICE, "no-device")
            self.playbackChanged.emit(False)
            return
        if self._error_kind == "no-device":
            self._clear_error("no-device")

        if autoplay:
            self._player.play()
            self._progress_timer.start()
            self.playbackChanged.emit(self.is_playing)
        else:
            # 仅在暂停态预加载，不自动发声
            self.playbackChanged.emit(False)

    # ------------------------------------------------------------------ 播放控制
    def play(self) -> None:
        if not self._tracks:
            self._set_error(MSG_NO_TRACKS, "no-tracks")
            return
        if not self._refresh_audio_device():
            self._set_error(MSG_NO_DEVICE, "no-device")
            return
        if self._error_kind == "no-device":
            self._clear_error("no-device")
        self._want_playing = True
        state = self._player.playbackState()
        if self._player.error() != QMediaPlayer.Error.NoError or self._player.mediaStatus() == QMediaPlayer.MediaStatus.InvalidMedia:
            self._consecutive_failures = 0
            self._handling_failure = False
            self._load_current(autoplay=True)
            return
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self._progress_timer.start()
            return
        if self._player.mediaStatus() in (QMediaPlayer.MediaStatus.NoMedia, QMediaPlayer.MediaStatus.EndOfMedia):
            self._load_current(autoplay=True)
            return
        self._player.play()
        self._progress_timer.start()

    def pause(self) -> None:
        self._want_playing = False
        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
        self._progress_timer.stop()

    def toggle_play(self) -> None:
        if self.is_playing:
            self.pause()
        else:
            self.play()

    def next_track(self) -> None:
        if not self._tracks:
            return
        self._generation += 1
        self._index = (self._index + 1) % len(self._tracks)
        self._consecutive_failures = 0
        if self._error_kind == "playback":
            self._clear_error("playback")
        self._load_current(autoplay=True)

    def previous_track(self) -> None:
        if not self._tracks:
            return
        self._generation += 1
        self._index = (self._index - 1) % len(self._tracks)
        self._consecutive_failures = 0
        if self._error_kind == "playback":
            self._clear_error("playback")
        self._load_current(autoplay=True)

    def seek(self, position_ms: int) -> None:
        if not self._tracks:
            return
        dur = self.duration_ms
        if dur <= 0:
            return
        pos = max(0, min(dur, int(position_ms)))
        self._player.setPosition(pos)
        self.progressChanged.emit(pos, dur)

    # ------------------------------------------------------------------ 信号响应
    def _on_playback_state_changed(self, state) -> None:
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        if playing:
            self._progress_timer.start()
            self._refresh_audio_device()
            self._consecutive_failures = 0
            if self._error_kind in ("playback", "no-device") and self._device_ok:
                self._clear_error(self._error_kind)
        else:
            self._progress_timer.stop()
            self._emit_progress()
        log.info("播放状态：%s", "playing" if playing else ("paused" if state == QMediaPlayer.PlaybackState.PausedState else "stopped"))
        self.playbackChanged.emit(playing)
        self.nowPlayingChanged.emit()

    def _on_media_status_changed(self, status) -> None:
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            if self._want_playing and self._tracks and not self._end_advance_pending:
                self._end_advance_pending = True
                gen = self._generation
                QTimer.singleShot(40, lambda: self._advance_after_end(gen))
        elif status == QMediaPlayer.MediaStatus.InvalidMedia:
            if self._player.error() == QMediaPlayer.Error.NoError:
                self._fail_current(MSG_BAD_FILE)

    def _advance_after_end(self, gen: int) -> None:
        self._end_advance_pending = False
        if gen != self._generation or not self._tracks or not self._want_playing:
            return
        self._index = (self._index + 1) % len(self._tracks)
        self._load_current(autoplay=True)

    def _on_player_error(self, error, error_string: str) -> None:
        if error == QMediaPlayer.Error.NoError:
            return
        log.warning("播放器错误：%s (%s)", error, error_string)
        self._fail_current(_friendly_error(error, error_string))

    def _fail_current(self, detail: str) -> None:
        if self._handling_failure:
            return
        self._handling_failure = True
        self._progress_timer.stop()
        track = self.current_track
        title = track.title if track else "当前歌曲"
        if detail == MSG_NO_DEVICE or not self._device_ok:
            self._set_error(MSG_NO_DEVICE, "no-device")
            self.playbackChanged.emit(False)
            return
        if not self._want_playing:
            self._set_error(f"无法播放《{title}》：{detail}", "playback")
            self.playbackChanged.emit(False)
            return
        self._consecutive_failures += 1
        if self._consecutive_failures >= max(1, len(self._tracks)):
            self._consecutive_failures = 0
            self._want_playing = False
            self._set_error(MSG_ALL_FAILED, "playback")
            self.playbackChanged.emit(False)
            return
        self._set_error(f"无法播放《{title}》，正在尝试下一首…", "playback")
        gen = self._generation
        QTimer.singleShot(900, lambda: self._advance_after_failure(gen))

    def _advance_after_failure(self, gen: int) -> None:
        if gen != self._generation or not self._tracks or not self._want_playing:
            return
        self._index = (self._index + 1) % len(self._tracks)
        self._load_current(autoplay=True)

    def _on_position_changed(self, pos: int) -> None:
        self.progressChanged.emit(max(0, int(pos)), self.duration_ms)

    def _on_duration_changed(self, dur: int) -> None:
        self.progressChanged.emit(self.position_ms, max(0, int(dur)))

    def _emit_progress(self) -> None:
        if not self._tracks:
            return
        self.progressChanged.emit(self.position_ms, self.duration_ms)

    def shutdown(self) -> None:
        self._want_playing = False
        self._progress_timer.stop()
        try:
            self._player.stop()
            self._player.setSource(QUrl())
        except Exception:
            pass
