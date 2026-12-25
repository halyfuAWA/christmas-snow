"""矢量图标绘制：统一 24x24 网格，由 QPainter 直接绘制，保证任意 DPI 下清晰。"""
from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

from .paths import resource_path
from .theme import GOLD, qcolor


def _pen(color: QColor, width: float) -> QPen:
    pen = QPen(QColor(color))
    pen.setWidthF(width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def draw_icon(p: QPainter, name: str, rect: QRectF, color: QColor | str = "#FFF8EA", stroke: float = 1.7) -> None:
    """在 rect 内绘制名为 name 的图标；坐标与线宽自动按 rect 尺寸缩放。"""
    c = QColor(color)
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.translate(rect.x(), rect.y())
    p.scale(rect.width() / 24.0, rect.height() / 24.0)
    p.setPen(_pen(c, stroke))
    p.setBrush(Qt.BrushStyle.NoBrush)

    if name == "play":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        path = QPainterPath()
        path.moveTo(8.2, 5.2)
        path.lineTo(19.2, 12.0)
        path.lineTo(8.2, 18.8)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "pause":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(6.8, 5.2, 4.0, 13.6), 1.9, 1.9)
        p.drawRoundedRect(QRectF(13.2, 5.2, 4.0, 13.6), 1.9, 1.9)
    elif name == "prev":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(5.6, 6.0, 2.4, 12.0), 1.2, 1.2)
        path = QPainterPath()
        path.moveTo(18.6, 5.9)
        path.lineTo(18.6, 18.1)
        path.lineTo(9.3, 12.0)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "next":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(16.0, 6.0, 2.4, 12.0), 1.2, 1.2)
        path = QPainterPath()
        path.moveTo(5.4, 5.9)
        path.lineTo(5.4, 18.1)
        path.lineTo(14.7, 12.0)
        path.closeSubpath()
        p.drawPath(path)
    elif name in ("volume", "volume_low", "mute"):
        sp = QPainterPath()
        sp.moveTo(3.4, 9.3)
        sp.lineTo(7.0, 9.3)
        sp.lineTo(11.4, 5.4)
        sp.lineTo(11.4, 18.6)
        sp.lineTo(7.0, 14.7)
        sp.lineTo(3.4, 14.7)
        sp.closeSubpath()
        p.setPen(_pen(c, 1.4))
        p.setBrush(c)
        p.drawPath(sp)
        if name == "volume":
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(_pen(c, 1.7))
            p.drawArc(QRectF(9.8, 8.3, 6.2, 7.4), -55 * 16, 110 * 16)
            p.drawArc(QRectF(9.4, 5.0, 11.4, 14.0), -52 * 16, 104 * 16)
        elif name == "volume_low":
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(_pen(c, 1.7))
            p.drawArc(QRectF(9.8, 8.3, 6.2, 7.4), -55 * 16, 110 * 16)
        else:
            p.setPen(_pen(c, 1.9))
            p.drawLine(QPointF(14.6, 9.6), QPointF(20.0, 14.6))
            p.drawLine(QPointF(20.0, 9.6), QPointF(14.6, 14.6))
    elif name == "snow":
        p.setPen(_pen(c, stroke))
        for k in range(6):
            ang = math.radians(-90 + k * 60)
            ux, uy = math.cos(ang), math.sin(ang)
            px, py = -uy, ux
            tip = QPointF(12 + ux * 8.6, 12 + uy * 8.6)
            p.drawLine(QPointF(12 + ux * 2.0, 12 + uy * 2.0), tip)
            for frac, blen in ((0.55, 3.0), (0.80, 2.2)):
                bx, by = 12 + ux * 8.6 * frac, 12 + uy * 8.6 * frac
                a1 = ang + math.radians(50)
                a2 = ang - math.radians(50)
                p.drawLine(QPointF(bx, by), QPointF(bx + math.cos(a1) * blen, by + math.sin(a1) * blen))
                p.drawLine(QPointF(bx, by), QPointF(bx + math.cos(a2) * blen, by + math.sin(a2) * blen))
    elif name == "folder":
        path = QPainterPath()
        path.moveTo(3.0, 7.2)
        path.cubicTo(3.0, 6.3, 3.7, 5.6, 4.6, 5.6)
        path.lineTo(9.2, 5.6)
        path.lineTo(11.2, 7.8)
        path.lineTo(19.4, 7.8)
        path.cubicTo(20.3, 7.8, 21.0, 8.5, 21.0, 9.4)
        path.lineTo(21.0, 17.2)
        path.cubicTo(21.0, 18.1, 20.3, 18.8, 19.4, 18.8)
        path.lineTo(4.6, 18.8)
        path.cubicTo(3.7, 18.8, 3.0, 18.1, 3.0, 17.2)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(8.2, 13.4), QPointF(15.8, 13.4))
        p.drawLine(QPointF(12.0, 9.6), QPointF(12.0, 17.2))
    elif name in ("tray", "minimize"):
        p.drawLine(QPointF(12.0, 4.2), QPointF(12.0, 14.2))
        p.drawLine(QPointF(7.8, 10.4), QPointF(12.0, 14.6))
        p.drawLine(QPointF(16.2, 10.4), QPointF(12.0, 14.6))
        p.drawLine(QPointF(5.0, 19.0), QPointF(19.0, 19.0))
    elif name == "close":
        p.drawLine(QPointF(6.4, 6.4), QPointF(17.6, 17.6))
        p.drawLine(QPointF(17.6, 6.4), QPointF(6.4, 17.6))
    elif name == "alert":
        p.drawEllipse(QPointF(12.0, 12.0), 8.6, 8.6)
        p.drawLine(QPointF(12.0, 7.5), QPointF(12.0, 12.8))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(12.0, 16.4), 1.15, 1.15)
    elif name == "shield":
        path = QPainterPath()
        path.moveTo(12.0, 3.2)
        path.lineTo(19.2, 5.9)
        path.lineTo(19.2, 11.4)
        path.cubicTo(19.2, 15.9, 16.3, 19.0, 12.0, 20.8)
        path.cubicTo(7.7, 19.0, 4.8, 15.9, 4.8, 11.4)
        path.lineTo(4.8, 5.9)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(8.6, 12.0), QPointF(11.0, 14.4))
        p.drawLine(QPointF(11.0, 14.4), QPointF(15.6, 9.6))
    elif name == "chevron_down":
        p.drawLine(QPointF(7.0, 9.6), QPointF(12.0, 14.6))
        p.drawLine(QPointF(17.0, 9.6), QPointF(12.0, 14.6))
    elif name == "music":
        p.drawLine(QPointF(9.4, 17.0), QPointF(9.4, 6.2))
        p.drawLine(QPointF(9.4, 6.2), QPointF(18.0, 4.6))
        p.drawLine(QPointF(18.0, 4.6), QPointF(18.0, 15.2))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(6.9, 17.2), 2.6, 2.2)
        p.drawEllipse(QPointF(15.5, 15.4), 2.6, 2.2)
    elif name == "check":
        p.drawLine(QPointF(5.4, 12.6), QPointF(10.0, 17.0))
        p.drawLine(QPointF(10.0, 17.0), QPointF(18.8, 7.4))
    else:
        p.drawEllipse(QPointF(12.0, 12.0), 6.0, 6.0)
    p.restore()


def paint_badge_icon(p: QPainter, rect: QRectF) -> None:
    """标题栏的红色浆果徽章 + 金色雪花。"""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    grad.setColorAt(0.0, QColor("#B8413F"))
    grad.setColorAt(0.55, QColor("#8C252C"))
    grad.setColorAt(1.0, QColor("#5E141B"))
    p.setPen(QPen(qcolor(GOLD, 150), 1.2))
    p.setBrush(grad)
    p.drawEllipse(rect.adjusted(0.8, 0.8, -0.8, -0.8))
    inner = rect.adjusted(rect.width() * 0.19, rect.height() * 0.19, -rect.width() * 0.19, -rect.height() * 0.19)
    draw_icon(p, "snow", inner, QColor("#FFEAC2"), stroke=2.15)
    p.restore()


def _paint_app_pixmap(size: int) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    s = size / 64.0
    card = QRectF(2 * s, 2 * s, 60 * s, 60 * s)
    bg = QLinearGradient(card.topLeft(), card.bottomRight())
    bg.setColorAt(0.0, QColor("#15504A"))
    bg.setColorAt(0.55, QColor("#0B2A2A"))
    bg.setColorAt(1.0, QColor("#061719"))
    p.setPen(QPen(GOLD, 2.4 * max(s, 0.5)))
    p.setBrush(bg)
    p.drawRoundedRect(card, 15 * s, 15 * s)
    draw_icon(p, "snow", QRectF(14 * s, 14 * s, 36 * s, 36 * s), QColor("#F8ECD2"), stroke=1.75)
    p.end()
    return pm


def app_icon() -> QIcon:
    ico = resource_path("assets", "icon", "app.ico")
    if ico.is_file():
        icon = QIcon(str(ico))
        if not icon.isNull():
            return icon
    icon = QIcon()
    for sz in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(_paint_app_pixmap(sz))
    return icon


def tray_icon() -> QIcon:
    ico = resource_path("assets", "icon", "app.ico")
    if ico.is_file():
        icon = QIcon(str(ico))
        if not icon.isNull():
            return icon
    icon = QIcon()
    for sz in (16, 20, 24, 32, 48, 64):
        icon.addPixmap(_paint_app_pixmap(sz))
    return icon
