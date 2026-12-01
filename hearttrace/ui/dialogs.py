"""设备扫描 / 选择对话框。"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..domain import DiscoveredDevice
from ..monitor import MonitorController
from . import theme
from .icons import svg_like_icon
from .widgets import EmptyState, label, primary_button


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


class _DeviceRow(QWidget):
    """设备列表里的一行内容（由 QListWidget 的 item widget 承载）。"""

    def __init__(self, device: DiscoveredDevice, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(11)

        icon = QLabel()
        icon.setFixedSize(34, 34)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setStyleSheet(f"background: {theme.SURFACE_SOFT}; border-radius: 9px;")
        icon.setPixmap(svg_like_icon("watch", theme.TEXT_SECONDARY, 19).pixmap(QSize(19, 19)))
        layout.addWidget(icon)

        text_box = QVBoxLayout()
        text_box.setSpacing(3)
        name = label(device.display_name, object_name="DeviceName")
        address = label(device.address, object_name="TinyMuted")
        text_box.addWidget(name)
        text_box.addWidget(address)
        layout.addLayout(text_box, 1)

        if device.has_heart_rate_service:
            badge = QLabel("心率广播")
            badge.setStyleSheet(
                f"color: {theme.MINT}; background: {theme.MINT_SOFT};"
                "border: 1px solid #22443A; border-radius: 5px;"
                "padding: 2px 6px; font-size: 9px; font-weight: 600;"
            )
        else:
            badge = QLabel("未广播心率")
            badge.setStyleSheet(
                f"color: {theme.TEXT_MUTED}; background: {theme.SURFACE_SOFT};"
                "border-radius: 5px; padding: 2px 6px; font-size: 9px;"
            )
        layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)

        rssi_text = "—" if device.rssi is None else f"{device.rssi} dBm"
        rssi = label(rssi_text, object_name="TinyMuted")
        rssi.setFixedWidth(60)
        rssi.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(rssi)


class DeviceDialog(QDialog):
    """扫描周边 BLE 设备，并选择其中一台连接。"""

    def __init__(self, controller: MonitorController, parent: QWidget | None = None):
        super().__init__(parent)
        self.controller = controller
        self._devices: list[DiscoveredDevice] = []
        self._drag_origin: QPoint | None = None

        self.setModal(True)
        self.setWindowTitle("连接心率设备")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.resize(560, 570)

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
        layout.setSpacing(13)

        # 标题栏
        header = QHBoxLayout()
        header.setSpacing(11)
        header.addWidget(_SignalDot())
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = label("连接心率设备", object_name="DialogTitle")
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        subtitle = label(
            "确保手表已开启心率广播，并与电脑保持在 2 米内",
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

        # 列表 / 空状态
        self.stack = QStackedWidget()
        self.stack.setMinimumHeight(300)
        self.device_list = QListWidget()
        self.device_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.device_list.setSpacing(2)
        self.device_list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.device_list.currentRowChanged.connect(self._on_selection_changed)
        self.device_list.itemDoubleClicked.connect(self._on_double_click)
        self.stack.addWidget(self.device_list)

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
    def start_scan(self) -> None:
        self._devices = []
        self.device_list.clear()
        self.stack.setCurrentIndex(1)
        self.empty_state.title.setText("正在扫描…")
        self.empty_state.subtitle.setText("约 7 秒内完成，请把手表靠近电脑")
        self.scan_status.setText("正在搜索附近的蓝牙设备…")
        self.error_label.hide()
        self.controller.request_scan()

    def _on_devices(self, devices: list[DiscoveredDevice]) -> None:
        self._devices = list(devices)
        self.device_list.clear()
        for device in self._devices:
            item = QListWidgetItem()
            item.setSizeHint(QSize(0, 70))
            item.setData(Qt.ItemDataRole.UserRole, device.address)
            self.device_list.addItem(item)
            self.device_list.setItemWidget(item, _DeviceRow(device))
        if self._devices:
            self.stack.setCurrentIndex(0)
            self.device_list.setCurrentRow(0)
            self.scan_status.setText(f"发现 {len(self._devices)} 台设备，选择后点击连接")
        else:
            self.stack.setCurrentIndex(1)
            self.empty_state.title.setText("附近没有发现设备")
            self.empty_state.subtitle.setText(
                "请确认手表的「心率广播」已开启且未被手机占用，\n然后点击「重新扫描」。"
            )
            self.scan_status.setText("扫描完成")

    def _on_scan_state(self, scanning: bool) -> None:
        self.progress.setVisible(scanning)
        self.rescan_button.setEnabled(not scanning)
        if scanning:
            self.scan_status.setText("正在搜索附近的蓝牙设备…")
            self.empty_state.title.setText("正在扫描…")
            self.empty_state.subtitle.setText("约 7 秒内完成，请把手表靠近电脑")
            self.stack.setCurrentIndex(1)
        else:
            if self._devices:
                self.scan_status.setText(f"发现 {len(self._devices)} 台设备，选择后点击连接")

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

    def _on_selection_changed(self, row: int) -> None:
        self.connect_button.setEnabled(0 <= row < len(self._devices))

    def _selected_device(self) -> DiscoveredDevice | None:
        row = self.device_list.currentRow()
        if 0 <= row < len(self._devices):
            return self._devices[row]
        return None

    def _connect_selected(self) -> None:
        device = self._selected_device()
        if device is None:
            return
        self.controller.connect_device(device)
        self.accept()

    def _on_double_click(self, _item: QListWidgetItem) -> None:
        self._connect_selected()

    def _start_demo(self) -> None:
        self.controller.start_demo()
        self.accept()

    # 无边框窗口的拖动（点击顶部区域）。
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
        if parent:
            center = parent.frameGeometry().center()
            self.move(center.x() - self.width() // 2, center.y() - self.height() // 2)
