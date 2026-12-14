"""主窗口：导航、页面编排、浮窗与系统托盘。"""

from __future__ import annotations

import logging
from datetime import date

from PySide6.QtCore import QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QCloseEvent, QDesktopServices, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME, APP_NAME_EN, __version__
from ..archive import ArchiveService
from ..config import ConfigStore
from ..domain import STATE_LABELS, ConnectionState, HeartSample, SessionRecord
from ..monitor import MonitorController
from ..paths import DataPaths
from ..storage import Database
from . import theme
from .archive_page import ArchivePage
from .dialogs import DeviceDialog
from .floating import FloatingWindow
from .history_page import HistoryPage
from .icons import app_icon, logo_pixmap, svg_like_icon
from .live_page import LivePage
from .settings_page import SettingsPage
from .widgets import StatusPill, Toast, icon_button, label

logger = logging.getLogger(__name__)

_WEEKDAYS = "一二三四五六日"


def _state_color(state: ConnectionState) -> str:
    if state is ConnectionState.CONNECTED:
        return theme.MINT
    if state in (
        ConnectionState.DEMO,
        ConnectionState.CONNECTING,
        ConnectionState.RECONNECTING,
    ):
        return theme.AMBER
    if state is ConnectionState.SCANNING:
        return theme.BLUE
    return theme.TEXT_MUTED


class MainWindow(QMainWindow):
    """应用主窗口与生命周期协调器。"""

    def __init__(
        self,
        controller: MonitorController,
        database: Database,
        config: ConfigStore,
        paths: DataPaths,
        *,
        enable_tray: bool = True,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.controller = controller
        self.database = database
        self.config = config
        self.paths = paths
        self.archive_service = ArchiveService(database, paths)
        self._quitting = False
        self._shutdown_done = False
        self._float_user_hidden = False
        self._last_state = ConnectionState.IDLE.value
        self._last_error_toast = ""
        self._last_sample: HeartSample | None = None
        self._device_dialog: DeviceDialog | None = None
        self.tray: QSystemTrayIcon | None = None
        self._tray_available = enable_tray and QSystemTrayIcon.isSystemTrayAvailable()
        self._error_toast_timer = QTimer(self)
        self._error_toast_timer.setSingleShot(True)
        self._error_toast_timer.setInterval(1200)
        self._theme_mode_applied = self.config.settings.theme_mode
        self._pending_system_theme: str | None = None
        self._rebuild_in_progress = False
        self._system_theme_timer = QTimer(self)
        self._system_theme_timer.setInterval(4000)
        self._system_theme_timer.timeout.connect(self._poll_system_theme)

        app = QApplication.instance()
        if app is not None:
            # app.main() 已经应用；直接实例化 MainWindow 的测试/脚本也能得到正确主题。
            theme.apply_theme(app, self.config.settings.theme_mode)
            app.aboutToQuit.connect(self.shutdown)

        self.setWindowTitle(f"{APP_NAME} · 心率广播工作站  v{__version__}")
        self.setWindowIcon(app_icon())
        self.setMinimumSize(1180, 640)
        self.resize(1360, 856)

        self._build_ui()
        self._create_float_window()
        self._create_tray()
        self._wire_controller_signals()
        self._wire_page_signals()
        self._switch_page(0, refresh=False)
        self._update_status(self.controller.state.value, self.controller.detail)
        self._update_theme_button()
        self._setup_theme_watching()

        QTimer.singleShot(1600, self._auto_connect_if_needed)

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        root_layout.addWidget(self._build_sidebar())

        main = QWidget()
        main_layout = QVBoxLayout(main)
        main_layout.setContentsMargins(28, 19, 28, 20)
        main_layout.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(14)
        titles = QVBoxLayout()
        titles.setSpacing(3)
        self.page_title = label("实时监测", object_name="PageTitle")
        self.page_subtitle = label("", object_name="PageSubtitle")
        titles.addWidget(self.page_title)
        titles.addWidget(self.page_subtitle)
        header.addLayout(titles, 1)

        self.header_status = StatusPill("未连接", theme.TEXT_MUTED)
        header.addWidget(self.header_status, 0, Qt.AlignmentFlag.AlignVCenter)
        self.theme_button = icon_button(
            "sun" if theme.is_dark() else "moon",
            "切换为浅色模式" if theme.is_dark() else "切换为深色模式",
            button_size=34,
        )
        self.theme_button.clicked.connect(self._toggle_theme)
        header.addWidget(self.theme_button, 0, Qt.AlignmentFlag.AlignVCenter)
        self.float_button = icon_button("float", "显示实时浮窗", button_size=34)
        self.float_button.clicked.connect(self._toggle_float)
        header.addWidget(self.float_button, 0, Qt.AlignmentFlag.AlignVCenter)
        main_layout.addLayout(header)
        main_layout.addSpacing(1)

        self.stack = QStackedWidget()
        self.live_page = LivePage(self.controller, self.config.settings)
        self.history_page = HistoryPage(
            self.controller, self.database, self.archive_service, self.paths
        )
        self.archive_page = ArchivePage(self.database, self.archive_service, self.paths)
        self.settings_page = SettingsPage(self.controller, self.config, self.paths)
        # 首屏和归档页在小屏幕/高缩放下允许纵向滚动，避免卡片被压扁。
        # 历史记录页和设置页内部已有自适应布局/滚动区。
        self.stack.addWidget(self._scrollable(self.live_page))
        self.stack.addWidget(self._scrollable(self.history_page))
        self.stack.addWidget(self._scrollable(self.archive_page))
        self.stack.addWidget(self.settings_page)
        main_layout.addWidget(self.stack, 1)
        root_layout.addWidget(main, 1)

        # 必须是根容器的子控件：主题重建时随旧界面一起销毁，避免旧 Toast
        # 以旧配色浮在新界面上（这是深色提示条在浅色界面上残留的原因）。
        self.toast = Toast(root)

    def _scrollable(self, page: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setWidget(page)
        page.setAutoFillBackground(False)
        scroll.viewport().setAutoFillBackground(False)
        return scroll

    def _build_sidebar(self) -> QWidget:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(224)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(17, 21, 17, 17)
        layout.setSpacing(5)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(logo_pixmap(39))
        logo.setFixedSize(39, 39)
        brand_row.addWidget(logo)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        brand_text.addWidget(label(APP_NAME, object_name="BrandName"))
        brand_text.addWidget(label(APP_NAME_EN.upper() + "  STUDIO", object_name="BrandSub"))
        brand_row.addLayout(brand_text)
        brand_row.addStretch(1)
        layout.addLayout(brand_row)
        layout.addSpacing(25)

        layout.addWidget(label("工作台", object_name="SectionCaption"))
        layout.addSpacing(4)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: list[QPushButton] = []
        nav_specs = (
            ("pulse", "实时监测"),
            ("history", "历史记录"),
            ("archive", "数据归档"),
            ("settings", "设置"),
        )
        for index, (icon_name, text) in enumerate(nav_specs):
            button = QPushButton(text)
            button.setObjectName("NavButton")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setIconSize(QSize(18, 18))
            button.setProperty("iconName", icon_name)
            button.setMinimumHeight(41)
            self.nav_group.addButton(button, index)
            self.nav_buttons.append(button)
            layout.addWidget(button)
        self.nav_group.idClicked.connect(self._switch_page)

        layout.addStretch(1)

        quick_tip = QFrame()
        quick_tip.setObjectName("PrivacyTip")
        # 使用统一的 soft 卡片样式，而不是设置无选择器的 stylesheet：
        # 后者会作用到子 QLabel，产生难看的“框中框”。
        quick_tip.setProperty("card", "soft")
        quick_layout = QVBoxLayout(quick_tip)
        quick_layout.setContentsMargins(12, 10, 12, 10)
        quick_layout.setSpacing(4)
        tip_header = QHBoxLayout()
        dot = QLabel()
        dot.setFixedSize(6, 6)
        dot.setStyleSheet(f"background: {theme.CORAL}; border-radius: 3px;")
        tip_header.addWidget(dot)
        tip_header.addWidget(label("隐私优先", color=theme.TEXT, size=10, weight=600))
        tip_header.addStretch(1)
        quick_layout.addLayout(tip_header)
        quick_layout.addWidget(
            label(
                "心率记录只保存在这台电脑\n不会上传到任何服务器。",
                color=theme.TEXT_SECONDARY,
                size=9,
            )
        )
        layout.addWidget(quick_tip)
        layout.addSpacing(8)

        footer = QFrame()
        footer.setObjectName("SidebarFooter")
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(11, 9, 11, 9)
        footer_layout.setSpacing(4)
        storage_row = QHBoxLayout()
        storage_row.setSpacing(6)
        storage_icon = QLabel()
        storage_icon.setPixmap(svg_like_icon("database", theme.MINT, 14).pixmap(14, 14))
        storage_row.addWidget(storage_icon)
        storage_row.addWidget(label("本地存储", color=theme.TEXT_SECONDARY, size=10, weight=600))
        storage_row.addStretch(1)
        storage_row.addWidget(label("自动保存", color=theme.MINT, size=8))
        footer_layout.addLayout(storage_row)
        open_button = QPushButton("打开数据目录")
        open_button.setObjectName("FooterButton")
        open_button.setCursor(Qt.CursorShape.PointingHandCursor)
        open_button.clicked.connect(self._open_data_dir)
        footer_layout.addWidget(open_button)
        layout.addWidget(footer)
        layout.addSpacing(6)
        version = label(f"v{__version__}  ·  标准 BLE 心率", object_name="TinyMuted")
        version.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(version)
        return sidebar

    def _create_float_window(self) -> None:
        self.float_window = FloatingWindow(self.config.settings)
        self.float_window.update_state(self.controller.state.value, self.controller.detail)
        if self._last_sample is not None:
            self.float_window.update_reading(self._last_sample, self.config.settings.max_heart_rate)
        self.float_window.hide_requested.connect(self._on_float_hidden_by_user)
        self.float_window.show_main_requested.connect(self._restore_from_float)
        self.float_window.quit_requested.connect(self.quit_application)
        self.float_window.position_changed.connect(self._save_float_geometry)
        self.float_window.size_changed.connect(self._save_float_geometry)
        self._update_float_button()

    def _create_tray(self) -> None:
        self.tray: QSystemTrayIcon | None = None
        if not self._tray_available:
            return
        tray = QSystemTrayIcon(app_icon(), self)
        tray.setToolTip(f"{APP_NAME} · 心率监测")
        menu = QMenu()
        self.tray_show_action = QAction("打开主界面", self)
        self.tray_show_action.triggered.connect(self.show_main_window)
        menu.addAction(self.tray_show_action)
        self.tray_float_action = QAction("显示实时浮窗", self)
        self.tray_float_action.triggered.connect(self._toggle_float)
        menu.addAction(self.tray_float_action)
        self.tray_status_action = QAction("未连接", self)
        self.tray_status_action.setEnabled(False)
        menu.addAction(self.tray_status_action)
        menu.addSeparator()
        quit_action = QAction("退出心迹", self)
        quit_action.triggered.connect(self.quit_application)
        menu.addAction(quit_action)
        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.show()
        self.tray = tray

    def _wire_controller_signals(self) -> None:
        """控制器信号只连接一次，主题重建不会重复订阅。"""

        self.controller.reading.connect(self._on_reading)
        self.controller.state_changed.connect(self._update_status)
        self.controller.session_started.connect(self._on_session_started)
        self.controller.session_ended.connect(self._on_session_ended)
        self.controller.error.connect(self._on_error)

    def _wire_page_signals(self) -> None:
        """连接当前页面实例；主题重建后必须重新调用。"""

        self.live_page.request_device_dialog.connect(self.open_device_dialog)
        self.live_page.request_history.connect(self._open_history)
        self.live_page.status_message.connect(self.toast.show_message)
        self.history_page.status_message.connect(self.toast.show_message)
        self.archive_page.status_message.connect(self.toast.show_message)
        self.settings_page.status_message.connect(self.toast.show_message)
        self.settings_page.settings_saved.connect(self._on_settings_saved)

    # ------------------------------------------------------------------
    # 页面导航
    # ------------------------------------------------------------------
    def _switch_page(self, index: int, refresh: bool = True) -> None:
        index = max(0, min(3, int(index)))
        self.stack.setCurrentIndex(index)
        button = self.nav_buttons[index]
        button.setChecked(True)
        self._refresh_nav_icons()
        today = date.today()
        date_text = f"{today.month} 月 {today.day} 日 · 周{_WEEKDAYS[today.weekday()]}"
        titles = (
            ("实时监测", f"{date_text} · 让每一次心跳，都有迹可循。"),
            ("历史记录", "回看心率轨迹，原始数据只保存在这台电脑上。"),
            ("数据归档", "整理可长期保存的副本，自带校验清单与恢复说明。"),
            ("设置", "连接、浮窗、区间与本地数据的偏好设置。"),
        )
        title, subtitle = titles[index]
        self.page_title.setText(title)
        self.page_subtitle.setText(subtitle)
        if not refresh:
            return
        if index == 0:
            self.live_page.refresh_all()
        elif index == 1:
            self.history_page.on_shown()
        elif index == 2:
            self.archive_page.on_shown()
        elif index == 3:
            self.settings_page.on_shown()

    def _refresh_nav_icons(self) -> None:
        for button in self.nav_buttons:
            icon_name = str(button.property("iconName"))
            color = theme.CORAL if button.isChecked() else theme.TEXT_SECONDARY
            button.setIcon(svg_like_icon(icon_name, color, 18))

    def _open_history(self, session_id: str) -> None:
        self._switch_page(1, refresh=False)
        if session_id:
            self.history_page.focus_session(session_id)
        else:
            self.history_page.on_shown()

    # ------------------------------------------------------------------
    # 设备 / 状态
    # ------------------------------------------------------------------
    def _auto_connect_if_needed(self) -> None:
        if self.controller.state not in (
            ConnectionState.IDLE,
            ConnectionState.DISCONNECTED,
        ):
            return
        if self.controller.auto_connect_if_configured():
            logger.info("正在自动连接上次设备")

    def open_device_dialog(self) -> None:
        if self._device_dialog is not None:
            return
        dialog = DeviceDialog(self.controller, self)
        self._device_dialog = dialog
        try:
            dialog.exec()
        finally:
            self._device_dialog = None
            dialog.deleteLater()
            if self._pending_system_theme is not None:
                self._pending_system_theme = None
                QTimer.singleShot(0, self._poll_system_theme)

    def _on_reading(self, sample: HeartSample) -> None:
        self._last_sample = sample
        self.float_window.update_reading(sample, self.config.settings.max_heart_rate)
        state = self.controller.state
        if (
            state in (ConnectionState.CONNECTED, ConnectionState.DEMO)
            and self.config.settings.floating_auto_show
            and not self._float_user_hidden
            and not self.float_window.isVisible()
            and not self._rebuild_in_progress
        ):
            self._show_float()
        if self.tray is not None:
            self.tray.setToolTip(f"{APP_NAME} · {sample.bpm} BPM · {self.controller.state_label()}")

    def _update_status(self, state_value: str, detail: str) -> None:
        previous = self._last_state
        self._last_state = state_value
        try:
            state = ConnectionState(state_value)
        except ValueError:
            state = ConnectionState.IDLE
        color = _state_color(state)
        self.header_status.set_status(STATE_LABELS.get(state.value, "未连接"), color)

        # 从空闲进入新一轮连接时，允许浮窗再次自动出现。
        if state in (ConnectionState.CONNECTING, ConnectionState.DEMO) and previous in (
            ConnectionState.IDLE.value,
            ConnectionState.DISCONNECTED.value,
        ):
            self._float_user_hidden = False

        self.float_window.update_state(state.value, detail)
        if state in (ConnectionState.CONNECTED, ConnectionState.DEMO):
            if (
                self.config.settings.floating_auto_show
                and not self._float_user_hidden
                and not self._rebuild_in_progress
            ):
                self._show_float()
        elif state in (ConnectionState.IDLE, ConnectionState.DISCONNECTED):
            if self.float_window.isVisible():
                self.float_window.hide()
            self._update_float_button()
        if self.tray is not None:
            self.tray_status_action.setText(f"状态：{STATE_LABELS.get(state.value, '未连接')}")
            if state not in (ConnectionState.CONNECTED, ConnectionState.DEMO):
                self.tray.setToolTip(f"{APP_NAME} · {STATE_LABELS.get(state.value)}")

    def _on_session_started(self, session: SessionRecord) -> None:
        self.float_window.reset_for_session()
        self.float_window.update_state(self.controller.state.value, self.controller.detail)
        if (
            self.config.settings.floating_auto_show
            and not self._float_user_hidden
            and self.controller.state in (ConnectionState.CONNECTED, ConnectionState.DEMO)
        ):
            self._show_float()
        logger.debug("会话开始: %s", session.id[:8])

    def _on_session_ended(self, session: SessionRecord) -> None:
        if self._quitting:
            return
        if session.sample_count:
            avg = f"{session.avg_bpm:.0f} BPM" if session.avg_bpm is not None else "--"
            self.toast.show_message(f"本次监测已保存 · {session.sample_count} 个样本 · 平均 {avg}")

    def _on_error(self, message: str) -> None:
        self._show_error_toast(message)

    def _show_error_toast(self, message: str) -> None:
        if self._quitting:
            return
        # 设备连接失败的状态与 error 信号可能同时到达，短暂防抖。
        if message == self._last_error_toast and self._error_toast_timer.isActive():
            return
        self._last_error_toast = message
        self.toast.show_message(message, duration=3800)
        self._error_toast_timer.start()

    # ------------------------------------------------------------------
    # 浮窗
    # ------------------------------------------------------------------
    def _show_float(self) -> None:
        self.float_window.show()
        self.float_window.raise_()
        self._update_float_button()

    def _toggle_float(self) -> None:
        if self.float_window.isVisible():
            self.float_window.hide()
            self._float_user_hidden = True
        else:
            self._float_user_hidden = False
            self._show_float()
        self._update_float_button()

    def _on_float_hidden_by_user(self) -> None:
        self._float_user_hidden = True
        self._update_float_button()

    def _save_float_geometry(self, *_args: object) -> None:
        self.config.settings.floating_position = [
            int(self.float_window.pos().x()),
            int(self.float_window.pos().y()),
        ]
        self.config.settings.floating_size = [
            int(self.float_window.width()),
            int(self.float_window.height()),
        ]
        try:
            self.config.save()
        except OSError:
            logger.warning("无法保存浮窗位置或大小")

    def _update_float_button(self) -> None:
        visible = self.float_window.isVisible() if hasattr(self, "float_window") else False
        color = theme.CORAL if visible else theme.TEXT_SECONDARY
        self.float_button.setIcon(svg_like_icon("float", color, 18))
        tooltip = "隐藏实时浮窗" if visible else "显示实时浮窗"
        self.float_button.setToolTip(tooltip)
        action = getattr(self, "tray_float_action", None)
        if self.tray is not None and action is not None:
            action.setText("隐藏实时浮窗" if visible else "显示实时浮窗")

    def _restore_from_float(self) -> None:
        self.show_main_window()

    # ------------------------------------------------------------------
    # 托盘 / 生命周期
    # ------------------------------------------------------------------
    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_main_window()

    def show_main_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self._switch_page(self.stack.currentIndex(), refresh=True)

    def _open_data_dir(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.paths.root)))

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if self._quitting:
            event.accept()
            return
        if self.config.settings.close_to_tray and self.tray is not None:
            event.ignore()
            self.hide()
            if not self.config.settings.tray_hint_shown and self.tray.isVisible():
                self.tray.showMessage(
                    f"{APP_NAME}仍在后台运行",
                    "心率监测与本地记录不会中断。可从托盘菜单彻底退出。",
                    QSystemTrayIcon.MessageIcon.Information,
                    4200,
                )
                self.config.settings.tray_hint_shown = True
                try:
                    self.config.save()
                except OSError:
                    pass
            return
        event.ignore()
        self.quit_application()

    def quit_application(self) -> None:
        """用户主动退出：先收尾数据，再结束 Qt 事件循环。"""

        if self._quitting:
            return
        self._quitting = True
        self._save_float_geometry()
        self.float_window.hide()
        self.float_window.close()
        if self.tray is not None:
            self.tray.hide()
            self.tray.deleteLater()
            self.tray = None
        self.shutdown()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def shutdown(self) -> None:
        """幂等清理；供退出按钮与 aboutToQuit 兜底调用。"""

        if self._shutdown_done:
            return
        self._shutdown_done = True
        if hasattr(self, "_system_theme_timer"):
            self._system_theme_timer.stop()
        try:
            self.controller.shutdown()
        except Exception:  # noqa: BLE001
            logger.exception("关闭监控服务时出错")
        try:
            self.database.close()
        except Exception:  # noqa: BLE001
            logger.exception("关闭数据库时出错")

    # ------------------------------------------------------------------
    # 主题
    # ------------------------------------------------------------------
    def _setup_theme_watching(self) -> None:
        """监听 Windows 应用主题变化；轮询作为 Qt 信号的兜底。"""

        app = QApplication.instance()
        if app is not None:
            try:
                app.styleHints().colorSchemeChanged.connect(self._on_system_color_scheme_changed)
            except Exception:  # noqa: BLE001 - 老版本 Qt 没有该信号
                pass
        self._sync_theme_polling()

    def _sync_theme_polling(self) -> None:
        if (
            self.config.settings.theme_mode == "system"
            and not self._quitting
            and not self._system_theme_timer.isActive()
        ):
            self._system_theme_timer.start()
        elif self.config.settings.theme_mode != "system":
            self._system_theme_timer.stop()

    def _on_system_color_scheme_changed(self, *_args: object) -> None:
        if self.config.settings.theme_mode == "system":
            QTimer.singleShot(120, self._poll_system_theme)

    def _poll_system_theme(self) -> None:
        if self._quitting or self.config.settings.theme_mode != "system":
            return
        detected = theme.detect_system_theme()
        if detected == theme.current_theme():
            return
        if self._device_dialog is not None or QApplication.activeModalWidget() is not None:
            self._pending_system_theme = detected
            return
        self._apply_system_theme(detected)

    def _apply_system_theme(self, detected: str) -> None:
        app = QApplication.instance()
        if app is None:
            return
        theme.configure("system", system_theme=detected)
        theme.apply_theme(app)
        self._rebuild_ui_for_theme()
        self._update_theme_button()
        if self.isVisible() and not self.isMinimized():
            target = "浅色" if theme.current_theme() == "light" else "深色"
            self.toast.show_message(f"已跟随系统切换为{target}主题")

    def _toggle_theme(self) -> None:
        target = "light" if theme.is_dark() else "dark"
        old_mode = self.config.settings.theme_mode
        self.config.settings.theme_mode = target
        try:
            self.config.save()
        except OSError as exc:
            self.config.settings.theme_mode = old_mode
            self._show_error_toast(f"主题设置保存失败：{exc}")
            return
        if theme.resolve_mode(target) != theme.current_theme():
            self._apply_theme_change(target, show_toast=True)
            return
        app = QApplication.instance()
        if app is not None:
            theme.apply_theme(app, target)
        self._theme_mode_applied = target
        self._update_theme_button()
        self._sync_theme_polling()
        label = "浅色" if target == "light" else "深色"
        self.toast.show_message(f"已切换为{label}主题")

    def _apply_theme_change(self, mode: str, *, show_toast: bool) -> None:
        """应用配置中的主题并重建中央界面。"""

        app = QApplication.instance()
        if app is None:
            return
        theme.apply_theme(app, mode)
        self._theme_mode_applied = mode
        self._rebuild_ui_for_theme()
        self._update_theme_button()
        self._sync_theme_polling()
        if show_toast:
            if mode == "system":
                current = "浅色" if theme.current_theme() == "light" else "深色"
                self.toast.show_message(f"已跟随系统主题（当前{current}）")
            else:
                current = "浅色" if mode == "light" else "深色"
                self.toast.show_message(f"已切换为{current}主题")

    def _update_theme_button(self) -> None:
        if not hasattr(self, "theme_button"):
            return
        if theme.is_dark():
            icon_name, hint = "sun", "浅色"
        else:
            icon_name, hint = "moon", "深色"
        self.theme_button.setIcon(svg_like_icon(icon_name, theme.TEXT_SECONDARY, 18))
        suffix = "（当前跟随系统）" if theme.current_mode() == "system" else ""
        self.theme_button.setToolTip(f"切换为{hint}模式{suffix}")

    def _rebuild_ui_for_theme(self) -> None:
        """主题变化时重建中央控件，确保 QSS 与所有内联/自绘颜色一致。"""

        if self._rebuild_in_progress:
            return
        self._rebuild_in_progress = True
        current_page = self.stack.currentIndex() if hasattr(self, "stack") else 0
        was_float_visible = (
            self.float_window.isVisible() if hasattr(self, "float_window") else False
        )
        old_float = getattr(self, "float_window", None)
        if old_float is not None:
            old_float.hide()
            old_float.close()
            old_float.deleteLater()
        old_central = self.takeCentralWidget()
        if old_central is not None:
            old_central.hide()

        # 旧页面的 Python 对象可能比 C++ QWidget 活得更久（尤其被 signal 闭包持有）。
        # 先断开控制器信号，防止已删除的 QListWidget 在会话结束时被旧 slot 访问。
        self._disconnect_controller_signals()
        try:
            self._build_ui()
            self._create_float_window()
            self._wire_controller_signals()
            self._wire_page_signals()
            self._switch_page(current_page, refresh=False)
            if self._last_sample is not None:
                self.live_page._on_reading(self._last_sample)
            self._update_status(self.controller.state.value, self.controller.detail)
            if was_float_visible and not self._float_user_hidden:
                self._show_float()
            self._update_float_button()
            self._update_theme_button()
        finally:
            if old_central is not None:
                old_central.deleteLater()
            self._rebuild_in_progress = False
        QTimer.singleShot(0, lambda: theme.apply_native_titlebar(self))

    def _disconnect_controller_signals(self) -> None:
        """主题重建前断开所有控制器订阅，随后由新页面和主窗重新连接。"""

        for signal in (
            self.controller.reading,
            self.controller.state_changed,
            self.controller.session_started,
            self.controller.session_ended,
            self.controller.error,
        ):
            try:
                signal.disconnect()
            except RuntimeError:
                # 尚未连接或仅剩的无参断开不再需要处理。
                pass

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802
        super().showEvent(event)
        QTimer.singleShot(0, lambda: theme.apply_native_titlebar(self))

    # ------------------------------------------------------------------
    # 设置
    # ------------------------------------------------------------------
    def _on_settings_saved(self) -> None:
        requested = self.config.settings.theme_mode
        target = theme.resolve_mode(requested)
        if target != theme.current_theme():
            self._apply_theme_change(requested, show_toast=True)
            self.controller.apply_settings()
            return
        if requested != theme.current_mode():
            app = QApplication.instance()
            if app is not None:
                theme.apply_theme(app, requested)
            self._theme_mode_applied = requested
            self._update_theme_button()
            self._sync_theme_polling()
        self.live_page.apply_settings(self.config.settings)
        self.float_window.settings = self.config.settings
        self.float_window.set_always_on_top(self.config.settings.floating_always_on_top)
        if (
            self.config.settings.floating_auto_show
            and not self._float_user_hidden
            and self.controller.state in (ConnectionState.CONNECTED, ConnectionState.DEMO)
        ):
            self._show_float()
        self._update_float_button()
