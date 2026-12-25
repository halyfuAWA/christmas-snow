"""节日风控制面板：自定义无边框圆角卡片 + 自绘控件。"""
from __future__ import annotations

import logging
import math

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QCloseEvent,
    QColor,
    QFont,
    QFontMetricsF,
    QGuiApplication,
    QKeySequence,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QShortcut,
)
from PySide6.QtWidgets import QWidget

from .icons import app_icon, draw_icon, paint_badge_icon
from .theme import (
    CREAM,
    DANGER,
    GOLD,
    GOLD_BRIGHT,
    GOLD_DEEP,
    MUTED,
    OK_GREEN,
    display_font,
    latin_font,
    qcolor,
    ui_font,
)
from .widgets import (
    IconButton,
    PillButton,
    PlayButton,
    SnowGlobe,
    SoftSlider,
    ToggleSwitch,
    paint_panel_background,
)

log = logging.getLogger(__name__)

SHADOW = 16
CARD_W = 480
CARD_H = 311
WINDOW_W = CARD_W + SHADOW * 2       # 512
BASE_H = CARD_H + SHADOW * 2         # 343
BANNER_EXTRA = 44
CARD_RADIUS = 25.0

LEFT = SHADOW + 22                   # 38
RIGHT = SHADOW + CARD_W - 22         # 474
DIVIDER_Y = 260
FOOTER_CENTER_Y = 288


def format_time(ms: int) -> str:
    sec = max(0, int(ms) // 1000)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def _draw_sparkle(p: QPainter, center: QPointF, radius: float, color: QColor) -> None:
    path = QPainterPath()
    for i in range(8):
        ang = -math.pi / 2.0 + i * math.pi / 4.0
        rad = radius if i % 2 == 0 else radius * 0.30
        pt = QPointF(center.x() + math.cos(ang) * rad, center.y() + math.sin(ang) * rad)
        if i == 0:
            path.moveTo(pt)
        else:
            path.lineTo(pt)
    path.closeSubpath()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    p.drawPath(path)


class ControlPanel(QWidget):
    sigPlayPause = Signal()
    sigPrev = Signal()
    sigNext = Signal()
    sigMute = Signal()
    sigVolume = Signal(int)
    sigSeek = Signal(int)
    sigSnowToggled = Signal(bool)
    sigDensityCycle = Signal()
    sigChooseSongs = Signal()
    sigHideToTray = Signal()
    sigQuit = Signal()
    sigMoved = Signal(QPoint)

    def __init__(self, parent: QWidget | None = None):
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        super().__init__(parent, flags)
        self.setObjectName("ChristmasSnowPanel")
        self.setWindowTitle("圣诞雪夜")
        self.setWindowIcon(app_icon())
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFixedSize(WINDOW_W, BASE_H)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._allow_close = False
        self._drag_offset: QPoint | None = None
        self._banner_text = ""
        self._banner_extra = 0
        self._card_h = CARD_H

        self._title = "等待播放"
        self._state_text = "等待播放"
        self._state_color = QColor(MUTED)
        self._index_text = "00 / 00"
        self._playing = False
        self._dur_ms = 0
        self._pos_ms = 0
        self._seeking = False
        self._volume = 72
        self._muted = False

        # ---- 子控件 ----
        self.tray_btn = IconButton("tray", self, tooltip="隐藏到系统托盘", color=qcolor(MUTED), hover_color=CREAM)
        self.close_btn = IconButton(
            "close", self, tooltip="退出圣诞雪夜", color=qcolor(MUTED), hover_color=QColor("#FFE9E4"),
            hover_bg=QColor(196, 74, 66, 64),
        )
        self.globe = SnowGlobe(self)
        self.play_btn = PlayButton(self)
        self.prev_btn = IconButton("prev", self, size=28, icon_size=16, tooltip="上一首", color=QColor("#C6D9D1"), hover_color=CREAM)
        self.next_btn = IconButton("next", self, size=28, icon_size=16, tooltip="下一首", color=QColor("#C6D9D1"), hover_color=CREAM)
        self.mute_btn = IconButton("volume", self, size=28, icon_size=18, tooltip="静音 / 取消静音（M）", color=QColor("#C6D9D1"), hover_color=CREAM)
        self.progress = SoftSlider(self, accent=GOLD, height=22)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.progress.setEnabled(False)
        self.progress.setAccessibleName("播放进度")
        self.volume = SoftSlider(self, accent=GOLD, height=22)
        self.volume.setRange(0, 100)
        self.volume.setValue(self._volume)
        self.volume.setAccessibleName("音量")
        self.volume.setToolTip("音量")
        self.snow_toggle = ToggleSwitch(self, checked=True)
        self.snow_toggle.setToolTip("开启 / 关闭桌面雪花（S）")
        self.density_btn = PillButton("落雪", "snow", self, width=62, height=30, font_size=11, icon_size=12,
                                      tooltip="切换雪花浓度：轻雪 → 落雪 → 风雪")
        self.choose_btn = PillButton("选择歌曲", "folder", self, width=120, height=34, accent=True,
                                     tooltip="选择本地圣诞歌曲（Ctrl+O）")
        self.choose_btn.setAccessibleName("选择本地歌曲")

        # ---- 布局 ----
        self._layout_widgets()

        # ---- 信号 ----
        self.tray_btn.clicked.connect(self.sigHideToTray.emit)
        self.close_btn.clicked.connect(self.sigQuit.emit)
        self.play_btn.clicked.connect(self.sigPlayPause.emit)
        self.prev_btn.clicked.connect(self.sigPrev.emit)
        self.next_btn.clicked.connect(self.sigNext.emit)
        self.globe.doubleClicked.connect(self.sigNext.emit)
        self.mute_btn.clicked.connect(self.sigMute.emit)
        self.snow_toggle.toggled.connect(self.sigSnowToggled.emit)
        self.density_btn.clicked.connect(self.sigDensityCycle.emit)
        self.choose_btn.clicked.connect(self.sigChooseSongs.emit)

        self.progress.sliderPressed.connect(self._on_seek_started)
        self.progress.sliderReleased.connect(self._on_seek_finished)
        self.progress.valueChanged.connect(self._on_progress_value_changed)
        self.volume.valueChanged.connect(self._on_volume_changed)

        # 仅在面板处于前台时生效的快捷键
        self._shortcuts: list[QShortcut] = []
        for seq, slot in (
            (QKeySequence("Space"), self.sigPlayPause.emit),
            (QKeySequence("M"), self.sigMute.emit),
            (QKeySequence("S"), self._toggle_snow_from_key),
            (QKeySequence("Ctrl+O"), self.sigChooseSongs.emit),
        ):
            sc = QShortcut(seq, self)
            # 面板所在顶层窗口处于激活状态时生效；面板不在前台时不抢占其他程序的快捷键
            sc.setContext(Qt.ShortcutContext.WindowShortcut)
            sc.activated.connect(slot)
            self._shortcuts.append(sc)

    # ------------------------------------------------------------------ 布局
    def _layout_widgets(self) -> None:
        self.tray_btn.setGeometry(410, 26, 30, 30)
        self.close_btn.setGeometry(444, 26, 30, 30)
        self.globe.setGeometry(38, 80, 122, 122)
        self.progress.setGeometry(173, 151, 308, 22)
        self.prev_btn.setGeometry(179, 203, 28, 28)
        self.play_btn.setGeometry(211, 193, 48, 48)
        self.next_btn.setGeometry(263, 203, 28, 28)
        self.mute_btn.setGeometry(316, 203, 28, 28)
        self.volume.setGeometry(348, 206, 90, 22)
        fy = FOOTER_CENTER_Y + self._banner_extra
        self.snow_toggle.setGeometry(38, fy - 12, 42, 24)
        self.density_btn.setGeometry(144, fy - 15, 62, 30)
        self.choose_btn.setGeometry(354, fy - 17, 120, 34)

    def _toggle_snow_from_key(self) -> None:
        if self.snow_toggle.isEnabled():
            self.snow_toggle.click()

    # ------------------------------------------------------------------ 外部状态接口
    def set_now_playing(self, index: int, total: int, title: str, state_text: str, state_color: QColor, playing: bool) -> None:
        self._title = title or "等待播放"
        self._state_text = state_text
        self._state_color = QColor(state_color)
        self._index_text = f"{index + 1:02d} / {total:02d}" if total > 0 else "00 / 00"
        self._playing = bool(playing)
        self.play_btn.set_playing(self._playing)
        self.play_btn.setToolTip("暂停（空格键）" if self._playing else "播放（空格键）")
        self.update()

    def set_progress(self, position_ms: int, duration_ms: int) -> None:
        duration_ms = max(0, int(duration_ms))
        position_ms = max(0, int(position_ms))
        self._dur_ms = duration_ms
        if self._seeking:
            self.update()
            return
        self._pos_ms = min(position_ms, duration_ms) if duration_ms > 0 else 0
        self.progress.blockSignals(True)
        if duration_ms > 0:
            if self.progress.maximum() != duration_ms:
                self.progress.setRange(0, duration_ms)
                self.progress.setSingleStep(max(1, duration_ms // 200))
                self.progress.setPageStep(max(1, duration_ms // 20))
            self.progress.setValue(self._pos_ms)
            self.progress.setEnabled(True)
        else:
            self.progress.setRange(0, 1)
            self.progress.setValue(0)
            self.progress.setEnabled(False)
        self.progress.blockSignals(False)
        self.update()

    def set_volume(self, volume: int, muted: bool) -> None:
        volume = max(0, min(100, int(volume)))
        self._volume = volume
        self._muted = bool(muted)
        self.volume.blockSignals(True)
        self.volume.setValue(volume)
        self.volume.blockSignals(False)
        self._sync_mute_icon()
        self.update()

    def _sync_mute_icon(self) -> None:
        if self._muted or self._volume <= 0:
            icon = "mute"
        elif self._volume < 48:
            icon = "volume_low"
        else:
            icon = "volume"
        self.mute_btn.set_icon(icon)
        self.mute_btn.setToolTip("取消静音（M）" if self._muted else "静音（M）")
        self.mute_btn.setAccessibleName("取消静音" if self._muted else "静音")

    def set_snow_enabled(self, enabled: bool) -> None:
        self.snow_toggle.setChecked(bool(enabled))

    def set_density_label(self, label: str) -> None:
        self.density_btn.setText(label)
        self.density_btn.update()

    def set_banner(self, message: str) -> None:
        message = (message or "").strip()
        if message == self._banner_text:
            return
        self._banner_text = message
        new_extra = BANNER_EXTRA if message else 0
        if new_extra != self._banner_extra:
            self._banner_extra = new_extra
            self.setFixedSize(WINDOW_W, BASE_H + new_extra)
            self._layout_widgets()
            self._ensure_on_screen()
        self.update()

    def banner_text(self) -> str:
        return self._banner_text

    # ------------------------------------------------------------------ 位置
    def place_initial(self, saved_x: int | None, saved_y: int | None) -> None:
        if saved_x is not None and saved_y is not None and self._position_is_visible(saved_x, saved_y):
            self.move(int(saved_x), int(saved_y))
            return
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        x = avail.right() - self.width() - 25 + 1
        y = avail.bottom() - self.height() - 25 + 1
        self.move(max(avail.left(), x), max(avail.top(), y))

    def _position_is_visible(self, x: int, y: int) -> bool:
        rect = QRect(int(x), int(y), self.width(), self.height())
        for screen in QGuiApplication.screens():
            avail = screen.availableGeometry()
            inter = avail.intersected(rect)
            # 至少标题栏与大部分面板可见，避免显示器变化后窗口“丢失”
            if inter.width() >= min(220, rect.width()) and inter.height() >= min(120, rect.height()):
                return True
        return False

    def _ensure_on_screen(self) -> None:
        screen = QGuiApplication.screenAt(self.frameGeometry().center()) or QGuiApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        x, y = self.x(), self.y()
        if x + self.width() > avail.right() + 1:
            x = avail.right() + 1 - self.width()
        if y + self.height() > avail.bottom() + 1:
            y = avail.bottom() + 1 - self.height()
        x = max(avail.left(), x)
        y = max(avail.top(), y)
        if (x, y) != (self.x(), self.y()):
            self.move(x, y)

    def show_panel(self) -> None:
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus(Qt.FocusReason.ActiveWindowFocusReason)

    def allow_close(self, allow: bool = True) -> None:
        self._allow_close = bool(allow)

    # ------------------------------------------------------------------ 交互事件
    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            target = event.globalPosition().toPoint() - self._drag_offset
            screen = QGuiApplication.screenAt(target + QPoint(self.width() // 2, 24)) or QGuiApplication.screenAt(target)
            if screen is not None:
                avail = screen.availableGeometry()
                min_x = avail.left() - self.width() + 120
                max_x = avail.right() - 120 + 1
                min_y = avail.top()
                max_y = avail.bottom() - 48 + 1
                target.setX(max(min_x, min(max_x, target.x())))
                target.setY(max(min_y, min(max_y, target.y())))
            self.move(target)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._drag_offset is not None:
            self._drag_offset = None
            self.unsetCursor()
            self.sigMoved.emit(self.pos())
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._allow_close:
            super().closeEvent(event)
            return
        event.ignore()
        self.hide()
        self.sigHideToTray.emit()

    # ------------------------------------------------------------------ 滑杆回调
    def _on_seek_started(self) -> None:
        if self._dur_ms <= 0:
            return
        self._seeking = True
        self.update()

    def _on_seek_finished(self) -> None:
        if not self._seeking:
            return
        value = int(self.progress.value())
        self._seeking = False
        self._pos_ms = value
        self.sigSeek.emit(value)
        self.update()

    def _on_progress_value_changed(self, value: int) -> None:
        if self._seeking:
            self.update()

    def _on_volume_changed(self, value: int) -> None:
        self._volume = int(value)
        self._sync_mute_icon()
        self.sigVolume.emit(self._volume)

    # ------------------------------------------------------------------ 绘制
    def _display_pos_ms(self) -> int:
        if self._seeking:
            return int(self.progress.value())
        return self._pos_ms

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing | QPainter.RenderHint.SmoothPixmapTransform, True)
        card = QRectF(SHADOW, SHADOW, CARD_W, self._card_h + self._banner_extra)
        paint_panel_background(p, float(self.width()), float(self.height()), float(SHADOW), card)

        # 标题栏
        paint_badge_icon(p, QRectF(LEFT, 26, 30, 30))
        p.setFont(ui_font(15, QFont.Weight.DemiBold))
        p.setPen(CREAM)
        p.drawText(QRectF(78, 23, 220, 23), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), "圣诞雪夜")
        p.setFont(latin_font(8, QFont.Weight.DemiBold, spacing=1.65))
        p.setPen(qcolor(GOLD, 178))
        p.drawText(QRectF(79, 44, 230, 14), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), "CHRISTMAS SNOW")

        # 装饰分隔线
        div = QLinearGradient(LEFT, 0, RIGHT, 0)
        div.setColorAt(0.0, qcolor(GOLD, 0))
        div.setColorAt(0.18, qcolor(GOLD, 55))
        div.setColorAt(0.55, qcolor(GOLD, 28))
        div.setColorAt(1.0, qcolor(GOLD, 34))
        p.setPen(QPen(QBrush(div), 1.0))
        p.drawLine(QPointF(LEFT, DIVIDER_Y + 0.5), QPointF(RIGHT, DIVIDER_Y + 0.5))

        # “Merry Christmas” 金色手写体
        mc_font = display_font(26, italic=True)
        p.setFont(mc_font)
        mc_rect = QRectF(180, 64, 294, 36)
        p.setPen(QColor(0, 0, 0, 70))
        p.drawText(mc_rect.translated(0, 1.2), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), "Merry Christmas")
        mc_grad = QLinearGradient(180, 66, 370, 98)
        mc_grad.setColorAt(0.0, QColor("#FFF3D8"))
        mc_grad.setColorAt(0.48, QColor("#F5D391"))
        mc_grad.setColorAt(1.0, QColor("#D8A85B"))
        p.setPen(QPen(QBrush(mc_grad), 1.0))
        p.drawText(mc_rect, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), "Merry Christmas")
        mc_w = QFontMetricsF(mc_font).horizontalAdvance("Merry Christmas")
        sx = min(RIGHT - 10.0, 180.0 + mc_w + 16.0)
        _draw_sparkle(p, QPointF(sx, 78.0), 6.0, qcolor(GOLD_BRIGHT, 220))
        _draw_sparkle(p, QPointF(sx + 11.0, 89.0), 2.8, qcolor(GOLD, 180))

        # 状态行
        dot_x, dot_y = 185.0, 116.0
        if self._playing:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor(self._state_color, 48))
            p.drawEllipse(QPointF(dot_x, dot_y), 5.6, 5.6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._state_color)
        p.drawEllipse(QPointF(dot_x, dot_y), 2.9, 2.9)
        p.setFont(ui_font(11, QFont.Weight.Medium, spacing=0.3))
        p.setPen(qcolor("#AAC9BD"))
        p.drawText(QRectF(194, 105, 170, 22), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), self._state_text)
        p.setFont(latin_font(10, QFont.Weight.DemiBold, spacing=0.7))
        p.setPen(qcolor("#86A69A"))
        p.drawText(QRectF(330, 105, RIGHT - 330, 22), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), self._index_text)

        # 曲目标题（超长自动省略）
        title_font = ui_font(15, QFont.Weight.DemiBold)
        p.setFont(title_font)
        p.setPen(CREAM)
        fm_title = QFontMetricsF(title_font)
        elided = fm_title.elidedText(self._title, Qt.TextElideMode.ElideRight, 294.0)
        p.drawText(QRectF(180, 126, 294, 23), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), elided)

        # 时间标签
        pos = self._display_pos_ms()
        p.setFont(latin_font(10, QFont.Weight.Medium))
        p.setPen(qcolor("#92B0A4"))
        p.drawText(QRectF(180, 175, 90, 15), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), format_time(pos))
        dur_text = format_time(self._dur_ms) if self._dur_ms > 0 else "00:00"
        p.drawText(QRectF(384, 175, 90, 15), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), dur_text)

        # 音量百分比
        p.setFont(latin_font(10, QFont.Weight.Medium, spacing=0.2))
        p.setPen(qcolor("#B9D0C6" if not self._muted else "#7E9C91"))
        vol_text = "静音" if self._muted else f"{self._volume}%"
        p.drawText(QRectF(432, 207, 42, 20), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), vol_text)

        # 雪花球下方题字
        p.setFont(display_font(10, italic=True))
        p.setPen(qcolor(GOLD, 158))
        p.drawText(QRectF(24, 209, 150, 18), int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter), "Let it snow, let it snow…")

        # 底部：雪花开关标签 / 点击穿透状态
        fy = FOOTER_CENTER_Y + self._banner_extra
        p.setFont(ui_font(12, QFont.Weight.Medium))
        p.setPen(qcolor(CREAM, 228))
        p.drawText(QRectF(88, fy - 11, 54, 22), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), "桌面雪花")
        p.setFont(ui_font(10, QFont.Weight.Normal))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcolor(OK_GREEN, 205))
        p.drawEllipse(QPointF(229.0, float(fy)), 2.5, 2.5)
        p.setPen(qcolor("#86A79B"))
        p.drawText(QRectF(236, fy - 10, 114, 20), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), "点击穿透 · 不挡操作")

        # 横幅提示
        if self._banner_text:
            self._paint_banner(p)
        p.end()

    def _paint_banner(self, p: QPainter) -> None:
        rect = QRectF(LEFT, 270, RIGHT - LEFT, 34)
        p.setPen(QPen(qcolor(DANGER, 72), 1.0))
        p.setBrush(qcolor(DANGER, 20))
        p.drawRoundedRect(rect, 10.0, 10.0)
        draw_icon(p, "alert", QRectF(rect.left() + 11.0, rect.top() + 9.0, 16.0, 16.0), DANGER, stroke=1.8)
        font = ui_font(11, QFont.Weight.Medium)
        fm = QFontMetricsF(font)
        text_rect_w = rect.width() - 46.0
        text = fm.elidedText(self._banner_text, Qt.TextElideMode.ElideRight, text_rect_w)
        p.setFont(font)
        p.setPen(QColor("#F8DCAE"))
        p.drawText(QRectF(rect.left() + 35.0, rect.top(), text_rect_w + 2.0, rect.height()),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), text)
