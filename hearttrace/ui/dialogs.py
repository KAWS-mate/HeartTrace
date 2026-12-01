"""设备扫描 / 选择对话框。

扫描结果分为两个明确的组：

1. **心率设备**：广播了标准 Heart Rate Service (0x180D) 的设备；
2. **其它蓝牙设备**：普通 BLE 设备，默认收起，避免干扰心率手表的选择。

用户仍可手动展开普通设备进行尝试连接（极少数设备连接后才发现心率服务）。
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..domain import DiscoveredDevice
from ..monitor import MonitorController
from . import theme
from .icons import svg_like_icon
from .widgets import EmptyState, label, primary_button


def _badge_style(heart_rate: bool) -> str:
    """主题切换后对话框会重建，因此徽标样式必须在使用时生成。"""

    if heart_rate:
        return (
            f"color: {theme.MINT}; background: {theme.MINT_SOFT};"
            f"border: 1px solid {theme.WEAK_BORDER}; border-radius: 5px;"
            "padding: 2px 6px; font-size: 9px; font-weight: 600;"
        )
    return (
        f"color: {theme.TEXT_MUTED}; background: {theme.SURFACE_SOFT};"
        f"border: 1px solid {theme.WEAK_BORDER}; border-radius: 5px;"
        "padding: 2px 6px; font-size: 9px;"
    )


class _SignalDot(QWidget):
    """蓝牙图标的圆形底色。"""

    def __init__(self, size: int = 40, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.CORAL_SOFT))
        painter.drawRoundedRect(self.rect(), 11, 11)
        icon = svg_like_icon("bluetooth", theme.CORAL, 22).pixmap(QSize(22, 22))
        painter.drawPixmap((self.width() - 22) // 2, (self.height() - 22) // 2, icon)


class _DeviceRow(QFrame):
    """可点击的设备行。"""

    clicked = Signal(object)
    activated = Signal(object)

    def __init__(self, device: DiscoveredDevice, parent: QWidget | None = None):
        super().__init__(parent)
        self.device = device
        self._selected = False
        self.setObjectName("DeviceRow")
        self.setProperty("selected", False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumHeight(62)
        self.setToolTip(
            f"{device.display_name}\n{device.address}\n"
            + ("已广播标准心率服务" if device.has_heart_rate_service else "普通蓝牙设备")
        )
        self.setAccessibleName(
            f"{device.display_name}，"
            + ("心率广播设备" if device.has_heart_rate_service else "普通蓝牙设备")
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(11)

        icon = QLabel()
        icon.setFixedSize(34, 34)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        icon.setStyleSheet(f"background: {theme.SURFACE_SOFT}; border-radius: 9px;")
        icon_color = theme.MINT if device.has_heart_rate_service else theme.TEXT_MUTED
        icon_name = "watch" if device.has_heart_rate_service else "bluetooth"
        icon.setPixmap(svg_like_icon(icon_name, icon_color, 19).pixmap(QSize(19, 19)))
        layout.addWidget(icon)

        text_box = QVBoxLayout()
        text_box.setSpacing(3)
        name = label(device.display_name, object_name="DeviceName")
        name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        name.setToolTip(device.display_name)
        address = label(device.address, object_name="TinyMuted")
        name.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        address.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        text_box.addWidget(name)
        text_box.addWidget(address)
        layout.addLayout(text_box, 1)

        badge = QLabel("心率广播" if device.has_heart_rate_service else "普通蓝牙")
        badge.setStyleSheet(_badge_style(device.has_heart_rate_service))
        badge.setFixedHeight(20)
        badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)

        rssi_text = "—" if device.rssi is None else f"{device.rssi} dBm"
        rssi = label(rssi_text, object_name="TinyMuted")
        rssi.setFixedWidth(58)
        rssi.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        rssi.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(rssi)

    @property
    def is_selected(self) -> bool:
        return self._selected

    def set_selected(self, selected: bool) -> None:
        if self._selected == selected:
            return
        self._selected = selected
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(
            event.position().toPoint()
        ):
            self.clicked.emit(self)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit(self)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.activated.emit(self)
            event.accept()
            return
        super().keyPressEvent(event)


class DeviceDialog(QDialog):
    """扫描周边 BLE 设备，并优先展示心率广播设备。"""

    def __init__(self, controller: MonitorController, parent: QWidget | None = None):
        super().__init__(parent)
        self.controller = controller
        self._devices: list[DiscoveredDevice] = []
        self._device_rows: list[_DeviceRow] = []
        self._other_rows: list[_DeviceRow] = []
        self._selected_row: _DeviceRow | None = None
        self._other_expanded = False
        self._drag_origin: QPoint | None = None

        self.setModal(True)
        self.setWindowTitle("连接心率设备")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.resize(574, 600)

        root = QFrame()
        root.setObjectName("DialogPanel")
        root.setStyleSheet(
            f"QFrame#DialogPanel {{ background: {theme.SURFACE};"
            f"border: 1px solid {theme.BORDER_STRONG}; border-radius: 18px; }}"
        )
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(root)

        layout = QVBoxLayout(root)
        layout.setContentsMargins(24, 21, 24, 20)
        layout.setSpacing(12)

        # 标题栏
        header = QHBoxLayout()
        header.setSpacing(11)
        header.addWidget(_SignalDot())
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = label("连接心率设备", object_name="DialogTitle")
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        subtitle = label(
            "优先连接「心率设备」分组；普通蓝牙设备默认收起",
            object_name="MutedLabel",
        )
        subtitle.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box, 1)
        close = QPushButton()
        close.setObjectName("IconButton")
        close.setIcon(svg_like_icon("close", theme.TEXT_MUTED, 16))
        close.setFixedSize(32, 32)
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.clicked.connect(self.reject)
        header.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        # 扫描状态条
        scan_row = QHBoxLayout()
        scan_row.setSpacing(10)
        self.scan_status = label("准备扫描", object_name="MutedLabel")
        self.scan_status.setStyleSheet(f"color: {theme.TEXT_SECONDARY}; font-size: 11px;")
        scan_row.addWidget(self.scan_status, 1)
        self.rescan_button = QPushButton("重新扫描")
        self.rescan_button.setObjectName("GhostButton")
        self.rescan_button.setIcon(svg_like_icon("refresh", theme.TEXT_SECONDARY, 14))
        self.rescan_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rescan_button.clicked.connect(self.start_scan)
        scan_row.addWidget(self.rescan_button)
        layout.addLayout(scan_row)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(3)
        layout.addWidget(self.progress)

        self.error_label = label("", object_name="ErrorLabel", wrap=True)
        self.error_label.hide()
        layout.addWidget(self.error_label)

        # 结果页：分组滚动列表
        self.stack = QStackedWidget()
        self.stack.setMinimumHeight(330)
        results_page = QWidget()
        results_layout = QVBoxLayout(results_page)
        results_layout.setContentsMargins(0, 0, 0, 0)
        self.results_scroll = QScrollArea()
        self.results_scroll.setWidgetResizable(True)
        self.results_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.results_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.results_host = QWidget()
        self.results_list = QVBoxLayout(self.results_host)
        self.results_list.setContentsMargins(0, 0, 4, 0)
        self.results_list.setSpacing(6)
        self.results_list.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.results_scroll.setWidget(self.results_host)
        results_layout.addWidget(self.results_scroll)
        self.stack.addWidget(results_page)

        self.empty_state = EmptyState(
            "还没有发现心率设备",
            "请确认手表上的「心率广播 / 广播心率」已开启，\n并让手表保持亮屏；也可以先使用演示模式体验。",
            icon_name="bluetooth",
        )
        empty_container = QWidget()
        empty_layout = QVBoxLayout(empty_container)
        empty_layout.setContentsMargins(0, 0, 0, 0)
        empty_layout.addWidget(self.empty_state)
        self.stack.addWidget(empty_container)
        layout.addWidget(self.stack, 1)

        # 底部操作
        footer = QHBoxLayout()
        footer.setSpacing(9)
        self.demo_button = QPushButton("使用演示模式")
        self.demo_button.setObjectName("DemoButton")
        self.demo_button.setIcon(svg_like_icon("play", theme.MINT, 14))
        self.demo_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.demo_button.clicked.connect(self._start_demo)
        footer.addWidget(self.demo_button)
        footer.addStretch(1)

        self.cancel_button = QPushButton("取消")
        self.cancel_button.setObjectName("GhostButton")
        self.cancel_button.clicked.connect(self.reject)
        footer.addWidget(self.cancel_button)

        self.connect_button = primary_button("bluetooth", "连接所选设备")
        self.connect_button.setEnabled(False)
        self.connect_button.clicked.connect(self._connect_selected)
        footer.addWidget(self.connect_button)
        layout.addLayout(footer)

        controller.devices_found.connect(self._on_devices)
        controller.scan_state_changed.connect(self._on_scan_state)
        controller.scan_failed.connect(self._on_scan_failed)

        QTimer.singleShot(120, self.start_scan)

    # ------------------------------------------------------------------
    # 扫描与结果分组
    # ------------------------------------------------------------------
    def _clear_results(self) -> None:
        while self.results_list.count():
            item = self.results_list.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self._device_rows = []
        self._other_rows = []
        self._selected_row = None
        self.connect_button.setEnabled(False)
        self.connect_button.setText("连接所选设备")

    def start_scan(self) -> None:
        self._devices = []
        self._other_expanded = False
        self._clear_results()
        self.stack.setCurrentIndex(1)
        self.empty_state.title.setText("正在扫描…")
        self.empty_state.subtitle.setText("约 7 秒内完成，请把手表靠近电脑")
        self.scan_status.setText("正在搜索附近的蓝牙设备…")
        self.error_label.hide()
        self.controller.request_scan()

    def _on_devices(self, devices: list[DiscoveredDevice]) -> None:
        self._devices = list(devices)
        self._clear_results()

        if not self._devices:
            self.stack.setCurrentIndex(1)
            self.empty_state.title.setText("附近没有发现设备")
            self.empty_state.subtitle.setText(
                "请确认手表的「心率广播」已开启且未被手机占用，\n然后点击「重新扫描」。"
            )
            self.scan_status.setText("扫描完成")
            return

        heart_rate_devices = [item for item in self._devices if item.has_heart_rate_service]
        other_devices = [item for item in self._devices if not item.has_heart_rate_service]

        if heart_rate_devices:
            self.results_list.addWidget(
                self._group_caption(f"心率设备 · {len(heart_rate_devices)} 台", theme.MINT)
            )
            for device in heart_rate_devices:
                row = self._append_device_row(device)
                self._device_rows.append(row)
            self._select_row(self._device_rows[0])
        else:
            self.results_list.addWidget(self._group_caption("心率设备", theme.TEXT_MUTED))
            hint = label(
                "本次扫描没有发现广播心率的设备。请确认手表已开启「心率广播」，"
                "或展开下方普通蓝牙设备再试。",
                object_name="MutedLabel",
                wrap=True,
            )
            hint.setContentsMargins(4, 0, 6, 4)
            self.results_list.addWidget(hint)

        if other_devices:
            self.results_list.addSpacing(4)
            self.other_toggle = QPushButton(f"其它蓝牙设备 · {len(other_devices)} 台")
            self.other_toggle.setObjectName("DeviceGroupHeader")
            self.other_toggle.setCheckable(True)
            self.other_toggle.setChecked(False)
            self.other_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
            self.other_toggle.setIcon(svg_like_icon("chevron_right", theme.TEXT_MUTED, 13))
            self.other_toggle.setIconSize(QSize(13, 13))
            self.other_toggle.setFixedHeight(28)
            self.other_toggle.setToolTip("普通蓝牙设备默认收起，点击展开")
            self.other_toggle.toggled.connect(self._on_other_toggled)
            self.results_list.addWidget(self.other_toggle)
            for device in other_devices:
                row = self._append_device_row(device)
                row.setVisible(False)
                self._other_rows.append(row)
                self._device_rows.append(row)

        self.stack.setCurrentIndex(0)
        self._update_scan_summary()
        hr_count = len(heart_rate_devices)
        other_count = len(other_devices)
        if hr_count:
            self.scan_status.setToolTip(
                f"优先连接心率设备；另有 {other_count} 台普通蓝牙设备已收起"
            )
        else:
            self.scan_status.setToolTip("未发现心率设备，可展开普通蓝牙设备再试")

    def _group_caption(self, text: str, color: str) -> QWidget:
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(3, 8, 3, 2)
        row.setSpacing(6)
        dot = QLabel()
        dot.setFixedSize(5, 5)
        dot.setStyleSheet(f"background: {color}; border-radius: 2px;")
        row.addWidget(dot)
        caption = label(text, object_name="DeviceGroupCaption")
        row.addWidget(caption)
        row.addStretch(1)
        return holder

    def _append_device_row(self, device: DiscoveredDevice) -> _DeviceRow:
        row = _DeviceRow(device, self.results_host)
        row.clicked.connect(self._on_row_clicked)
        row.activated.connect(self._on_row_activated)
        self.results_list.addWidget(row)
        return row

    def _on_other_toggled(self, expanded: bool) -> None:
        self._other_expanded = expanded
        icon_name = "chevron_down" if expanded else "chevron_right"
        self.other_toggle.setIcon(svg_like_icon(icon_name, theme.TEXT_MUTED, 13))
        self.other_toggle.setToolTip(
            "点击收起普通蓝牙设备" if expanded else "普通蓝牙设备默认收起，点击展开"
        )
        for row in self._other_rows:
            row.setVisible(expanded)
        if not expanded and self._selected_row in self._other_rows:
            self._clear_selection()

    def _on_row_clicked(self, row: _DeviceRow) -> None:
        self._select_row(row)

    def _on_row_activated(self, row: _DeviceRow) -> None:
        self._select_row(row)
        self._connect_selected()

    def _select_row(self, row: _DeviceRow) -> None:
        if self._selected_row is not None and self._selected_row is not row:
            self._selected_row.set_selected(False)
        self._selected_row = row
        row.set_selected(True)
        self.connect_button.setEnabled(True)

    def _clear_selection(self) -> None:
        if self._selected_row is not None:
            self._selected_row.set_selected(False)
        self._selected_row = None
        self.connect_button.setEnabled(False)
        self.connect_button.setText("连接所选设备")

    def _update_scan_summary(self) -> None:
        heart_rate_count = sum(1 for item in self._devices if item.has_heart_rate_service)
        other_count = len(self._devices) - heart_rate_count
        if self._devices:
            self.scan_status.setText(
                f"发现 {heart_rate_count} 台心率设备 · {other_count} 台其它蓝牙设备"
            )
        else:
            self.scan_status.setText("扫描完成")

    # ------------------------------------------------------------------
    # 扫描状态
    # ------------------------------------------------------------------
    def _on_scan_state(self, scanning: bool) -> None:
        self.progress.setVisible(scanning)
        self.rescan_button.setEnabled(not scanning)
        if scanning:
            self.scan_status.setText("正在搜索附近的蓝牙设备…")
            self.empty_state.title.setText("正在扫描…")
            self.empty_state.subtitle.setText("约 7 秒内完成，请把手表靠近电脑")
            self.stack.setCurrentIndex(1)
        elif self._devices:
            self._update_scan_summary()

    def _on_scan_failed(self, message: str) -> None:
        self.progress.setVisible(False)
        self.rescan_button.setEnabled(True)
        self.error_label.setText(message)
        self.error_label.show()
        self.stack.setCurrentIndex(1)
        self.empty_state.title.setText("蓝牙扫描未完成")
        self.empty_state.subtitle.setText(
            "你可以按上方提示检查电脑蓝牙，\n或先用演示模式体验全部功能。"
        )
        self.scan_status.setText("扫描失败")

    def _connect_selected(self) -> None:
        if self._selected_row is None:
            return
        self.controller.connect_device(self._selected_row.device)
        self.accept()

    def _start_demo(self) -> None:
        self.controller.start_demo()
        self.accept()

    # ------------------------------------------------------------------
    # 无边框窗口拖动
    # ------------------------------------------------------------------
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < 82:
            handle = self.windowHandle()
            if handle is not None and handle.startSystemMove():
                return
            self._drag_origin = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_origin and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_origin)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_origin = None
        super().mouseReleaseEvent(event)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        parent = self.parentWidget()
        if parent and not self._drag_origin:
            center = parent.frameGeometry().center()
            self.move(center.x() - self.width() // 2, center.y() - self.height() // 2)
