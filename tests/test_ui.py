"""界面冒烟测试：验证窗口、导航、浮窗和扫描对话框不崩溃。"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QSize, Qt

from hearttrace.config import FLOATING_DEFAULT_SIZE, FLOATING_MIN_SIZE, AppSettings
from hearttrace.domain import (
    ConnectionState,
    DiscoveredDevice,
    HeartSample,
    now_local,
)
from hearttrace.monitor import MonitorController
from hearttrace.ui import theme
from hearttrace.ui.dialogs import DeviceDialog
from hearttrace.ui.floating import FloatingWindow
from hearttrace.ui.main_window import MainWindow
from hearttrace.ui.widgets import NumberStepper


def test_main_window_navigation_and_demo_float(database, config, paths, qtbot):
    controller = MonitorController(database, config, enable_bluetooth=False)
    window = MainWindow(
        controller,
        database,
        config,
        paths,
        enable_tray=False,
    )
    qtbot.addWidget(window)
    window.show()
    qtbot.wait(150)

    assert window.stack.count() == 4
    window._switch_page(1)
    assert window.stack.currentIndex() == 1
    window._switch_page(2)
    assert window.stack.currentIndex() == 2
    window._switch_page(3)
    assert window.stack.currentIndex() == 3
    window._switch_page(0)

    controller.start_demo()
    controller._simulator.stop()
    controller._simulator._running = False
    sample = HeartSample(timestamp=now_local(), bpm=101, sensor_contact=True, source="demo")
    controller._on_sample(sample)
    qtbot.wait(120)
    assert controller.state is ConnectionState.DEMO
    assert window.float_window.isVisible()
    assert window.float_window.bpm_label.text() == "101"
    window.float_window.resize(320, 180)
    window.float_window.size_changed.emit(window.float_window.size())
    assert config.settings.floating_size == [320, 180]

    window.float_window.hide()
    window._float_user_hidden = True
    window.shutdown()
    window._quitting = True
    window.float_window.close()
    window.close()


def test_device_dialog_handles_bluetooth_unavailable(database, config, qtbot):
    controller = MonitorController(database, config, enable_bluetooth=False)
    dialog = DeviceDialog(controller, None)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.wait(260)
    assert dialog.error_label.isVisible()
    assert dialog.progress.isVisible() is False
    dialog.close()
    controller.shutdown()


def test_device_dialog_groups_and_collapses_other_devices(database, config, qtbot):
    controller = MonitorController(database, config, enable_bluetooth=False)
    controller.request_scan = lambda: None  # 类型：忽略自动扫描
    dialog = DeviceDialog(controller, None)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.wait(30)
    dialog._on_devices(
        [
            DiscoveredDevice(
                "AA:BB:CC:DD:EE:FF",
                "Xiaomi Watch S4 A076",
                -54,
                True,
                ("0000180d-0000-1000-8000-00805f9b34fb",),
            ),
            DiscoveredDevice("AA:BB:CC:DD:EE:02", "LAPTOP-DEMO-01", -71, False),
            DiscoveredDevice("AA:BB:CC:DD:EE:04", "Demo Sensor", -75, False),
        ]
    )
    qtbot.wait(30)
    assert len(dialog._device_rows) == 3
    assert len(dialog._other_rows) == 2
    assert dialog._selected_row is not None
    assert dialog._selected_row.device.display_name == "Xiaomi Watch S4 A076"
    assert dialog.connect_button.isEnabled()
    assert not dialog._other_rows[0].isVisible()
    assert "其它蓝牙设备" in dialog.other_toggle.text()

    dialog.other_toggle.setChecked(True)
    qtbot.wait(30)
    assert dialog._other_rows[0].isVisible()
    assert dialog._other_rows[1].isVisible()
    dialog.close()
    controller.shutdown()


def test_theme_switch_rebuilds_ui_and_persists(database, config, paths, qtbot):
    config.settings.theme_mode = "dark"
    controller = MonitorController(database, config, enable_bluetooth=False)
    window = MainWindow(controller, database, config, paths, enable_tray=False)
    qtbot.addWidget(window)
    window.show()
    qtbot.wait(150)
    assert theme.current_theme() == "dark"

    window._switch_page(3)
    window.settings_page.theme_mode_control.set_current("light")
    window.settings_page._save()
    qtbot.wait(300)

    assert config.settings.theme_mode == "light"
    assert theme.current_theme() == "light"
    assert window.stack.count() == 4
    assert window.settings_page.theme_mode_control.current_value() == "light"
    assert window.toast.parentWidget() is window.centralWidget()
    assert "深色" in window.theme_button.toolTip()

    window.shutdown()
    window._quitting = True
    window.float_window.close()
    window.close()


def test_number_stepper_is_clear_and_stepwise(qtbot):
    stepper = NumberStepper(100, 230, 190, " BPM")
    qtbot.addWidget(stepper)
    stepper.show()
    assert stepper.value() == 190
    assert stepper.plus_button.isEnabled()
    assert stepper.minus_button.isEnabled()

    values: list[int] = []
    stepper.valueChanged.connect(values.append)
    qtbot.mouseClick(stepper.plus_button, Qt.MouseButton.LeftButton)
    assert stepper.value() == 191
    qtbot.mouseClick(stepper.minus_button, Qt.MouseButton.LeftButton)
    assert stepper.value() == 190
    assert values[-2:] == [191, 190]

    stepper.setValue(230)
    assert not stepper.plus_button.isEnabled()
    assert stepper.minus_button.isEnabled()
    stepper.setValue(100)
    assert stepper.plus_button.isEnabled()
    assert not stepper.minus_button.isEnabled()


def test_floating_window_restores_size_and_scales(qtbot):
    settings = AppSettings(floating_size=[320, 180])
    window = FloatingWindow(settings)
    qtbot.addWidget(window)
    window.show()
    qtbot.wait(60)

    assert window.size() == QSize(320, 180)
    assert window.minimumSize() == QSize(*FLOATING_MIN_SIZE)
    assert window._edges_at(QPoint(300, 160)) == (False, False, True, True)
    assert window._edges_at(QPoint(160, 90)) is None
    small_heart = window.heart.width()

    window.resize(480, 260)
    qtbot.wait(30)
    assert window.heart.width() > small_heart
    assert window._scale > 1.5

    window.reset_size()
    qtbot.wait(30)
    assert window.size() == QSize(*FLOATING_DEFAULT_SIZE)
    window.close()


def test_system_theme_follow_rebuilds_window(database, config, paths, qtbot, monkeypatch):
    config.settings.theme_mode = "dark"
    controller = MonitorController(database, config, enable_bluetooth=False)
    window = MainWindow(controller, database, config, paths, enable_tray=False)
    qtbot.addWidget(window)
    window.show()
    qtbot.wait(120)
    assert theme.current_theme() == "dark"

    config.settings.theme_mode = "system"
    monkeypatch.setattr(theme, "detect_system_theme", lambda: "light")
    window._poll_system_theme()
    qtbot.wait(250)
    assert theme.current_theme() == "light"
    assert window.stack.count() == 4

    window.shutdown()
    window._quitting = True
    window.float_window.close()
    window.close()
