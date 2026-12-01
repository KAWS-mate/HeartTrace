"""视觉设计系统：颜色、字体与全局 QSS。

所有颜色集中在此，避免界面各文件出现魔法色值。整体是深色“夜间运动仪表”
风格：深海蓝黑背景、珊瑚红心率主色、薄荷绿成功状态、暖黄有氧区间。
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

# ---------------------------------------------------------------------------
# Palette
# ---------------------------------------------------------------------------
BG = "#090E14"
BG_ELEVATED = "#0C131B"
SIDEBAR = "#0A1017"
SURFACE = "#111923"
SURFACE_ALT = "#141E29"
SURFACE_HOVER = "#1A2634"
SURFACE_SOFT = "#18222E"
BORDER = "#1D2A38"
BORDER_STRONG = "#2B3B4D"

TEXT = "#F4F7FA"
TEXT_SECONDARY = "#9CABBA"
TEXT_MUTED = "#66788A"
TEXT_DIM = "#4F6070"

CORAL = "#FF6873"
CORAL_BRIGHT = "#FF8790"
CORAL_DARK = "#D94C59"
CORAL_SOFT = "#27171C"
MINT = "#5AE3C5"
MINT_SOFT = "#11251F"
BLUE = "#72A9FF"
BLUE_SOFT = "#131E2D"
AMBER = "#F3C96B"
AMBER_SOFT = "#241F15"
ORANGE = "#FFA45C"
DANGER = "#FF6B6B"
WHITE = "#FFFFFF"

# QSS 中的字体族需要双引号转义（中文 Windows 优先微软雅黑）。
FONT_FAMILY = '"Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI"'

FONT_SIZES = {
    "page_title": 25,
    "page_subtitle": 12,
    "card_title": 15,
    "hero_bpm": 76,
    "metric": 25,
}


def qcolor(value: str, alpha: int | None = None) -> QColor:
    color = QColor(value)
    if alpha is not None:
        color.setAlpha(alpha)
    return color


def apply_theme(app: QApplication) -> None:
    """设置 Fusion 风格、深色调色板与全局样式表。"""

    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI", 10))

    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, qcolor(BG))
    palette.setColor(QPalette.ColorRole.WindowText, qcolor(TEXT))
    palette.setColor(QPalette.ColorRole.Base, qcolor(SURFACE))
    palette.setColor(QPalette.ColorRole.AlternateBase, qcolor(SURFACE_ALT))
    palette.setColor(QPalette.ColorRole.Text, qcolor(TEXT))
    palette.setColor(QPalette.ColorRole.Button, qcolor(SURFACE_ALT))
    palette.setColor(QPalette.ColorRole.ButtonText, qcolor(TEXT))
    palette.setColor(QPalette.ColorRole.Highlight, qcolor(CORAL))
    palette.setColor(QPalette.ColorRole.HighlightedText, qcolor("#170B0D"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, qcolor(SURFACE_SOFT))
    palette.setColor(QPalette.ColorRole.ToolTipText, qcolor(TEXT))
    palette.setColor(QPalette.ColorRole.PlaceholderText, qcolor(TEXT_MUTED))
    app.setPalette(palette)
    app.setStyleSheet(STYLESHEET)


STYLESHEET = f"""
* {{
    outline: none;
}}
QWidget {{
    color: {TEXT};
    font-family: {FONT_FAMILY};
    font-size: 13px;
}}
QMainWindow, QDialog {{
    background: {BG};
}}
#Root {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {BG}, stop:0.55 #0B1119, stop:1 #0A0F15);
}}
#Sidebar {{
    background: {SIDEBAR};
    border-right: 1px solid {BORDER};
}}
#SidebarFooter {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 13px;
}}
#BrandName {{
    color: {TEXT};
    font-size: 20px;
    font-weight: 700;
}}
#BrandSub {{
    color: {TEXT_MUTED};
    font-size: 9px;
    font-weight: 600;
}}
#SectionCaption {{
    color: {TEXT_DIM};
    font-size: 10px;
    font-weight: 700;
}}
QLabel#PageTitle {{
    color: {TEXT};
    font-size: {FONT_SIZES["page_title"]}px;
    font-weight: 700;
}}
QLabel#PageSubtitle {{
    color: {TEXT_MUTED};
    font-size: {FONT_SIZES["page_subtitle"]}px;
}}
QLabel#CardTitle {{
    color: {TEXT};
    font-size: {FONT_SIZES["card_title"]}px;
    font-weight: 600;
}}
QLabel#CardCaption {{
    color: {TEXT_MUTED};
    font-size: 11px;
}}
QLabel#MutedLabel {{
    color: {TEXT_MUTED};
    font-size: 12px;
}}
QLabel#SecondaryLabel {{
    color: {TEXT_SECONDARY};
    font-size: 13px;
}}
QLabel#TinyMuted {{
    color: {TEXT_MUTED};
    font-size: 10px;
}}
QLabel#HeroBpm {{
    color: {TEXT};
    font-size: {FONT_SIZES["hero_bpm"]}px;
    font-weight: 700;
}}
QLabel#MetricValue {{
    color: {TEXT};
    font-size: {FONT_SIZES["metric"]}px;
    font-weight: 650;
}}
QLabel#MetricUnit {{
    color: {TEXT_MUTED};
    font-size: 10px;
}}
QLabel#MetricCaption {{
    color: {TEXT_MUTED};
    font-size: 11px;
}}
QLabel#DeviceName {{
    color: {TEXT};
    font-size: 14px;
    font-weight: 600;
}}
QLabel#DialogTitle {{
    color: {TEXT};
    font-size: 20px;
    font-weight: 700;
}}
QLabel#ErrorLabel {{
    color: {DANGER};
    font-size: 12px;
}}
QLabel#SuccessLabel {{
    color: {MINT};
    font-size: 12px;
}}
QLabel#EmptyTitle {{
    color: {TEXT_SECONDARY};
    font-size: 14px;
    font-weight: 600;
}}
QLabel#EmptySub {{
    color: {TEXT_MUTED};
    font-size: 11px;
}}

/* ------------------------------------------------------------------ */
/* Cards                                                               */
/* ------------------------------------------------------------------ */
QFrame[card="true"] {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 17px;
}}
QFrame[card="soft"] {{
    background: {SURFACE_ALT};
    border: 1px solid {BORDER};
    border-radius: 14px;
}}
QFrame#HeroCard {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #1A2431, stop:0.45 #131D27, stop:1 #20181D);
    border: 1px solid #2B303A;
    border-radius: 20px;
}}
QFrame#StatStrip {{
    background: rgba(255, 255, 255, 0.025);
    border-top: 1px solid {BORDER};
}}
QFrame[role="divider"] {{
    background: {BORDER};
    max-height: 1px;
    min-height: 1px;
    border: none;
}}

/* ------------------------------------------------------------------ */
/* Navigation                                                          */
/* ------------------------------------------------------------------ */
QPushButton#NavButton {{
    background: transparent;
    color: {TEXT_SECONDARY};
    border: 1px solid transparent;
    border-radius: 11px;
    padding: 10px 13px;
    text-align: left;
    font-size: 13px;
    font-weight: 500;
}}
QPushButton#NavButton:hover {{
    background: {SURFACE_ALT};
    color: {TEXT};
}}
QPushButton#NavButton:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #2A1A1F, stop:1 #1B1A22);
    color: {TEXT};
    border: 1px solid #46303A;
    font-weight: 600;
}}
QPushButton#NavButton:checked:hover {{
    background: #2A1D22;
}}
QPushButton#FooterButton {{
    background: transparent;
    color: {TEXT_SECONDARY};
    border: none;
    border-radius: 7px;
    padding: 4px 6px;
    text-align: left;
    font-size: 10px;
}}
QPushButton#FooterButton:hover {{
    color: {CORAL};
}}

/* ------------------------------------------------------------------ */
/* Buttons                                                             */
/* ------------------------------------------------------------------ */
QPushButton {{
    background: {SURFACE_ALT};
    color: {TEXT};
    border: 1px solid {BORDER_STRONG};
    border-radius: 9px;
    padding: 8px 14px;
    font-size: 12px;
    font-weight: 500;
    min-height: 20px;
}}
QPushButton:hover {{
    background: {SURFACE_HOVER};
    border-color: #3A4C60;
}}
QPushButton:pressed {{
    background: #0F1720;
}}
QPushButton:disabled {{
    color: {TEXT_DIM};
    background: #111821;
    border-color: #1B2734;
}}
QPushButton#PrimaryButton {{
    background: {CORAL};
    color: #1B0A0D;
    border: 1px solid {CORAL};
    font-weight: 700;
}}
QPushButton#PrimaryButton:hover {{
    background: {CORAL_BRIGHT};
    border-color: {CORAL_BRIGHT};
}}
QPushButton#PrimaryButton:pressed {{
    background: {CORAL_DARK};
}}
QPushButton#SecondaryButton {{
    background: {SURFACE_ALT};
    color: {TEXT};
    border: 1px solid {BORDER_STRONG};
}}
QPushButton#SecondaryButton:hover {{
    background: {SURFACE_HOVER};
    border-color: #3A4C60;
}}
QPushButton#GhostButton {{
    background: transparent;
    color: {TEXT_SECONDARY};
    border: 1px solid transparent;
    padding: 7px 10px;
}}
QPushButton#GhostButton:hover {{
    color: {TEXT};
    background: {SURFACE_ALT};
}}
QPushButton#DangerGhost {{
    background: transparent;
    color: {DANGER};
    border: 1px solid #3D242B;
}}
QPushButton#DangerGhost:hover {{
    background: #27171C;
}}
QPushButton#IconButton {{
    background: {SURFACE_ALT};
    border: 1px solid {BORDER};
    border-radius: 10px;
    padding: 6px;
    min-width: 20px;
    min-height: 20px;
}}
QPushButton#IconButton:hover {{
    background: {SURFACE_HOVER};
    border-color: {BORDER_STRONG};
}}
QPushButton#Segment {{
    background: transparent;
    color: {TEXT_MUTED};
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 6px 13px;
    font-size: 11px;
    font-weight: 500;
    min-height: 18px;
}}
QPushButton#Segment:hover {{
    color: {TEXT_SECONDARY};
}}
QPushButton#Segment:checked {{
    background: {SURFACE_SOFT};
    color: {TEXT};
    border: 1px solid {BORDER_STRONG};
    font-weight: 600;
}}
QPushButton#LinkButton {{
    background: transparent;
    color: {CORAL};
    border: none;
    padding: 2px;
    font-size: 11px;
    text-align: right;
}}
QPushButton#LinkButton:hover {{
    color: {CORAL_BRIGHT};
    text-decoration: underline;
}}
QPushButton#DemoButton {{
    background: {MINT_SOFT};
    border: 1px solid #24483F;
    color: {MINT};
}}
QPushButton#DemoButton:hover {{
    background: #153029;
}}

/* ------------------------------------------------------------------ */
/* Inputs                                                              */
/* ------------------------------------------------------------------ */
QComboBox, QSpinBox, QLineEdit {{
    background: {BG_ELEVATED};
    color: {TEXT};
    border: 1px solid {BORDER_STRONG};
    border-radius: 8px;
    padding: 7px 10px;
    min-height: 22px;
    selection-background-color: {CORAL};
    selection-color: #190A0C;
}}
QComboBox:hover, QSpinBox:hover, QLineEdit:hover {{
    border-color: #40546A;
}}
QComboBox:focus, QSpinBox:focus, QLineEdit:focus {{
    border-color: {CORAL};
}}
QComboBox::drop-down {{
    border: none;
    width: 25px;
}}
QComboBox QAbstractItemView {{
    background: {SURFACE_ALT};
    color: {TEXT};
    border: 1px solid {BORDER_STRONG};
    border-radius: 8px;
    padding: 5px;
    selection-background-color: {SURFACE_HOVER};
    selection-color: {TEXT};
    outline: none;
}}
QSpinBox::up-button, QSpinBox::down-button {{
    width: 18px;
    background: {SURFACE_ALT};
    border: none;
}}
QScrollArea {{
    background: transparent;
    border: none;
}}
QScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: #2A3A4A;
    min-height: 28px;
    border-radius: 4px;
}}
QScrollBar::handle:vertical:hover {{
    background: #3B5064;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QScrollBar:horizontal {{
    height: 8px;
    background: transparent;
}}
QScrollBar::handle:horizontal {{
    background: #2A3A4A;
    min-width: 30px;
    border-radius: 4px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
}}

/* ------------------------------------------------------------------ */
/* Lists / progress / tooltip                                          */
/* ------------------------------------------------------------------ */
QListWidget {{
    background: transparent;
    border: none;
    outline: none;
}}
QListWidget::item {{
    background: {SURFACE_ALT};
    border: 1px solid {BORDER};
    border-radius: 12px;
    margin: 4px 2px;
    padding: 0px;
}}
QListWidget::item:hover {{
    background: {SURFACE_HOVER};
}}
QListWidget::item:selected {{
    background: #1C2530;
    border: 1px solid #5B3B45;
}}
QProgressBar {{
    background: {SURFACE_SOFT};
    border: none;
    border-radius: 3px;
    height: 4px;
    max-height: 4px;
}}
QProgressBar::chunk {{
    background: {CORAL};
    border-radius: 3px;
}}
QToolTip {{
    background: {SURFACE_SOFT};
    color: {TEXT};
    border: 1px solid {BORDER_STRONG};
    border-radius: 5px;
    padding: 6px 8px;
    font-size: 11px;
}}
QMenu {{
    background: {SURFACE_ALT};
    color: {TEXT};
    border: 1px solid {BORDER_STRONG};
    border-radius: 8px;
    padding: 6px;
}}
QMenu::item {{
    padding: 7px 24px 7px 12px;
    border-radius: 5px;
}}
QMenu::item:selected {{
    background: {SURFACE_HOVER};
}}
QCheckBox {{
    color: {TEXT_SECONDARY};
    spacing: 9px;
    font-size: 12px;
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 5px;
    border: 1px solid {BORDER_STRONG};
    background: {BG_ELEVATED};
}}
QCheckBox::indicator:checked {{
    background: {CORAL};
    border-color: {CORAL};
}}
QMessageBox {{
    background: {SURFACE};
}}
"""
