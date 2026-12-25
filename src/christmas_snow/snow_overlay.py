"""桌面雪花层：无边框、全屏、置顶、鼠标与键盘完全穿透。"""
from __future__ import annotations

import ctypes
import logging
import math
import sys

from PySide6.QtCore import QElapsedTimer, QObject, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QPixmap, QRadialGradient, QScreen
from PySide6.QtWidgets import QWidget

from .snow_sim import DENSITY_CONFIG, SnowField

log = logging.getLogger(__name__)

IS_WINDOWS = sys.platform == "win32"
CRYSTAL_SIZE = 36.0
SPRITE_ARM = 7.2
SOFT_SIZE = 64.0
FRAME_INTERVAL_MS = 33  # 约 30 FPS，雪花运动足够顺滑且 CPU 占用极低

if IS_WINDOWS:
    from ctypes import wintypes

    _user32 = ctypes.windll.user32
    _user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    _user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    _user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    _user32.SetWindowPos.restype = wintypes.BOOL
    _user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
else:  # pragma: no cover - 仅 Windows 交付
    _user32 = None

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
WS_EX_APPWINDOW = 0x00040000
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
WM_NCHITTEST = 0x0084
WM_MOUSEACTIVATE = 0x0021
HTTRANSPARENT = -1
MA_NOACTIVATE = 3


def apply_clickthrough_style(hwnd: int) -> int:
    """为原生窗口加上点击穿透、分层、工具窗口、禁止激活样式，返回最终扩展样式。"""
    if not IS_WINDOWS or not hwnd:
        return 0
    try:
        style = int(_user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE))
        wanted = (style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE) & ~WS_EX_APPWINDOW
        if wanted != style:
            _user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, wanted)
            _user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED)
        return wanted
    except Exception:  # pragma: no cover - 防御性
        log.exception("设置雪花层穿透样式失败")
        return 0


def _make_crystal_sprite(dpr: float) -> QPixmap:
    pm = QPixmap(int(round(CRYSTAL_SIZE * dpr)), int(round(CRYSTAL_SIZE * dpr)))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    c = QPointF(CRYSTAL_SIZE / 2.0, CRYSTAL_SIZE / 2.0)
    # 柔和冰蓝光晕（暗色背景上更通透）
    glow = QRadialGradient(c, SPRITE_ARM * 1.9)
    glow.setColorAt(0.0, QColor(236, 246, 255, 140))
    glow.setColorAt(0.42, QColor(214, 236, 255, 54))
    glow.setColorAt(1.0, QColor(214, 236, 255, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(glow)
    p.drawEllipse(c, SPRITE_ARM * 1.9, SPRITE_ARM * 1.9)

    def _arms(pen: QPen, ox: float, oy: float, scale: float) -> None:
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for k in range(6):
            ang = -math.pi / 2.0 + k * math.pi / 3.0
            ux, uy = math.cos(ang), math.sin(ang)
            p.drawLine(
                QPointF(c.x() + ox + ux * 1.0 * scale, c.y() + oy + uy * 1.0 * scale),
                QPointF(c.x() + ox + ux * SPRITE_ARM * scale, c.y() + oy + uy * SPRITE_ARM * scale),
            )
            for frac, blen in ((0.52, 2.35), (0.80, 1.72)):
                bx = c.x() + ox + ux * SPRITE_ARM * frac * scale
                by = c.y() + oy + uy * SPRITE_ARM * frac * scale
                for sign in (-1, 1):
                    a2 = ang + sign * math.radians(50)
                    p.drawLine(QPointF(bx, by), QPointF(bx + math.cos(a2) * blen * scale, by + math.sin(a2) * blen * scale))

    # 冷蓝描边阴影：让雪花在浅色壁纸/白底窗口上也清晰可辨
    shadow = QPen(QColor(64, 102, 150, 135), 2.25)
    shadow.setCapStyle(Qt.PenCapStyle.RoundCap)
    shadow.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    _arms(shadow, 0.32, 0.62, 1.02)
    # 六臂与小枝（冰白主体）
    body = QPen(QColor(250, 253, 255), 1.42)
    body.setCapStyle(Qt.PenCapStyle.RoundCap)
    body.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    _arms(body, 0.0, 0.0, 1.0)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 248))
    p.drawEllipse(c, 1.4, 1.4)
    p.end()
    return pm


def _make_soft_sprite(dpr: float) -> QPixmap:
    pm = QPixmap(int(round(SOFT_SIZE * dpr)), int(round(SOFT_SIZE * dpr)))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    c = QPointF(SOFT_SIZE / 2.0, SOFT_SIZE / 2.0)
    g = QRadialGradient(c, SOFT_SIZE * 0.47)
    g.setColorAt(0.0, QColor(255, 255, 255, 255))
    g.setColorAt(0.22, QColor(244, 249, 255, 225))
    g.setColorAt(0.52, QColor(226, 240, 255, 105))
    g.setColorAt(0.80, QColor(214, 234, 255, 28))
    g.setColorAt(1.0, QColor(214, 234, 255, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawEllipse(c, SOFT_SIZE * 0.47, SOFT_SIZE * 0.47)
    p.end()
    return pm


class SnowOverlay(QWidget):
    def __init__(self, screen: QScreen, field: SnowField):
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.NoDropShadowWindowHint
        )
        super().__init__(None, flags)
        self._screen = screen
        self.field = field
        self._sprites_dpr = 0.0
        self._crystal_pm: QPixmap | None = None
        self._soft_pm: QPixmap | None = None
        self.setObjectName("ChristmasSnowOverlay")
        self.setWindowTitle("ChristmasSnowOverlay")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._clock = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(FRAME_INTERVAL_MS)
        self._timer.timeout.connect(self._tick)
        self._apply_geometry()
        try:
            screen.geometryChanged.connect(self._on_screen_geometry_changed)
        except Exception:  # pragma: no cover
            log.exception("监听屏幕几何变化失败")

    # ---- 几何 ----
    def _apply_geometry(self) -> None:
        geo = self._screen.geometry()
        self.setGeometry(geo)
        self.field.resize(geo.width(), geo.height())

    def _on_screen_geometry_changed(self, *_args) -> None:
        self._apply_geometry()
        self.update()

    # ---- 运行控制 ----
    def start_snow(self) -> None:
        self._apply_geometry()
        self.show()
        self._apply_native_flags()
        self._clock.restart()
        if not self._timer.isActive():
            self._timer.start()
        self.update()

    def stop_snow(self) -> None:
        self._timer.stop()
        self.hide()

    def set_density(self, density: str) -> None:
        self.field.set_density(density)
        self.update()

    def detach(self) -> None:
        self._timer.stop()
        try:
            self._screen.geometryChanged.disconnect(self._on_screen_geometry_changed)
        except Exception:
            pass
        self.hide()
        self.deleteLater()

    # ---- 原生穿透 ----
    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._apply_native_flags()

    def _apply_native_flags(self) -> None:
        if not IS_WINDOWS:
            return
        try:
            hwnd = int(self.winId())
            style = apply_clickthrough_style(hwnd)
            if style and not (style & WS_EX_TRANSPARENT):
                log.warning("雪花层未能启用 WS_EX_TRANSPARENT，hwnd=%s style=0x%X", hwnd, style)
        except Exception:  # pragma: no cover
            log.exception("应用雪花层原生命中测试样式失败")

    def nativeEvent(self, event_type, message):
        if IS_WINDOWS:
            try:
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == WM_NCHITTEST:
                    return True, HTTRANSPARENT
                if msg.message == WM_MOUSEACTIVATE:
                    return True, MA_NOACTIVATE
            except Exception:
                pass
        return super().nativeEvent(event_type, message)

    # ---- 帧循环 ----
    def _tick(self) -> None:
        dt = self._clock.restart() / 1000.0
        if dt <= 0.0:
            return
        if dt > 0.25:  # 系统休眠/卡顿恢复后不要瞬移
            dt = FRAME_INTERVAL_MS / 1000.0
        self.field.step(dt)
        self.update()

    def _ensure_sprites(self) -> None:
        dpr = max(1.0, float(self.devicePixelRatioF() or 1.0))
        if self._crystal_pm is not None and abs(dpr - self._sprites_dpr) < 0.01:
            return
        self._sprites_dpr = dpr
        self._crystal_pm = _make_crystal_sprite(dpr)
        self._soft_pm = _make_soft_sprite(dpr)

    def paintEvent(self, event) -> None:
        self._ensure_sprites()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        field = self.field
        w, h = float(self.width()), float(self.height())
        for f in field.flakes:
            if f.x < -24.0 or f.x > w + 24.0 or f.y < -24.0 or f.y > h + 24.0:
                continue
            alpha = field.alpha_at(f)
            if alpha <= 0.01:
                continue
            if f.kind == "soft" and self._soft_pm is not None:
                size = f.radius * 4.05
                scale = size / SOFT_SIZE
                p.save()
                p.translate(f.x, f.y)
                p.scale(scale, scale)
                p.setOpacity(alpha)
                p.drawPixmap(QPointF(-SOFT_SIZE / 2.0, -SOFT_SIZE / 2.0), self._soft_pm)
                p.restore()
            elif self._crystal_pm is not None:
                size = f.radius * (CRYSTAL_SIZE / SPRITE_ARM)
                scale = size / CRYSTAL_SIZE
                p.save()
                p.translate(f.x, f.y)
                p.rotate(math.degrees(f.angle))
                p.scale(scale, scale)
                p.setOpacity(alpha)
                p.drawPixmap(QPointF(-CRYSTAL_SIZE / 2.0, -CRYSTAL_SIZE / 2.0), self._crystal_pm)
                p.restore()
        p.end()


class SnowOverlayManager(QObject):
    """为每块屏幕维护一个雪花层，自动响应显示器插拔与分辨率变化。"""

    def __init__(self, enabled: bool = True, density: str = "normal", parent: QObject | None = None):
        super().__init__(parent)
        self._enabled = bool(enabled)
        self._density = density if density in DENSITY_CONFIG else "normal"
        self._overlays: dict[int, SnowOverlay] = {}
        app = QGuiApplication.instance()
        if app is not None:
            app.screenAdded.connect(self._on_screen_added)
            app.screenRemoved.connect(self._on_screen_removed)
        if self._enabled:
            self._sync_screens()

    @property
    def enabled(self) -> bool:
        return self._enabled

    def overlays(self) -> list[SnowOverlay]:
        return list(self._overlays.values())

    def _has_screen(self, screen: QScreen) -> bool:
        return any(ov._screen is screen for ov in self._overlays.values())

    def _add_screen(self, screen: QScreen) -> None:
        if self._has_screen(screen):
            return
        geo = screen.geometry()
        field = SnowField(geo.width(), geo.height(), self._density)
        overlay = SnowOverlay(screen, field)
        self._overlays[id(screen)] = overlay
        log.info("创建雪花层：screen=%s size=%sx%s dpr=%.2f flakes=%d", screen.name(), geo.width(), geo.height(), screen.devicePixelRatio(), len(field.flakes))
        if self._enabled:
            overlay.start_snow()

    def _sync_screens(self) -> None:
        screens = QGuiApplication.screens()
        for screen in screens:
            if not self._has_screen(screen):
                self._add_screen(screen)
        for key, ov in list(self._overlays.items()):
            if not any(ov._screen is s for s in screens):
                ov.detach()
                self._overlays.pop(key, None)

    def set_enabled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if enabled == self._enabled:
            return
        self._enabled = enabled
        if enabled:
            self._sync_screens()
            for ov in self._overlays.values():
                ov.start_snow()
        else:
            for ov in self._overlays.values():
                ov.stop_snow()
        log.info("桌面雪花：%s", "开启" if enabled else "关闭")

    def set_density(self, density: str) -> None:
        if density not in DENSITY_CONFIG:
            return
        self._density = density
        for ov in self._overlays.values():
            ov.set_density(density)

    def _on_screen_added(self, screen: QScreen) -> None:
        if self._enabled:
            self._add_screen(screen)

    def _on_screen_removed(self, screen: QScreen) -> None:
        key = id(screen)
        ov = self._overlays.pop(key, None)
        if ov is None:
            for k, candidate in list(self._overlays.items()):
                if candidate._screen is screen:
                    ov = candidate
                    self._overlays.pop(k, None)
                    break
        if ov is not None:
            log.info("移除雪花层：screen=%s", screen.name())
            ov.detach()

    def shutdown(self) -> None:
        for ov in list(self._overlays.values()):
            ov._timer.stop()
            try:
                ov._screen.geometryChanged.disconnect(ov._on_screen_geometry_changed)
            except Exception:
                pass
            ov.close()
        self._overlays.clear()
