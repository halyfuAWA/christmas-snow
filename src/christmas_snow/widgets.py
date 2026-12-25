"""自绘控件：按钮、滑杆、开关、雪花球与面板背景。"""
from __future__ import annotations

import math
import random

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QConicalGradient,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QAbstractButton, QSlider, QWidget

from .icons import draw_icon
from .theme import CREAM, GOLD, GOLD_BRIGHT, GOLD_DEEP, MUTED, display_font, qcolor, ui_font


def blend_color(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, float(t)))
    return QColor(
        int(round(a.red() + (b.red() - a.red()) * t)),
        int(round(a.green() + (b.green() - a.green()) * t)),
        int(round(a.blue() + (b.blue() - a.blue()) * t)),
        int(round(a.alpha() + (b.alpha() - a.alpha()) * t)),
    )


class _HoverMixin:
    """维护 0→1 的悬停进度，用于轻量过渡。"""

    def _init_hover(self, duration: int = 130) -> None:
        self._hover = 0.0
        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(duration)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover_value)

    def _on_hover_value(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _animate_hover(self, target: float) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(float(self._hover))
        self._hover_anim.setEndValue(float(target))
        self._hover_anim.start()


class IconButton(_HoverMixin, QAbstractButton):
    def __init__(
        self,
        icon_name: str,
        parent: QWidget | None = None,
        *,
        size: int = 32,
        icon_size: int = 18,
        tooltip: str = "",
        color: QColor | None = None,
        hover_color: QColor | None = None,
        hover_bg: QColor | None = None,
        radius: float = 10.0,
        icon_stroke: float = 1.8,
    ):
        super().__init__(parent)
        self._icon_name = icon_name
        self._icon_size = icon_size
        self._color = QColor(color) if color is not None else QColor(MUTED)
        self._hover_color = QColor(hover_color) if hover_color is not None else QColor(CREAM)
        self._hover_bg = QColor(hover_bg) if hover_bg is not None else QColor(255, 255, 255, 20)
        self._radius = radius
        self._stroke = icon_stroke
        self._init_hover(130)
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        if tooltip:
            self.setToolTip(tooltip)
            self.setAccessibleName(tooltip)

    def set_icon(self, name: str) -> None:
        if name != self._icon_name:
            self._icon_name = name
            self.update()

    def enterEvent(self, event) -> None:
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._animate_hover(0.0)
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        if self._hover > 0.004:
            bg = QColor(self._hover_bg)
            bg.setAlpha(int(round(bg.alpha() * self._hover)))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), self._radius, self._radius)
        color = blend_color(self._color, self._hover_color, self._hover)
        if self.isDown():
            color = blend_color(color, GOLD_BRIGHT, 0.5)
        pad = (self.width() - self._icon_size) / 2.0
        icon_rect = QRectF(pad, pad, self._icon_size, self._icon_size)
        if self.isDown():
            icon_rect.translate(0, 0.6)
        draw_icon(p, self._icon_name, icon_rect, color, stroke=self._stroke)
        p.end()


class PlayButton(_HoverMixin, QAbstractButton):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._playing = False
        self._init_hover(150)
        self.setFixedSize(48, 48)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setToolTip("播放 / 暂停（空格键）")
        self.setAccessibleName("播放或暂停")

    def set_playing(self, playing: bool) -> None:
        if playing != self._playing:
            self._playing = playing
            self.update()

    def enterEvent(self, event) -> None:
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._animate_hover(0.0)
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        hover = self._hover
        pressed = self.isDown()
        center = QPointF(self.width() / 2.0, self.height() / 2.0 + (0.7 if pressed else 0.0))
        r = 21.2 + 1.0 * hover
        # 外发光
        glow = QRadialGradient(center, r + 4.5)
        glow.setColorAt(0.0, QColor(244, 205, 130, int(85 + 55 * hover)))
        glow.setColorAt(0.72, QColor(244, 205, 130, int(36 + 28 * hover)))
        glow.setColorAt(1.0, QColor(244, 205, 130, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(center, r + 4.5, r + 4.5)
        # 金色圆面
        rect = QRectF(center.x() - r, center.y() - r, r * 2, r * 2)
        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        grad.setColorAt(0.0, QColor("#FFF1CC"))
        grad.setColorAt(0.42, QColor("#F3CE86"))
        grad.setColorAt(1.0, QColor("#C89545") if not pressed else QColor("#B8863D"))
        p.setBrush(grad)
        p.setPen(QPen(QColor(255, 255, 255, 70), 1.1))
        p.drawEllipse(rect)
        # 内圈高光
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 50), 1.0))
        p.drawEllipse(rect.adjusted(2.4, 2.4, -2.4, -2.4))
        icon_color = QColor("#12231F")
        icon_size = 20.0
        icon_rect = QRectF(center.x() - icon_size / 2.0, center.y() - icon_size / 2.0, icon_size, icon_size)
        if pressed:
            icon_rect.translate(0, 0.4)
        if self._playing:
            draw_icon(p, "pause", icon_rect, icon_color, stroke=2.0)
        else:
            icon_rect.translate(1.0, 0.0)
            draw_icon(p, "play", icon_rect, icon_color, stroke=2.0)
        p.end()


class SoftSlider(QSlider):
    """圆润的进度/音量滑杆：支持点击跳转、拖动与平滑预览。"""

    def __init__(self, parent: QWidget | None = None, *, accent: QColor | None = None, height: int = 22):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self._accent = QColor(accent) if accent is not None else QColor(GOLD)
        self._hover = 0.0
        self._dragging = False
        self._init_hover()
        self.setFixedHeight(height)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setRange(0, 100)
        self.setSingleStep(1)
        self.setPageStep(10)
        self.valueChanged.connect(lambda _v: self.update())

    def _init_hover(self) -> None:
        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(120)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover)

    def _on_hover(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _animate_hover(self, target: float) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(float(self._hover))
        self._hover_anim.setEndValue(float(target))
        self._hover_anim.start()

    def enterEvent(self, event) -> None:
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        if not self._dragging:
            self._animate_hover(0.0)
        super().leaveEvent(event)

    # ---- 数值 <-> 坐标 ----
    def _margin(self) -> float:
        return 7.0

    def _ratio(self) -> float:
        lo, hi = self.minimum(), self.maximum()
        if hi <= lo:
            return 0.0
        return max(0.0, min(1.0, (self.value() - lo) / float(hi - lo)))

    def _x_for_value(self, value: float) -> float:
        lo, hi = self.minimum(), self.maximum()
        ratio = 0.0 if hi <= lo else max(0.0, min(1.0, (value - lo) / float(hi - lo)))
        return self._margin() + ratio * (self.width() - 2.0 * self._margin())

    def _value_for_x(self, x: float) -> int:
        lo, hi = self.minimum(), self.maximum()
        span = self.width() - 2.0 * self._margin()
        if span <= 1 or hi <= lo:
            return lo
        ratio = max(0.0, min(1.0, (x - self._margin()) / span))
        return int(round(lo + ratio * (hi - lo)))

    def _set_from_x(self, x: float) -> None:
        value = self._value_for_x(x)
        if value != self.value():
            self.setValue(value)

    # ---- 鼠标 ----
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled() and self.maximum() > self.minimum():
            self._dragging = True
            self.setSliderDown(True)
            self._set_from_x(event.position().x())
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._dragging:
            self._set_from_x(event.position().x())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._set_from_x(event.position().x())
            self._dragging = False
            self.setSliderDown(False)
            if not self.underMouse():
                self._animate_hover(0.0)
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event) -> None:
        # 避免误滚音量/进度：滚轮事件不处理，交还给父级
        event.ignore()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        cy = self.height() / 2.0
        x0 = self._margin()
        x1 = self.width() - self._margin()
        ratio = self._ratio()
        hx = x0 + ratio * (x1 - x0)
        enabled = self.isEnabled()
        track_h = 4.0
        track_rect = QRectF(x0, cy - track_h / 2.0, x1 - x0, track_h)
        # 轨道
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 26 if enabled else 14))
        p.drawRoundedRect(track_rect, track_h / 2.0, track_h / 2.0)
        # 已播放/已调节部分
        if hx > x0 + 0.3:
            fill_rect = QRectF(x0, cy - track_h / 2.0, max(track_h, hx - x0), track_h)
            grad = QLinearGradient(x0, 0, x1, 0)
            if enabled:
                grad.setColorAt(0.0, QColor(GOLD_DEEP))
                grad.setColorAt(1.0, QColor(GOLD_BRIGHT))
            else:
                grad.setColorAt(0.0, qcolor(GOLD_DEEP, 80))
                grad.setColorAt(1.0, qcolor(GOLD, 95))
            p.setBrush(grad)
            p.drawRoundedRect(fill_rect, track_h / 2.0, track_h / 2.0)
        # 手柄
        active = 1.0 if self._dragging else self._hover
        r = 4.8 + 1.5 * active
        if not enabled:
            r = 4.2
        if active > 0.01 and enabled:
            halo = QRadialGradient(QPointF(hx, cy), r + 6.0)
            halo.setColorAt(0.0, QColor(255, 226, 170, int(90 * active)))
            halo.setColorAt(1.0, QColor(255, 226, 170, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(halo)
            p.drawEllipse(QPointF(hx, cy), r + 6.0, r + 6.0)
        p.setPen(QPen(qcolor(GOLD_DEEP, 180 if enabled else 70), 1.1))
        p.setBrush(QColor("#FFF7E6") if enabled else QColor(190, 200, 195, 120))
        p.drawEllipse(QPointF(hx, cy), r, r)
        # 中心小点
        if enabled:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor(GOLD_DEEP, 210))
            p.drawEllipse(QPointF(hx, cy), 1.5, 1.5)
        p.end()


class ToggleSwitch(_HoverMixin, QAbstractButton):
    def __init__(self, parent: QWidget | None = None, *, checked: bool = True):
        super().__init__(parent)
        self._init_hover(120)
        self._pos = 1.0 if checked else 0.0
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(42, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAccessibleName("桌面雪花开关")
        self._pos_anim = QVariantAnimation(self)
        self._pos_anim.setDuration(170)
        self._pos_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._pos_anim.valueChanged.connect(self._on_pos)
        self.toggled.connect(self._animate_pos)

    def _on_pos(self, value) -> None:
        self._pos = float(value)
        self.update()

    def _animate_pos(self, checked: bool) -> None:
        self._pos_anim.stop()
        self._pos_anim.setStartValue(float(self._pos))
        self._pos_anim.setEndValue(1.0 if checked else 0.0)
        self._pos_anim.start()

    def setChecked(self, checked: bool) -> None:
        """静默同步状态（不播放动画），用于从配置恢复。"""
        self.blockSignals(True)
        super().setChecked(bool(checked))
        self.blockSignals(False)
        self._pos = 1.0 if checked else 0.0
        self.update()

    def enterEvent(self, event) -> None:
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._animate_hover(0.0)
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = max(0.0, min(1.0, self._pos))
        track = QRectF(1.5, 2.0, self.width() - 3.0, self.height() - 4.0)
        off_a, off_b = QColor("#1D3835"), QColor("#274541")
        on_a, on_b = QColor("#E8C275"), QColor("#C49345")
        grad = QLinearGradient(track.topLeft(), track.bottomRight())
        grad.setColorAt(0.0, blend_color(off_a, on_a, t))
        grad.setColorAt(1.0, blend_color(off_b, on_b, t))
        border = blend_color(QColor(255, 255, 255, 36), QColor(255, 236, 196, 140), t)
        p.setPen(QPen(border, 1.0))
        p.setBrush(grad)
        p.drawRoundedRect(track, track.height() / 2.0, track.height() / 2.0)
        # 关闭态的微小雪花提示
        if t < 0.5:
            col = QColor(255, 255, 255, int(85 * (1.0 - t * 2)))
            draw_icon(p, "snow", QRectF(track.left() + 7.0, track.center().y() - 5.0, 10.0, 10.0), col, stroke=2.0)
        # 滑块
        kr = 7.6 + 0.7 * self._hover
        kx = track.left() + track.height() / 2.0 + t * (track.width() - track.height())
        ky = track.center().y()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 55))
        p.drawEllipse(QPointF(kx, ky + 1.1), kr, kr)
        kg = QRadialGradient(QPointF(kx - 2.0, ky - 2.5), kr * 1.8)
        kg.setColorAt(0.0, QColor("#FFFFFF"))
        kg.setColorAt(0.6, QColor("#FFF3DC"))
        kg.setColorAt(1.0, QColor("#E6D2AE"))
        p.setBrush(kg)
        p.drawEllipse(QPointF(kx, ky), kr, kr)
        p.end()


class PillButton(_HoverMixin, QAbstractButton):
    def __init__(
        self,
        text: str,
        icon_name: str = "",
        parent: QWidget | None = None,
        *,
        width: int = 118,
        height: int = 34,
        accent: bool = False,
        tooltip: str = "",
        font_size: int = 12,
        icon_size: int = 15,
    ):
        super().__init__(parent)
        self._init_hover(130)
        self._icon_name = icon_name
        self._accent = accent
        self._font_size = font_size
        self._icon_size = icon_size
        self._pressed = False
        self.setFixedSize(width, height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setText(text)
        if tooltip:
            self.setToolTip(tooltip)
        self.setAccessibleName(tooltip or text)

    def enterEvent(self, event) -> None:
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._animate_hover(0.0)
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        h = self._hover
        rect = QRectF(0.6, 0.6, self.width() - 1.2, self.height() - 1.2)
        radius = rect.height() / 2.0
        font = ui_font(self._font_size, weight=QFont.Weight.Medium)
        fm = QFontMetricsF(font)
        text = self.text()
        text_w = fm.horizontalAdvance(text)
        gap = 6.0 if self._icon_name else 0.0
        icon_w = float(self._icon_size) if self._icon_name else 0.0
        total_w = icon_w + gap + text_w
        start_x = (self.width() - total_w) / 2.0
        if self._accent:
            bg = QColor(242, 208, 138, int(22 + 20 * h))
            if self.isDown():
                bg = QColor(242, 208, 138, 52)
            border = blend_color(qcolor(GOLD, 72), qcolor(GOLD_BRIGHT, 170), h)
            text_color = blend_color(QColor("#F0D69E"), QColor("#FFF3D6"), h)
            icon_color = blend_color(QColor("#E4BF76"), GOLD_BRIGHT, h)
        else:
            bg = QColor(255, 255, 255, int(10 + 14 * h))
            if self.isDown():
                bg = QColor(255, 255, 255, 38)
            border = blend_color(QColor(255, 255, 255, 28), qcolor(GOLD, 92), h)
            text_color = blend_color(QColor("#C9DCD4"), CREAM, h)
            icon_color = blend_color(QColor("#A9C4BA"), GOLD_BRIGHT, h)
        p.setPen(QPen(border, 1.0))
        p.setBrush(bg)
        p.drawRoundedRect(rect, radius, radius)
        dy = 0.5 if self.isDown() else 0.0
        if self._icon_name:
            ir = QRectF(start_x, (self.height() - self._icon_size) / 2.0 + dy, self._icon_size, self._icon_size)
            draw_icon(p, self._icon_name, ir, icon_color, stroke=1.85)
        p.setFont(font)
        p.setPen(text_color)
        text_rect = QRectF(start_x + icon_w + gap, 0.0 + dy, text_w + 2.0, float(self.height()))
        p.drawText(text_rect, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), text)
        p.end()


# ----------------------------------------------------------------------------
# 雪花球插画
# ----------------------------------------------------------------------------

class SnowGlobe(QWidget):
    """面板左侧的会下雪的水晶球；双击切换下一首。"""

    doubleClicked = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(122, 122)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("双击雪花球：切换下一首")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        rng = random.Random(1225)
        self._flakes: list[list[float]] = []
        for _ in range(26):
            self._flakes.append([
                rng.uniform(14, 108),          # x
                rng.uniform(12, 112),          # y
                rng.uniform(0.8, 1.9),         # radius
                rng.uniform(8.0, 18.0),        # speed px/s
                rng.uniform(1.5, 4.0),         # sway amp
                rng.uniform(0.5, 1.5),         # sway freq
                rng.uniform(0.0, math.tau),    # phase
                rng.uniform(0.45, 0.95),       # alpha
            ])
        self._time = 0.0
        self._hover = 0.0
        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(160)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover)
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._tick)

    def _on_hover(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _animate_hover(self, target: float) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(float(self._hover))
        self._hover_anim.setEndValue(float(target))
        self._hover_anim.start()

    def enterEvent(self, event) -> None:
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._animate_hover(0.0)
        super().leaveEvent(event)

    def showEvent(self, event) -> None:
        self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event) -> None:
        self._timer.stop()
        super().hideEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.doubleClicked.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event) -> None:
        # 吞掉单击，避免误触发面板拖动；保留双击事件
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            return
        super().mousePressEvent(event)

    def _tick(self) -> None:
        dt = 0.05
        self._time += dt
        for f in self._flakes:
            f[1] += f[3] * dt
            if f[1] > 113.0:
                f[1] = 10.0
                f[0] = 14.0 + (f[0] * 7.13 + 31.0) % 94.0
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        cx, cy = 61.0, 61.0
        outer_r = 55.0

        # 背光
        glow_a = int(50 + 34 * self._hover)
        glow = QRadialGradient(QPointF(cx, cy), 61.0)
        glow.setColorAt(0.0, QColor(250, 214, 140, 0))
        glow.setColorAt(0.80, QColor(250, 214, 140, glow_a))
        glow.setColorAt(0.93, QColor(246, 205, 128, int(glow_a * 0.72)))
        glow.setColorAt(1.0, QColor(246, 205, 128, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QRectF(0, 0, 122, 122))

        globe_rect = QRectF(cx - outer_r, cy - outer_r, outer_r * 2, outer_r * 2)
        clip = QPainterPath()
        clip.addEllipse(globe_rect.adjusted(3.2, 3.2, -3.2, -3.2))
        p.save()
        p.setClipPath(clip)
        inner = globe_rect.adjusted(3.2, 3.2, -3.2, -3.2)
        inner_w = inner.width()

        # 夜空渐变
        sky = QLinearGradient(0, inner.top(), 0, inner.bottom())
        sky.setColorAt(0.0, QColor("#1B4660"))
        sky.setColorAt(0.42, QColor("#14344A"))
        sky.setColorAt(0.78, QColor("#0D2435"))
        sky.setColorAt(1.0, QColor("#091A27"))
        p.fillRect(inner, sky)

        # 月亮光晕
        moon_center = QPointF(inner.left() + inner_w * 0.70, inner.top() + inner_w * 0.27)
        mg = QRadialGradient(moon_center, 36.0)
        mg.setColorAt(0.0, QColor(255, 236, 190, 100))
        mg.setColorAt(0.45, QColor(255, 225, 170, 34))
        mg.setColorAt(1.0, QColor(255, 225, 170, 0))
        p.fillRect(inner, mg)

        # 星星
        rng = random.Random(77)
        for _ in range(18):
            sx = inner.left() + rng.uniform(8, inner_w - 8)
            sy = inner.top() + rng.uniform(6, inner_w * 0.52)
            sr = rng.uniform(0.5, 1.15)
            tw = 0.55 + 0.45 * math.sin(self._time * rng.uniform(0.8, 1.8) + rng.uniform(0, 6.28))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 244, 220, int(150 * tw)))
            p.drawEllipse(QPointF(sx, sy), sr, sr)

        # 弯月
        moon = QPainterPath()
        moon.addEllipse(QRectF(moon_center.x() - 10.0, moon_center.y() - 10.0, 20.0, 20.0))
        cut = QPainterPath()
        cut.addEllipse(QRectF(moon_center.x() - 4.2, moon_center.y() - 13.2, 20.0, 20.0))
        moon = moon.subtracted(cut)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FBE9BE"))
        p.drawPath(moon)

        # 远山
        back = QPainterPath()
        back.moveTo(inner.left() - 2, inner.bottom() - 28)
        back.cubicTo(inner.left() + 14, inner.bottom() - 45, inner.left() + 30, inner.bottom() - 30, inner.left() + 48, inner.bottom() - 35)
        back.cubicTo(inner.left() + 68, inner.bottom() - 41, inner.left() + 80, inner.bottom() - 26, inner.right() + 3, inner.bottom() - 33)
        back.lineTo(inner.right() + 3, inner.bottom() + 3)
        back.lineTo(inner.left() - 2, inner.bottom() + 3)
        back.closeSubpath()
        bg2 = QLinearGradient(0, inner.bottom() - 44, 0, inner.bottom())
        bg2.setColorAt(0.0, QColor("#1F4558"))
        bg2.setColorAt(1.0, QColor("#122B3C"))
        p.setBrush(bg2)
        p.drawPath(back)

        # 雪地
        ground_y = inner.bottom() - 17.0
        ground = QPainterPath()
        ground.moveTo(inner.left() - 2, ground_y + 3)
        ground.cubicTo(inner.left() + 18, ground_y - 6, inner.left() + 36, ground_y + 1, inner.left() + 54, ground_y - 1.5)
        ground.cubicTo(inner.left() + 74, ground_y - 4, inner.right() - 18, ground_y - 5, inner.right() + 2, ground_y + 2)
        ground.lineTo(inner.right() + 2, inner.bottom() + 3)
        ground.lineTo(inner.left() - 2, inner.bottom() + 3)
        ground.closeSubpath()
        gg = QLinearGradient(0, ground_y - 7, 0, inner.bottom())
        gg.setColorAt(0.0, QColor("#F2F8FC"))
        gg.setColorAt(0.55, QColor("#D4E6F0"))
        gg.setColorAt(1.0, QColor("#A9C7D8"))
        p.setBrush(gg)
        p.drawPath(ground)

        # 松树
        def tree(tx: float, base_y: float, height: float, width: float, light: bool = False) -> None:
            top = base_y - height
            # 树干
            trunk_w = max(2.2, width * 0.10)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#1A2624"))
            p.drawRoundedRect(QRectF(tx - trunk_w / 2.0, base_y - 4.0, trunk_w, 8.0), 1.0, 1.0)
            tiers = 3
            for ti in range(tiers):
                frac = ti / float(tiers)
                tier_top = top + (base_y - top - 6.0) * (frac * 0.72)
                tier_base = tier_top + height * (0.44 - frac * 0.10)
                half = width * (0.36 + frac * 0.27)
                path = QPainterPath()
                path.moveTo(tx, tier_top)
                path.quadTo(tx + half * 0.42, tier_top + (tier_base - tier_top) * 0.52, tx + half, tier_base)
                path.quadTo(tx + half * 0.42, tier_base - 2.4, tx, tier_base - 0.4)
                path.quadTo(tx - half * 0.42, tier_base - 2.4, tx - half, tier_base)
                path.quadTo(tx - half * 0.42, tier_top + (tier_base - tier_top) * 0.52, tx, tier_top)
                tg = QLinearGradient(tx - half, tier_top, tx + half, tier_base)
                if light:
                    tg.setColorAt(0.0, QColor("#1E5B4E"))
                    tg.setColorAt(1.0, QColor("#0C2B2F"))
                else:
                    tg.setColorAt(0.0, QColor("#184A43"))
                    tg.setColorAt(1.0, QColor("#0A2428"))
                p.setBrush(tg)
                p.drawPath(path)
                # 枝头积雪
                snow = QPainterPath()
                snow.moveTo(tx, tier_top + 1.0)
                snow.quadTo(tx + half * 0.32, tier_top + (tier_base - tier_top) * 0.42, tx + half * 0.86, tier_base - 2.0)
                snow.quadTo(tx + half * 0.42, tier_base - 4.6, tx, tier_base - 2.6)
                snow.quadTo(tx - half * 0.42, tier_base - 4.6, tx - half * 0.86, tier_base - 2.0)
                snow.quadTo(tx - half * 0.32, tier_top + (tier_base - tier_top) * 0.42, tx, tier_top + 1.0)
                p.setBrush(QColor(240, 247, 252, int(205 if ti else 225)))
                p.drawPath(snow)

        base_ground = inner.bottom() - 12.0
        tree(inner.left() + 27, base_ground - 1.0, 33.0, 27.0)
        tree(inner.left() + 79, base_ground, 31.0, 26.0)
        tree(inner.left() + 52, base_ground + 1.0, 43.0, 34.0, light=True)

        # 树顶小星
        top_star = QPointF(inner.left() + 52, base_ground + 1.0 - 43.0 - 2.0)
        star = QPainterPath()
        for i in range(8):
            ang = -math.pi / 2 + i * math.pi / 4
            rad = 3.8 if i % 2 == 0 else 1.5
            pt = QPointF(top_star.x() + math.cos(ang) * rad, top_star.y() + math.sin(ang) * rad)
            if i == 0:
                star.moveTo(pt)
            else:
                star.lineTo(pt)
        star.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 224, 150))
        p.drawPath(star)

        # 球内飘雪
        for f in self._flakes:
            fx = f[0] + math.sin(self._time * f[5] * 1.4 + f[6]) * f[4]
            fy = f[1]
            alpha = int(255 * f[7] * (0.72 + 0.28 * math.sin(self._time * 2.1 + f[6])))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, max(0, min(255, alpha))))
            p.drawEllipse(QPointF(fx, fy), f[2], f[2])

        # 玻璃高光
        p.save()
        p.translate(inner.left() + inner_w * 0.30, inner.top() + inner_w * 0.22)
        p.rotate(-36)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 46))
        p.drawEllipse(QPointF(0, 0), inner_w * 0.19, inner_w * 0.052)
        p.setBrush(QColor(255, 255, 255, 30))
        p.drawEllipse(QPointF(-2, 9.5), inner_w * 0.11, inner_w * 0.032)
        p.restore()
        p.restore()

        # 金属圆框
        ring_rect = QRectF(cx - outer_r + 1.5, cy - outer_r + 1.5, outer_r * 2 - 3.0, outer_r * 2 - 3.0)
        ring_grad = QConicalGradient(QPointF(cx, cy), 40.0)
        ring_grad.setColorAt(0.0, QColor("#FFF0C6"))
        ring_grad.setColorAt(0.22, QColor("#D4A85D"))
        ring_grad.setColorAt(0.50, QColor("#8A6639"))
        ring_grad.setColorAt(0.72, QColor("#F3D28D"))
        ring_grad.setColorAt(1.0, QColor("#FFF0C6"))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QBrush(ring_grad), 3.4))
        p.drawEllipse(ring_rect)
        p.setPen(QPen(QColor(7, 22, 24, 150), 1.2))
        p.drawEllipse(ring_rect.adjusted(2.6, 2.6, -2.6, -2.6))

        # 右下角小饰星
        sp = QPointF(111.0, 20.0)
        tw = 0.65 + 0.35 * math.sin(self._time * 1.7)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 226, 164, int(190 * tw)))
        star2 = QPainterPath()
        for i in range(8):
            ang = -math.pi / 2 + i * math.pi / 4
            rad = 4.6 if i % 2 == 0 else 1.5
            pt = QPointF(sp.x() + math.cos(ang) * rad, sp.y() + math.sin(ang) * rad)
            if i == 0:
                star2.moveTo(pt)
            else:
                star2.lineTo(pt)
        star2.closeSubpath()
        p.drawPath(star2)
        p.end()


# ----------------------------------------------------------------------------
# 面板背景绘制
# ----------------------------------------------------------------------------

def paint_panel_background(p: QPainter, width: float, height: float, margin: float, card: QRectF) -> None:
    """绘制投影、圆角玻璃卡片、节日光晕与装饰。"""
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    # 投影（多层柔和扩散）
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(13, 0, -1):
        alpha = int(4 + 10 * (1.0 - i / 14.0) ** 2.2)
        p.setBrush(QColor(0, 0, 0, alpha))
        grow = i * 0.55
        p.drawRoundedRect(card.adjusted(-grow, -grow + 3.0, grow, grow + 3.0), 25.0 + grow, 25.0 + grow)

    radius = 25.0
    path = QPainterPath()
    path.addRoundedRect(card, radius, radius)
    bg = QLinearGradient(card.topLeft(), card.bottomRight())
    bg.setColorAt(0.0, QColor("#123634"))
    bg.setColorAt(0.42, QColor("#0C2828"))
    bg.setColorAt(1.0, QColor("#07191B"))
    p.fillPath(path, bg)

    p.save()
    p.setClipPath(path)
    # 左上冷色光 + 右上暖金光
    warm = QRadialGradient(QPointF(card.right() - 36.0, card.top() + 12.0), max(190.0, card.width() * 0.46))
    warm.setColorAt(0.0, QColor(250, 208, 132, 42))
    warm.setColorAt(0.55, QColor(250, 190, 110, 12))
    warm.setColorAt(1.0, QColor(250, 190, 110, 0))
    p.fillRect(card, warm)
    cool = QRadialGradient(QPointF(card.left() - 6.0, card.bottom() + 6.0), max(210.0, card.height() * 0.64))
    cool.setColorAt(0.0, QColor(72, 168, 162, 36))
    cool.setColorAt(0.6, QColor(72, 168, 162, 10))
    cool.setColorAt(1.0, QColor(72, 168, 162, 0))
    p.fillRect(card, cool)

    # 背景暗纹：右下角大雪花（极低透明度）
    draw_icon(p, "snow", QRectF(card.right() - 118.0, card.bottom() - 168.0, 190.0, 190.0), QColor(242, 208, 138, 12), stroke=0.55)

    # 细碎金粉光点
    sparks = [
        (0.435, 0.115, 1.25, 80), (0.47, 0.175, 0.8, 48), (0.615, 0.10, 0.95, 62),
        (0.585, 0.215, 0.75, 40), (0.92, 0.235, 1.05, 70), (0.35, 0.085, 0.75, 46),
        (0.955, 0.56, 0.8, 42), (0.045, 0.49, 0.7, 36), (0.50, 0.30, 0.65, 34),
    ]
    for fx, fy, r, a in sparks:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 228, 172, a))
        p.drawEllipse(QPointF(card.left() + card.width() * fx, card.top() + card.height() * fy), r, r)

    # 顶部高光弧线
    top_glow = QLinearGradient(card.left(), 0, card.right(), 0)
    top_glow.setColorAt(0.0, QColor(255, 255, 255, 0))
    top_glow.setColorAt(0.25, QColor(255, 255, 255, 26))
    top_glow.setColorAt(0.55, QColor(255, 244, 220, 42))
    top_glow.setColorAt(1.0, QColor(255, 255, 255, 0))
    p.setBrush(top_glow)
    p.drawRoundedRect(QRectF(card.left() + 22.0, card.top() + 0.8, card.width() - 44.0, 2.0), 1.0, 1.0)
    p.restore()

    # 细描边
    border = QLinearGradient(card.topLeft(), card.bottomRight())
    border.setColorAt(0.0, QColor(255, 232, 180, 118))
    border.setColorAt(0.35, QColor(242, 208, 138, 46))
    border.setColorAt(0.7, QColor(255, 255, 255, 28))
    border.setColorAt(1.0, QColor(242, 208, 138, 64))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QBrush(border), 1.15))
    p.drawRoundedRect(card.adjusted(0.6, 0.6, -0.6, -0.6), radius, radius)
