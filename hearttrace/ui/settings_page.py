"""设置页：连接、显示、区间与数据目录。"""

from __future__ import annotations

import logging

from PySide6.QtCore import QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..config import VALID_CHART_WINDOWS, AppSettings, ConfigStore
from ..domain import HEART_ZONES
from ..monitor import MonitorController
from ..paths import DataPaths
from . import theme
from .icons import svg_like_icon
from .widgets import (
    Card,
    SegmentedControl,
    ToggleSwitch,
    divider,
    label,
    primary_button,
)

logger = logging.getLogger(__name__)


class ZoneBar(QWidget):
    """按区间比例绘制的彩色心率刻度条。"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedHeight(12)
        self._max_hr = 190

    def set_max_heart_rate(self, value: int) -> None:
        self._max_hr = max(100, min(230, int(value)))
        self.setToolTip(f"基于最大心率 {self._max_hr} BPM 的区间划分")
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        width = float(self.width())
        height = 8.0
        y = (self.height() - height) / 2

        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, y, width, height), 4, 4)
        painter.setClipPath(clip)
        for index, zone in enumerate(HEART_ZONES):
            upper = zone.upper_pct if zone.upper_pct is not None else 1.0
            lower = zone.lower_pct
            # 最后一档占据剩余宽度，确保整条完整。
            end = 1.0 if index == len(HEART_ZONES) - 1 else min(upper, 1.0)
            x1 = lower * width
            x2 = end * width
            painter.fillRect(
                QRectF(x1, y, x2 - x1 + 0.8, height),
                QColor(theme.zone_color(zone.key)),
            )
        painter.setClipping(False)
        painter.setPen(theme.rgba(theme.TEXT, 18))
        painter.drawRoundedRect(QRectF(0.5, y + 0.5, width - 1, height - 1), 4, 4)


class SettingsPage(QWidget):
    """修改并持久化用户偏好。"""

    settings_saved = Signal()
    status_message = Signal(str)

    def __init__(
        self,
        controller: MonitorController,
        config: ConfigStore,
        paths: DataPaths,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.controller = controller
        self.config = config
        self.paths = paths
        self._build_ui()
        self.refresh_from_config()

    # ------------------------------------------------------------------
    # 构建
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 6, 0)
        content_layout.setSpacing(14)

        columns = QHBoxLayout()
        columns.setSpacing(14)
        left = QVBoxLayout()
        left.setSpacing(14)
        right = QVBoxLayout()
        right.setSpacing(14)

        # ---------------- 设备 ----------------
        device_card = Card(margins=(20, 17, 20, 17), spacing=10)
        device_card.body.addWidget(label("设备与连接", object_name="CardTitle"))
        preferred_box = QFrame()
        preferred_box.setProperty("card", "soft")
        preferred_layout = QHBoxLayout(preferred_box)
        preferred_layout.setContentsMargins(12, 10, 10, 10)
        preferred_layout.setSpacing(10)
        icon = QLabel()
        icon.setFixedSize(38, 38)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setStyleSheet(f"background: {theme.SURFACE_SOFT}; border-radius: 10px;")
        icon.setPixmap(svg_like_icon("watch", theme.CORAL, 20).pixmap(QSize(20, 20)))
        preferred_layout.addWidget(icon)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        self.preferred_name = label("尚无首选设备", color=theme.TEXT, size=12, weight=600)
        self.preferred_address = label("连接成功后会自动记住", object_name="TinyMuted")
        texts.addWidget(self.preferred_name)
        texts.addWidget(self.preferred_address)
        preferred_layout.addLayout(texts, 1)
        self.forget_button = QPushButton("忘记")
        self.forget_button.setObjectName("GhostButton")
        self.forget_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.forget_button.clicked.connect(self._forget_device)
        preferred_layout.addWidget(self.forget_button)
        device_card.body.addWidget(preferred_box)
        self.auto_reconnect_toggle = ToggleSwitch(True)
        device_card.body.addWidget(
            self._setting_row(
                "自动重连",
                "连接中断后自动重试；下次启动时尝试连接上次设备",
                self.auto_reconnect_toggle,
            )
        )
        device_card.body.addWidget(
            label(
                "支持 Bluetooth LE 标准 Heart Rate Service（0x180D）。请先在手表上开启“心率广播”。",
                object_name="TinyMuted",
                wrap=True,
            )
        )
        left.addWidget(device_card)

        # ---------------- 心率区间 ----------------
        zone_card = Card(margins=(20, 17, 20, 17), spacing=11)
        zone_header = QHBoxLayout()
        zone_header.addWidget(label("心率区间", object_name="CardTitle"))
        zone_header.addStretch(1)
        zone_header.addWidget(label("最大心率", object_name="TinyMuted"))
        self.max_hr_spin = QSpinBox()
        self.max_hr_spin.setRange(100, 230)
        self.max_hr_spin.setSuffix(" BPM")
        self.max_hr_spin.setFixedWidth(98)
        self.max_hr_spin.valueChanged.connect(self._update_zones)
        zone_header.addWidget(self.max_hr_spin)
        zone_card.body.addLayout(zone_header)
        self.zone_bar = ZoneBar()
        zone_card.body.addWidget(self.zone_bar)
        self.zone_grid = QGridLayout()
        self.zone_grid.setHorizontalSpacing(16)
        self.zone_grid.setVerticalSpacing(6)
        self._zone_labels: dict[str, QLabel] = {}
        for index, zone in enumerate(HEART_ZONES):
            dot = QLabel()
            dot.setFixedSize(6, 6)
            dot.setStyleSheet(f"background: {theme.zone_color(zone.key)}; border-radius: 3px;")
            name = label(zone.name, color=theme.TEXT_SECONDARY, size=10)
            value = label("", color=theme.TEXT_MUTED, size=10)
            row = QHBoxLayout()
            row.setSpacing(6)
            row.addWidget(dot)
            row.addWidget(name)
            row.addStretch(1)
            row.addWidget(value)
            holder = QWidget()
            holder.setLayout(row)
            self.zone_grid.addWidget(holder, index // 2, index % 2)
            self._zone_labels[zone.key] = value
        zone_card.body.addLayout(self.zone_grid)
        zone_card.body.addWidget(
            label(
                "区间仅基于年龄/最大心率估算，用于训练强度参考，不构成医疗建议。",
                object_name="TinyMuted",
                wrap=True,
            )
        )
        left.addWidget(zone_card)

        # ---------------- 显示与浮窗 ----------------
        display_card = Card(margins=(20, 17, 20, 17), spacing=10)
        display_card.body.addWidget(label("显示与浮窗", object_name="CardTitle"))
        self.theme_mode_control = SegmentedControl(
            (
                ("system", "跟随系统"),
                ("light", "浅色"),
                ("dark", "深色"),
            ),
            current=self.config.settings.theme_mode,
        )
        display_card.body.addWidget(
            self._setting_row(
                "外观主题",
                "随 Windows 自动切换，或固定主题",
                self.theme_mode_control,
            )
        )
        display_card.body.addWidget(divider())
        self.chart_window_combo = QComboBox()
        for value in VALID_CHART_WINDOWS:
            self.chart_window_combo.addItem(f"最近 {value} 分钟", value)
        self.chart_window_combo.setFixedWidth(132)
        display_card.body.addWidget(
            self._setting_row(
                "实时曲线范围",
                "只影响首屏图表；历史页始终显示完整会话",
                self.chart_window_combo,
            )
        )
        display_card.body.addWidget(divider())
        self.float_auto_toggle = ToggleSwitch(True)
        display_card.body.addWidget(
            self._setting_row(
                "监测时自动显示浮窗",
                "在桌面右下角显示置顶的实时心率",
                self.float_auto_toggle,
            )
        )
        display_card.body.addWidget(divider())
        self.float_top_toggle = ToggleSwitch(True)
        display_card.body.addWidget(
            self._setting_row(
                "浮窗始终置顶",
                "让心率保持在其它窗口上方，便于运动中查看",
                self.float_top_toggle,
            )
        )
        display_card.body.addWidget(divider())
        self.tray_toggle = ToggleSwitch(True)
        display_card.body.addWidget(
            self._setting_row(
                "关闭主窗口时留在托盘",
                "监测不中断；可从托盘菜单彻底退出",
                self.tray_toggle,
            )
        )
        right.addWidget(display_card)

        # ---------------- 数据 ----------------
        data_card = Card(margins=(20, 17, 20, 17), spacing=10)
        data_card.body.addWidget(label("数据与存储", object_name="CardTitle"))
        data_card.body.addWidget(
            label(
                "心率数据库、配置和归档均保存在用户目录，不会写入源代码文件夹。",
                object_name="MutedLabel",
                wrap=True,
            )
        )
        path_box = QFrame()
        path_box.setProperty("card", "soft")
        path_layout = QVBoxLayout(path_box)
        path_layout.setContentsMargins(11, 9, 11, 9)
        path_layout.setSpacing(3)
        path_layout.addWidget(label("数据目录", object_name="TinyMuted"))
        self.path_value = label(
            str(self.paths.root), color=theme.TEXT_SECONDARY, size=10, wrap=True
        )
        self.path_value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        path_layout.addWidget(self.path_value)
        data_card.body.addWidget(path_box)
        button_row = QHBoxLayout()
        button_row.setSpacing(8)
        open_data = QPushButton("打开数据目录")
        open_data.setObjectName("SecondaryButton")
        open_data.setIcon(svg_like_icon("folder", theme.TEXT_SECONDARY, 14))
        open_data.setCursor(Qt.CursorShape.PointingHandCursor)
        open_data.clicked.connect(lambda: self._open_path(self.paths.root))
        button_row.addWidget(open_data)
        open_archives = QPushButton("打开归档目录")
        open_archives.setObjectName("SecondaryButton")
        open_archives.setIcon(svg_like_icon("archive", theme.TEXT_SECONDARY, 14))
        open_archives.setCursor(Qt.CursorShape.PointingHandCursor)
        open_archives.clicked.connect(lambda: self._open_path(self.paths.archives))
        button_row.addWidget(open_archives)
        button_row.addStretch(1)
        data_card.body.addLayout(button_row)
        data_card.body.addWidget(
            label(
                "建议定期在「数据归档」创建完整快照；归档包含数据库、CSV 与校验清单。",
                object_name="TinyMuted",
                wrap=True,
            )
        )
        right.addWidget(data_card)
        right.addStretch(1)
        left.addStretch(1)

        columns.addLayout(left, 1)
        columns.addLayout(right, 1)
        content_layout.addLayout(columns)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)

        save_bar = QFrame()
        save_bar.setProperty("card", "soft")
        save_layout = QHBoxLayout(save_bar)
        save_layout.setContentsMargins(15, 9, 10, 9)
        save_layout.setSpacing(10)
        save_layout.addWidget(
            label("设置仅保存在本机 · 修改后需点击保存", object_name="TinyMuted"), 1
        )
        reset = QPushButton("恢复默认")
        reset.setObjectName("GhostButton")
        reset.setCursor(Qt.CursorShape.PointingHandCursor)
        reset.clicked.connect(self._reset_defaults)
        save_layout.addWidget(reset)
        self.save_button = primary_button("check", "保存设置")
        self.save_button.clicked.connect(self._save)
        save_layout.addWidget(self.save_button)
        outer.addWidget(save_bar)
        self._update_zones(self.max_hr_spin.value())

    def _setting_row(self, title: str, description: str, control: QWidget) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(12)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(label(title, color=theme.TEXT, size=12, weight=500))
        text.addWidget(label(description, color=theme.TEXT_MUTED, size=9, wrap=True))
        layout.addLayout(text, 1)
        layout.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
        return row

    # ------------------------------------------------------------------
    # 数据 / 行为
    # ------------------------------------------------------------------
    def refresh_from_config(self) -> None:
        settings = self.config.settings
        preferred = settings.preferred_device_name or ""
        address = settings.preferred_device_address or ""
        self.preferred_name.setText(preferred or "尚无首选设备")
        self.preferred_address.setText(
            address if address else "连接成功后会自动记住，用于下次自动连接"
        )
        self.forget_button.setVisible(bool(address))
        self.auto_reconnect_toggle.setChecked(settings.auto_reconnect)
        self.theme_mode_control.set_current(settings.theme_mode)
        self.chart_window_combo.setCurrentIndex(
            max(0, self.chart_window_combo.findData(settings.chart_window_minutes))
        )
        self.float_auto_toggle.setChecked(settings.floating_auto_show)
        self.float_top_toggle.setChecked(settings.floating_always_on_top)
        self.tray_toggle.setChecked(settings.close_to_tray)
        self.max_hr_spin.setValue(settings.max_heart_rate)
        self.path_value.setText(str(self.paths.root))
        self._update_zones(self.max_hr_spin.value())

    def _update_zones(self, max_hr: int) -> None:
        self.zone_bar.set_max_heart_rate(max_hr)
        for zone in HEART_ZONES:
            lower = int(round(max_hr * zone.lower_pct))
            if zone.upper_pct is None:
                text = f"{lower}+"
            else:
                upper = int(round(max_hr * zone.upper_pct))
                text = f"{lower}–{upper}"
            self._zone_labels[zone.key].setText(text)
            self._zone_labels[zone.key].setToolTip(f"{text} BPM")

    def _forget_device(self) -> None:
        self.controller.forget_preferred_device()
        self.refresh_from_config()
        self.settings_saved.emit()
        self.status_message.emit("已忘记首选设备")

    def _reset_defaults(self) -> None:
        defaults = AppSettings(
            preferred_device_address=self.config.settings.preferred_device_address,
            preferred_device_name=self.config.settings.preferred_device_name,
        )
        self.auto_reconnect_toggle.setChecked(defaults.auto_reconnect)
        self.theme_mode_control.set_current(defaults.theme_mode)
        self.chart_window_combo.setCurrentIndex(
            max(0, self.chart_window_combo.findData(defaults.chart_window_minutes))
        )
        self.float_auto_toggle.setChecked(defaults.floating_auto_show)
        self.float_top_toggle.setChecked(defaults.floating_always_on_top)
        self.tray_toggle.setChecked(defaults.close_to_tray)
        self.max_hr_spin.setValue(defaults.max_heart_rate)
        self.status_message.emit("已恢复默认值，点击「保存设置」后生效")

    def _save(self) -> None:
        settings = self.config.settings
        settings.auto_reconnect = self.auto_reconnect_toggle.isChecked()
        settings.theme_mode = self.theme_mode_control.current_value() or "system"
        settings.chart_window_minutes = int(self.chart_window_combo.currentData() or 60)
        settings.floating_auto_show = self.float_auto_toggle.isChecked()
        settings.floating_always_on_top = self.float_top_toggle.isChecked()
        settings.close_to_tray = self.tray_toggle.isChecked()
        settings.max_heart_rate = self.max_hr_spin.value()
        try:
            self.config.save()
        except OSError as exc:
            logger.exception("保存设置失败")
            self.status_message.emit(f"保存设置失败：{exc}")
            return
        self.controller.apply_settings()
        self.settings_saved.emit()
        self.status_message.emit("设置已保存")

    def _open_path(self, path) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def on_shown(self) -> None:
        self.refresh_from_config()
