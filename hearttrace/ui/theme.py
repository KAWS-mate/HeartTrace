# ruff: noqa: F821
# 说明：颜色名通过 _apply_palette() 动态写入模块 globals()，静态分析器无法看到；
# 这是运行时切换主题、同时保持 `theme.SURFACE` 这种简洁写法的有意设计。
"""视觉设计系统：深色/浅色主题、系统主题检测与全局 QSS。

主题有三种请求模式：

- ``system``：跟随 Windows 的应用主题（Qt 6 的 ``QStyleHints.colorScheme``，
  在无法识别时回退读取 Windows 注册表）；
- ``dark``：深海蓝黑 + 珊瑚红；
- ``light``：雾白 + 深珊瑚红。

模块级颜色常量在切换主题时会整体重新赋值。界面采用“主题变化时重建中央控件”
的方式应用新样式（见 ``MainWindow._apply_theme_change``），这样所有内联样式和
自绘控件都能获得一致的新配色，而不是留下半新半旧的控件。
"""

from __future__ import annotations

import logging
import os
import sys
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication

logger = logging.getLogger(__name__)

THEME_MODES = ("system", "light", "dark")
THEME_LABELS = {"system": "跟随系统", "light": "浅色", "dark": "深色"}

FONT_FAMILY = '"Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI"'
FONT_SIZES = {
    "page_title": 25,
    "page_subtitle": 12,
    "card_title": 15,
    "hero_bpm": 76,
    "metric": 25,
}


# ---------------------------------------------------------------------------
# 两套调色板
# ---------------------------------------------------------------------------
DARK_PALETTE: dict[str, Any] = {
    "BG": "#090E14",
    "BG_ELEVATED": "#0C131B",
    "SIDEBAR": "#0A1017",
    "SURFACE": "#111923",
    "SURFACE_ALT": "#141E29",
    "SURFACE_HOVER": "#1A2634",
    "SURFACE_SOFT": "#18222E",
    "BORDER": "#1D2A38",
    "BORDER_STRONG": "#2B3B4D",
    "TEXT": "#F4F7FA",
    "TEXT_SECONDARY": "#9CABBA",
    "TEXT_MUTED": "#66788A",
    "TEXT_DIM": "#4F6070",
    "CORAL": "#FF6873",
    "CORAL_BRIGHT": "#FF8790",
    "CORAL_DARK": "#D94C59",
    "CORAL_SOFT": "#27171C",
    "MINT": "#5AE3C5",
    "MINT_SOFT": "#11251F",
    "BLUE": "#72A9FF",
    "BLUE_SOFT": "#131E2D",
    "AMBER": "#F3C96B",
    "AMBER_SOFT": "#241F15",
    "ORANGE": "#FFA45C",
    "DANGER": "#FF6B6B",
    "WHITE": "#FFFFFF",
    "ON_ACCENT": "#1B0A0D",
    "ROOT_MID": "#0B1119",
    "ROOT_END": "#0A0F15",
    "WEAK_BORDER": "rgba(255, 255, 255, 0.045)",
    "STAT_STRIP_BG": "rgba(255, 255, 255, 0.025)",
    "NAV_GRADIENT_START": "#2A1A1F",
    "NAV_GRADIENT_END": "#1B1A22",
    "NAV_BORDER": "#46303A",
    "NAV_HOVER": "#2A1D22",
    "HERO_START": "#1A2431",
    "HERO_MID": "#131D27",
    "HERO_END": "#20181D",
    "HERO_BORDER": "#2B303A",
    "BUTTON_PRESSED_BG": "#0F1720",
    "BUTTON_DISABLED_BG": "#111821",
    "BUTTON_DISABLED_BORDER": "#1B2734",
    "BUTTON_DISABLED_TEXT": "#4F6070",
    "BUTTON_HOVER_BORDER": "#3A4C60",
    "INPUT_HOVER_BORDER": "#40546A",
    "DANGER_BORDER": "#3D242B",
    "DANGER_HOVER_BG": "#27171C",
    "DEMO_BORDER": "#24483F",
    "DEMO_HOVER_BG": "#153029",
    "SCROLL_HANDLE": "#2A3A4A",
    "SCROLL_HANDLE_HOVER": "#3B5064",
    "LIST_SELECTED_BG": "#1C2530",
    "LIST_SELECTED_BORDER": "#5B3B45",
    "CONTROL_OVERLAY_ALPHA": 18,
    "ORB_CENTER": "#1C2733",
    "ORB_EDGE": "#101820",
    "ORB_IDLE_TOP": "#3A4756",
    "ORB_IDLE_BOTTOM": "#26313E",
    "ORB_LINE_RGBA": "rgba(255, 255, 255, 30)",
    # 浮窗：低不透明度灰色玻璃
    "FLOAT_TOP_RGB": (30, 35, 41),
    "FLOAT_BOTTOM_RGB": (13, 17, 22),
    "FLOAT_TOP_ALPHA": 145,
    "FLOAT_BOTTOM_ALPHA": 165,
    "FLOAT_BORDER_RGB": (255, 255, 255),
    "FLOAT_BORDER_ALPHA": 40,
    "FLOAT_TEXT": "#F7FAFC",
    "FLOAT_MUTED": "#C5CFD9",
    "FLOAT_DIM": "#98A7B5",
    "FLOAT_SHADOW_ALPHA": 26,
    "FLOAT_GLOW_ALPHA": 24,
    "FLOAT_MICRO_ALPHA": 46,
    "TITLEBAR_DARK": True,
}

LIGHT_PALETTE: dict[str, Any] = {
    "BG": "#F1F4F7",
    "BG_ELEVATED": "#FFFFFF",
    "SIDEBAR": "#FFFFFF",
    "SURFACE": "#FFFFFF",
    "SURFACE_ALT": "#F6F8FA",
    "SURFACE_HOVER": "#EDF1F5",
    "SURFACE_SOFT": "#EDF2F6",
    "BORDER": "#E2E8EE",
    "BORDER_STRONG": "#CBD4DE",
    "TEXT": "#18232E",
    "TEXT_SECONDARY": "#506071",
    "TEXT_MUTED": "#7A8998",
    "TEXT_DIM": "#9BA8B4",
    "CORAL": "#E24956",
    "CORAL_BRIGHT": "#F0616B",
    "CORAL_DARK": "#C73644",
    "CORAL_SOFT": "#FDEDEF",
    "MINT": "#0D9B86",
    "MINT_SOFT": "#E8F8F3",
    "BLUE": "#3273D1",
    "BLUE_SOFT": "#EAF2FC",
    "AMBER": "#A97109",
    "AMBER_SOFT": "#FCF3DF",
    "ORANGE": "#B86119",
    "DANGER": "#D33F4C",
    "WHITE": "#FFFFFF",
    "ON_ACCENT": "#FFFFFF",
    "ROOT_MID": "#F6F8FA",
    "ROOT_END": "#ECF0F4",
    "WEAK_BORDER": "rgba(20, 32, 44, 0.075)",
    "STAT_STRIP_BG": "rgba(20, 32, 44, 0.026)",
    "NAV_GRADIENT_START": "#FDECEE",
    "NAV_GRADIENT_END": "#FFF8F9",
    "NAV_BORDER": "#F0C8CD",
    "NAV_HOVER": "#FBF3F4",
    "HERO_START": "#FFFFFF",
    "HERO_MID": "#FFFAFA",
    "HERO_END": "#F3F7FD",
    "HERO_BORDER": "#ECDFE2",
    "BUTTON_PRESSED_BG": "#EAF0F5",
    "BUTTON_DISABLED_BG": "#F1F4F6",
    "BUTTON_DISABLED_BORDER": "#E5EAF0",
    "BUTTON_DISABLED_TEXT": "#A5B0BB",
    "BUTTON_HOVER_BORDER": "#B7C3CF",
    "INPUT_HOVER_BORDER": "#B7C4D1",
    "DANGER_BORDER": "#EFC8CD",
    "DANGER_HOVER_BG": "#FCEFF1",
    "DEMO_BORDER": "#BEE3DB",
    "DEMO_HOVER_BG": "#DFF5F0",
    "SCROLL_HANDLE": "#C8D3DD",
    "SCROLL_HANDLE_HOVER": "#A9B8C7",
    "LIST_SELECTED_BG": "#FFF6F7",
    "LIST_SELECTED_BORDER": "#EEC0C4",
    "CONTROL_OVERLAY_ALPHA": 22,
    "ORB_CENTER": "#FFFFFF",
    "ORB_EDGE": "#F3F6F9",
    "ORB_IDLE_TOP": "#DCE3E9",
    "ORB_IDLE_BOTTOM": "#C7D1DB",
    "ORB_LINE_RGBA": "rgba(22, 38, 54, 28)",
    # 浅色玻璃：依旧保持明显透出底层内容
    "FLOAT_TOP_RGB": (250, 252, 253),
    "FLOAT_BOTTOM_RGB": (231, 236, 240),
    "FLOAT_TOP_ALPHA": 155,
    "FLOAT_BOTTOM_ALPHA": 172,
    "FLOAT_BORDER_RGB": (20, 34, 48),
    "FLOAT_BORDER_ALPHA": 28,
    "FLOAT_TEXT": "#17232E",
    "FLOAT_MUTED": "#4E5E6E",
    "FLOAT_DIM": "#71808F",
    "FLOAT_SHADOW_ALPHA": 20,
    "FLOAT_GLOW_ALPHA": 18,
    "FLOAT_MICRO_ALPHA": 34,
    "TITLEBAR_DARK": False,
}

PALETTES = {"dark": DARK_PALETTE, "light": LIGHT_PALETTE}

# 心率区间的主题色：浅色主题使用更深的色相保证白底可读。
DARK_ZONE_COLORS = {
    "rest": "#69A7FF",
    "warmup": "#53D6C4",
    "fat_burn": "#7DDC7D",
    "aerobic": "#F4C95D",
    "anaerobic": "#FF9F55",
    "maximum": "#FF6978",
}
LIGHT_ZONE_COLORS = {
    "rest": "#2F6FCC",
    "warmup": "#0A8E7B",
    "fat_burn": "#348A3A",
    "aerobic": "#A3730C",
    "anaerobic": "#B45F1B",
    "maximum": "#D43A48",
}

_mode = "dark"
_resolved = "dark"


# ---------------------------------------------------------------------------
# 主题解析与状态
# ---------------------------------------------------------------------------
def _normalize_mode(mode: str | None) -> str:
    return mode if mode in THEME_MODES else "system"


def detect_system_theme() -> str:
    """检测系统应用主题，返回 ``light`` 或 ``dark``。

    Qt 6 的 colorScheme 最可靠；个别 Windows 版本/远端桌面会返回 Unknown，
    这时读取当前用户的 ``AppsUseLightTheme`` 注册表值。任何失败都回退深色，
    保证应用始终可用。
    """

    app = QGuiApplication.instance()
    if app is not None:
        try:
            scheme = app.styleHints().colorScheme()
            if scheme == Qt.ColorScheme.Light:
                return "light"
            if scheme == Qt.ColorScheme.Dark:
                return "dark"
        except Exception:  # noqa: BLE001 - 老版本 Qt/平台没有该 API
            pass

    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            ) as key:
                value, _kind = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return "light" if int(value) else "dark"
        except (OSError, ValueError):
            pass
    return "dark"


def resolve_mode(mode: str | None, system_theme: str | None = None) -> str:
    """把请求模式解析成最终 ``light``/``dark``。"""

    normalized = _normalize_mode(mode)
    if normalized == "light":
        return "light"
    if normalized == "dark":
        return "dark"
    system = system_theme if system_theme in ("light", "dark") else detect_system_theme()
    return system


def configure(mode: str | None, system_theme: str | None = None) -> str:
    """更新主题状态与颜色全局变量，返回解析后的主题。"""

    global _mode, _resolved
    _mode = _normalize_mode(mode)
    _resolved = resolve_mode(_mode, system_theme)
    _apply_palette(_resolved)
    return _resolved


def _apply_palette(name: str) -> None:
    palette = PALETTES.get(name, DARK_PALETTE)
    globals().update(palette)


def current_mode() -> str:
    """请求模式（可能是 system）。"""

    return _mode


def current_theme() -> str:
    """当前实际生效的 ``light``/``dark``。"""

    return _resolved


def is_dark() -> bool:
    return _resolved == "dark"


def theme_label(theme_name: str | None = None) -> str:
    return THEME_LABELS.get(theme_name or _mode, "跟随系统")


def zone_color(zone_key: str) -> str:
    colors = DARK_ZONE_COLORS if _resolved == "dark" else LIGHT_ZONE_COLORS
    return colors.get(zone_key, colors["rest"])


def rgba(color: str | QColor, alpha: int = 255) -> QColor:
    """把十六进制颜色转为带透明度的 QColor。"""

    value = QColor(color) if isinstance(color, str) else QColor(color)
    value.setAlpha(alpha)
    return value


def qcolor(value: str, alpha: int | None = None) -> QColor:
    color = QColor(value)
    if alpha is not None:
        color.setAlpha(alpha)
    return color


# 初始化模块级颜色名，导入本模块的控件即可直接使用 theme.TEXT 等。
_apply_palette("dark")


# ---------------------------------------------------------------------------
# Qt 应用主题
# ---------------------------------------------------------------------------
def _make_palette() -> QPalette:
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, qcolor(BG))
    palette.setColor(QPalette.ColorRole.WindowText, qcolor(TEXT))
    palette.setColor(QPalette.ColorRole.Base, qcolor(SURFACE))
    palette.setColor(QPalette.ColorRole.AlternateBase, qcolor(SURFACE_ALT))
    palette.setColor(QPalette.ColorRole.Text, qcolor(TEXT))
    palette.setColor(QPalette.ColorRole.Button, qcolor(SURFACE_ALT))
    palette.setColor(QPalette.ColorRole.ButtonText, qcolor(TEXT))
    palette.setColor(QPalette.ColorRole.Highlight, qcolor(CORAL))
    palette.setColor(QPalette.ColorRole.HighlightedText, qcolor(ON_ACCENT))
    palette.setColor(QPalette.ColorRole.ToolTipBase, qcolor(SURFACE_SOFT))
    palette.setColor(QPalette.ColorRole.ToolTipText, qcolor(TEXT))
    palette.setColor(QPalette.ColorRole.PlaceholderText, qcolor(TEXT_MUTED))
    return palette


def apply_theme(app: QApplication, mode: str | None = None) -> str:
    """应用当前/指定主题到整个应用，返回最终主题。

    调用者应在应用启动时传入配置中的 mode；切换主题时先调用 configure 或
    通过本函数的 mode 参数，然后再重建界面控件。
    """

    if mode is not None:
        configure(mode)
    else:
        _apply_palette(_resolved)
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI", 10))
    app.setPalette(_make_palette())
    app.setStyleSheet(build_stylesheet())
    app.setProperty("hearttraceTheme", _resolved)
    return _resolved


def apply_native_titlebar(window: Any, dark: bool | None = None) -> None:
    """在 Windows 上让系统标题栏跟随应用主题。

    Qt 本身没有跨平台的标题栏颜色 API；Windows 10/11 使用
    ``DWMWA_USE_IMMERSIVE_DARK_MODE``（属性 20，旧版本为 19）。
    """

    if os.name != "nt" or window is None:
        return
    use_dark = _resolved == "dark" if dark is None else bool(dark)
    try:
        import ctypes

        hwnd = int(window.winId())
        value = ctypes.c_int(1 if use_dark else 0)
        dwmapi = ctypes.windll.dwmapi
        for attribute in (20, 19):
            result = dwmapi.DwmSetWindowAttribute(
                hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)
            )
            if result == 0:
                break
    except Exception:  # noqa: BLE001 - 标题栏美化失败不影响功能
        pass


# ---------------------------------------------------------------------------
# 全局样式表
# ---------------------------------------------------------------------------
def build_stylesheet() -> str:
    """基于当前颜色全局变量生成完整 QSS。"""

    if sys.platform != "win32":  # 保持字体回退可用
        font_family = FONT_FAMILY
    else:
        font_family = FONT_FAMILY

    return f"""
* {{
    outline: none;
}}
QWidget {{
    color: {TEXT};
    font-family: {font_family};
    font-size: 13px;
}}
QMainWindow, QDialog {{
    background: {BG};
}}
#Root {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {BG}, stop:0.55 {ROOT_MID}, stop:1 {ROOT_END});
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
QLabel#DeviceGroupCaption {{
    color: {TEXT_MUTED};
    font-size: 10px;
    font-weight: 700;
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
        stop:0 {HERO_START}, stop:0.45 {HERO_MID}, stop:1 {HERO_END});
    border: 1px solid {HERO_BORDER};
    border-radius: 20px;
}}
QFrame#StatStrip {{
    background: {STAT_STRIP_BG};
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
        stop:0 {NAV_GRADIENT_START}, stop:1 {NAV_GRADIENT_END});
    color: {TEXT};
    border: 1px solid {NAV_BORDER};
    font-weight: 600;
}}
QPushButton#NavButton:checked:hover {{
    background: {NAV_HOVER};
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
    border-color: {BUTTON_HOVER_BORDER};
}}
QPushButton:pressed {{
    background: {BUTTON_PRESSED_BG};
}}
QPushButton:disabled {{
    color: {BUTTON_DISABLED_TEXT};
    background: {BUTTON_DISABLED_BG};
    border-color: {BUTTON_DISABLED_BORDER};
}}
QPushButton#PrimaryButton {{
    background: {CORAL};
    color: {ON_ACCENT};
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
    border-color: {BUTTON_HOVER_BORDER};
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
    border: 1px solid {DANGER_BORDER};
}}
QPushButton#DangerGhost:hover {{
    background: {DANGER_HOVER_BG};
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
    background: {SURFACE};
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
    border: 1px solid {DEMO_BORDER};
    color: {MINT};
}}
QPushButton#DemoButton:hover {{
    background: {DEMO_HOVER_BG};
}}
QPushButton#DeviceGroupHeader {{
    background: transparent;
    color: {TEXT_SECONDARY};
    border: none;
    border-radius: 7px;
    padding: 5px 7px;
    text-align: left;
    font-size: 10px;
    font-weight: 700;
}}
QPushButton#DeviceGroupHeader:hover {{
    background: {SURFACE_ALT};
    color: {TEXT};
}}
QFrame#NumberStepper {{
    background: {BG_ELEVATED};
    border: 1px solid {BORDER_STRONG};
    border-radius: 9px;
}}
QFrame#NumberStepper:focus {{
    border-color: {CORAL};
}}
QSpinBox#StepperSpinBox {{
    background: transparent;
    border: none;
    border-radius: 0;
    padding: 0 2px;
    color: {TEXT};
    font-size: 13px;
    font-weight: 600;
}}
QSpinBox#StepperSpinBox:focus {{
    border: none;
}}
QSpinBox#StepperSpinBox::up-button,
QSpinBox#StepperSpinBox::down-button {{
    width: 0;
    height: 0;
    border: none;
    background: transparent;
}}
QPushButton#StepperButton {{
    background: {SURFACE_ALT};
    color: {TEXT_SECONDARY};
    border: 1px solid {BORDER};
    border-radius: 7px;
    padding: 0;
    min-width: 28px;
    max-width: 28px;
    min-height: 28px;
    max-height: 28px;
}}
QPushButton#StepperButton:hover {{
    background: {SURFACE_HOVER};
    border: 1px solid {BORDER_STRONG};
}}
QPushButton#StepperButton:pressed {{
    background: {SURFACE_SOFT};
}}
QPushButton#StepperButton:disabled {{
    background: {SURFACE_SOFT};
    border: 1px solid {BORDER};
}}
QFrame#DeviceRow {{
    background: {SURFACE_ALT};
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QFrame#DeviceRow:hover {{
    background: {SURFACE_HOVER};
    border-color: {BORDER_STRONG};
}}
QFrame#DeviceRow[selected="true"] {{
    background: {LIST_SELECTED_BG};
    border: 1px solid {LIST_SELECTED_BORDER};
}}
QFrame#DeviceRow[selected="true"]:hover {{
    background: {LIST_SELECTED_BG};
    border-color: {LIST_SELECTED_BORDER};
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
    selection-color: {ON_ACCENT};
}}
QComboBox:hover, QSpinBox:hover, QLineEdit:hover {{
    border-color: {INPUT_HOVER_BORDER};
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
    background: {SCROLL_HANDLE};
    min-height: 28px;
    border-radius: 4px;
}}
QScrollBar::handle:vertical:hover {{
    background: {SCROLL_HANDLE_HOVER};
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
    background: {SCROLL_HANDLE};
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
    background: {LIST_SELECTED_BG};
    border: 1px solid {LIST_SELECTED_BORDER};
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
