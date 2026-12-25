#!/usr/bin/env python3
"""绘制应用图标：深松石绿底 + 香槟金描边 + 六角雪花。输出 PNG 与多尺寸 ICO。"""
from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "icon"


def render(size: int) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing, True)
    s = size / 256.0
    p.scale(s, s)

    card = QRectF(14, 14, 228, 228)
    path = QPainterPath()
    path.addRoundedRect(card, 54, 54)
    bg = QLinearGradient(card.topLeft(), card.bottomRight())
    bg.setColorAt(0.0, QColor("#12413D"))
    bg.setColorAt(0.5, QColor("#0B2A2A"))
    bg.setColorAt(1.0, QColor("#061719"))
    p.fillPath(path, bg)

    p.save()
    p.setClipPath(path)
    glow = QRadialGradient(QPointF(84, 70), 160)
    glow.setColorAt(0.0, QColor(86, 190, 178, 95))
    glow.setColorAt(1.0, QColor(86, 190, 178, 0))
    p.fillRect(card, glow)
    warm = QRadialGradient(QPointF(196, 200), 150)
    warm.setColorAt(0.0, QColor(244, 200, 120, 55))
    warm.setColorAt(1.0, QColor(244, 200, 120, 0))
    p.fillRect(card, warm)
    p.restore()

    rim = QLinearGradient(card.topLeft(), card.bottomRight())
    rim.setColorAt(0.0, QColor("#FBE6B2"))
    rim.setColorAt(0.45, QColor("#D2A95C"))
    rim.setColorAt(1.0, QColor("#8E6B33"))
    pen = QPen(rim, 7 * max(s, 0.6))
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(card.adjusted(3, 3, -3, -3), 51, 51)

    # 雪花六臂
    cx, cy = 128.0, 128.0
    arm = QPen(QColor("#F8ECD2"), 11.5)
    arm.setCapStyle(Qt.RoundCap)
    arm.setJoinStyle(Qt.RoundJoin)
    p.setPen(arm)
    p.setBrush(Qt.NoBrush)
    angle0 = -90.0
    for k in range(6):
        ang = math.radians(angle0 + k * 60.0)
        ux, uy = math.cos(ang), math.sin(ang)
        px, py = -uy, ux
        tip = QPointF(cx + ux * 70, cy + uy * 70)
        p.drawLine(QPointF(cx + ux * 12, cy + uy * 12), tip)
        for frac, blen in ((0.52, 22.0), (0.78, 16.0)):
            bx, by = cx + ux * 70 * frac, cy + uy * 70 * frac
            for sign in (-1, 1):
                a2 = ang + sign * math.radians(52)
                p.drawLine(QPointF(bx, by), QPointF(bx + math.cos(a2) * blen, by + math.sin(a2) * blen))
        # 臂端小圆点
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FBE6B2"))
        p.drawEllipse(tip, 5.2, 5.2)
        p.restore()

    # 金色花心
    core = QRadialGradient(QPointF(cx, cy), 16)
    core.setColorAt(0.0, QColor("#FFF6DC"))
    core.setColorAt(0.6, QColor("#F1CB7E"))
    core.setColorAt(1.0, QColor("#C89645"))
    p.setPen(Qt.NoPen)
    p.setBrush(core)
    p.drawEllipse(QPointF(cx, cy), 14, 14)
    p.setBrush(QColor("#0B2A2A"))
    p.drawEllipse(QPointF(cx, cy), 4.2, 4.2)

    # 右上角小星点
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 240, 205, 210))
    for x, y, r in [(214, 48, 3.2), (44, 190, 2.4), (205, 208, 2.2)]:
        p.drawEllipse(QPointF(x, y), r, r)
    p.end()
    return img


def main() -> int:
    app = QGuiApplication(sys.argv[:1])
    OUT.mkdir(parents=True, exist_ok=True)
    sizes = [16, 24, 32, 48, 64, 128, 256]
    png_paths = []
    for sz in sizes:
        img = render(sz)
        path = OUT / f"icon_{sz}.png"
        img.save(str(path), "PNG")
        png_paths.append(path)
    base = Image.open(OUT / "icon_256.png").convert("RGBA")
    base.save(OUT / "app.ico", format="ICO", sizes=[(s, s) for s in sizes])
    base.save(OUT / "app_icon.png")
    for p in png_paths:
        if p.name != "icon_256.png":
            p.unlink()
    del app
    print("icon generated:", OUT / "app.ico")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
