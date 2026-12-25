"""视觉主题：色彩、字体与尺寸常量。"""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont

UI_FAMILIES = ["Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI", "sans-serif"]
DISPLAY_FAMILIES = ["Georgia", "Times New Roman", "serif"]

# 主色板：午夜松石绿 + 香槟金 + 奶油白
GOLD = QColor("#F2D08A")
GOLD_BRIGHT = QColor("#FFE7B5")
GOLD_DEEP = QColor("#C99A4B")
CREAM = QColor("#FFF8EA")
MINT = QColor("#9CC4B6")
MUTED = QColor("#7E9E93")
DEEP = QColor("#07191A")
DANGER = QColor("#FFB27A")
OK_GREEN = QColor("#8FD3B6")


def qcolor(value: str | QColor, alpha: int | None = None) -> QColor:
    c = QColor(value) if isinstance(value, str) else QColor(value)
    if alpha is not None:
        c.setAlpha(max(0, min(255, alpha)))
    return c


def ui_font(size: int, weight: QFont.Weight = QFont.Weight.Normal, *, spacing: float = 0.0) -> QFont:
    f = QFont()
    f.setFamilies(UI_FAMILIES)
    f.setPixelSize(int(size))
    f.setWeight(weight)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    if spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, float(spacing))
    return f


def display_font(size: int, *, italic: bool = True, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    f = QFont()
    f.setFamilies(DISPLAY_FAMILIES)
    f.setPixelSize(int(size))
    f.setItalic(italic)
    f.setWeight(weight)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f


def latin_font(size: int, weight: QFont.Weight = QFont.Weight.Medium, *, spacing: float = 0.0) -> QFont:
    f = QFont()
    f.setFamilies(["Segoe UI", "Microsoft YaHei UI", "sans-serif"])
    f.setPixelSize(int(size))
    f.setWeight(weight)
    if spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, float(spacing))
    return f
