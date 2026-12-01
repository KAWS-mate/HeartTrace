"""监控编排层测试（不启动真实蓝牙线程）。"""

from __future__ import annotations

from PySide6.QtTest import QSignalSpy

from hearttrace.domain import ConnectionState, HeartSample, now_local
from hearttrace.monitor import MonitorController


def test_demo_session_lifecycle(database, config, qtbot):
    controller = MonitorController(database, config, enable_bluetooth=False)
    state_spy = QSignalSpy(controller.state_changed)
    reading_spy = QSignalSpy(controller.reading)
    started_spy = QSignalSpy(controller.session_started)
    ended_spy = QSignalSpy(controller.session_ended)

    controller.start_demo()
    # 停掉实时生成器，改用确定样本驱动测试，避免等待 1 秒计时器。
    controller._simulator.stop()
    controller._simulator._running = False
    assert controller.state is ConnectionState.DEMO
    assert state_spy.count() >= 1

    sample = HeartSample(
        timestamp=now_local(),
        bpm=88,
        rr_intervals_ms=(680,),
        sensor_contact=True,
        source="demo",
    )
    controller._on_sample(sample)
    assert started_spy.count() == 1
    assert reading_spy.count() == 1
    session = controller.active_session
    assert session is not None
    assert session.source == "demo"
    assert session.device_name == "演示心率带"

    stored = database.get_session(session.id)
    assert stored is not None
    assert stored.sample_count == 1
    assert stored.avg_bpm == 88

    controller.stop_demo()
    assert controller.active_session is None
    assert ended_spy.count() == 1
    finished = ended_spy.at(0)[0]
    assert finished.ended_at is not None
    assert controller.state is ConnectionState.IDLE

    controller.shutdown()


def test_ble_disabled_scan_reports_failure(database, config):
    controller = MonitorController(database, config, enable_bluetooth=False)
    failures: list[str] = []
    controller.scan_failed.connect(failures.append)
    controller.request_scan()
    assert failures
    controller.shutdown()


def test_auto_connect_without_preferred_device(database, config):
    controller = MonitorController(database, config, enable_bluetooth=False)
    assert controller.auto_connect_if_configured() is False
    controller.shutdown()


def test_shutdown_is_idempotent(database, config):
    controller = MonitorController(database, config, enable_bluetooth=False)
    controller.start_demo()
    controller._simulator.stop()
    controller._simulator._running = False
    controller._on_sample(
        HeartSample(timestamp=now_local(), bpm=75, source="demo", sensor_contact=True)
    )
    controller.shutdown()
    controller.shutdown()
    assert controller.active_session is None
