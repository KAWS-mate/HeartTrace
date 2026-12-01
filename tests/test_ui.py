"""界面冒烟测试：验证窗口、导航、浮窗和扫描对话框不崩溃。"""

from __future__ import annotations

from hearttrace.domain import ConnectionState, HeartSample, now_local
from hearttrace.monitor import MonitorController
from hearttrace.ui.dialogs import DeviceDialog
from hearttrace.ui.main_window import MainWindow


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
