"""双主题配色解析测试。"""

from __future__ import annotations

from PySide6.QtWidgets import QApplication

from hearttrace.ui import theme


def test_resolve_system_theme():
    assert theme.resolve_mode("system", "light") == "light"
    assert theme.resolve_mode("system", "dark") == "dark"
    assert theme.resolve_mode("light", "dark") == "light"
    assert theme.resolve_mode("dark", "light") == "dark"
    assert theme.resolve_mode("invalid", "light") == "light"


def test_palettes_have_same_keys():
    assert set(theme.DARK_PALETTE) == set(theme.LIGHT_PALETTE)


def test_configure_switches_module_colors(qapp: QApplication):
    theme.apply_theme(qapp, "dark")
    assert theme.current_theme() == "dark"
    assert theme.zone_color("rest") == theme.DARK_ZONE_COLORS["rest"]
    dark_background = theme.BG

    theme.apply_theme(qapp, "light")
    assert theme.current_theme() == "light"
    assert theme.zone_color("rest") == theme.LIGHT_ZONE_COLORS["rest"]
    light_background = theme.BG
    assert dark_background != light_background
    sheet = theme.build_stylesheet()
    assert "QPushButton#PrimaryButton" in sheet

    # 恢复深色，避免影响同一进程里后续测试的基线。
    theme.apply_theme(qapp, "dark")
