"""监控编排层：把 BLE/演示数据源、会话和数据库串起来。

职责边界：
- ``BleWorker`` 只负责蓝牙通信，不知道数据库的存在；
- ``Simulator`` 只按秒产生演示样本；
- ``MonitorController`` 决定何时开启/结束会话、写入数据库，并向 UI 广播事件。

这样替换数据源（未来的文件回放、其他协议）不需要修改存储或界面。
"""

from __future__ import annotations

import logging

from PySide6.QtCore import QObject, Signal

from .ble_worker import BleWorker
from .config import ConfigStore
from .domain import (
    STATE_LABELS,
    ConnectionState,
    DiscoveredDevice,
    HeartSample,
    SessionRecord,
)
from .simulator import Simulator
from .storage import Database

logger = logging.getLogger(__name__)


class MonitorController(QObject):
    """应用的核心控制器（无 UI 依赖，可单独测试）。"""

    state_changed = Signal(str, str)  # state, detail
    reading = Signal(object)  # HeartSample
    session_started = Signal(object)  # SessionRecord
    session_ended = Signal(object)  # SessionRecord

    devices_found = Signal(list)
    scan_state_changed = Signal(bool)
    scan_failed = Signal(str)
    error = Signal(str)

    def __init__(
        self,
        database: Database,
        config: ConfigStore,
        parent: QObject | None = None,
        *,
        enable_bluetooth: bool = True,
    ):
        super().__init__(parent)
        self.database = database
        self.config = config
        self._active_session: SessionRecord | None = None
        self._state = ConnectionState.IDLE
        self._detail = "等待连接心率设备"
        self._source: str | None = None
        self._device_name = ""
        self._device_address = ""
        self._worker_started = False
        self._shut_down = False

        self._simulator = Simulator(self)
        self._simulator.sample_ready.connect(self._on_sample)

        # 某些无蓝牙环境的测试允许关闭真实 BLE 线程。
        self._ble: BleWorker | None = BleWorker(self) if enable_bluetooth else None
        if self._ble is not None:
            self._wire_ble()

    # ------------------------------------------------------------------
    # 属性
    # ------------------------------------------------------------------
    @property
    def active_session(self) -> SessionRecord | None:
        return self._active_session

    @property
    def state(self) -> ConnectionState:
        return self._state

    @property
    def detail(self) -> str:
        return self._detail

    @property
    def device_name(self) -> str:
        return self._device_name

    @property
    def source(self) -> str | None:
        return self._source

    @property
    def is_demo(self) -> bool:
        return self._state is ConnectionState.DEMO

    @property
    def preferred_address(self) -> str:
        return self.config.settings.preferred_device_address

    @property
    def preferred_name(self) -> str:
        return self.config.settings.preferred_device_name

    def state_label(self) -> str:
        return STATE_LABELS.get(self._state.value, "未连接")

    # ------------------------------------------------------------------
    # 生命周期
    # ------------------------------------------------------------------
    def start_worker(self) -> None:
        """延迟启动 BLE 线程。应用启动/首次扫描时调用。"""

        if self._worker_started or self._ble is None or self._shut_down:
            return
        self._worker_started = True
        self._ble.auto_reconnect = self.config.settings.auto_reconnect
        self._ble.start()

    def auto_connect_if_configured(self) -> bool:
        """启动时尝试连接上次使用的设备；失败只更新状态，不弹窗。"""

        if not self.config.settings.auto_reconnect:
            return False
        address = self.config.settings.preferred_device_address
        if not address:
            return False
        self.connect_device(
            DiscoveredDevice(
                address=address,
                name=self.config.settings.preferred_device_name or "上次使用的心率设备",
                rssi=None,
                has_heart_rate_service=True,
            )
        )
        return True

    def shutdown(self) -> None:
        """停止所有数据源、收尾会话并关闭蓝牙线程。"""

        if self._shut_down:
            return
        self._shut_down = True
        self._simulator.stop()
        self._end_active_session()
        if self._ble is not None:
            if self._worker_started:
                self._ble.request_disconnect()
            self._ble.stop_worker()
        self._set_state(ConnectionState.IDLE, "已退出")
        logger.info("监控控制器已关闭")

    # ------------------------------------------------------------------
    # 数据源操作
    # ------------------------------------------------------------------
    def request_scan(self) -> None:
        if self._ble is None or self._shut_down:
            self.scan_failed.emit("当前环境不支持蓝牙扫描。")
            return
        self.start_worker()
        self.scan_state_changed.emit(True)
        self._ble.request_scan()

    def connect_device(self, device: DiscoveredDevice) -> None:
        """连接指定设备。连接动作本身不会创建会话，首条数据到达才创建。"""

        if self._ble is None or self._shut_down:
            self.error.emit("当前环境不支持蓝牙连接。")
            return
        self.start_worker()
        self._simulator.stop()
        self._end_active_session()
        self._source = "ble"
        self._device_name = device.display_name
        self._device_address = device.address
        self._remember_device(device.display_name, device.address)
        self._set_state(ConnectionState.CONNECTING, f"正在连接 {device.display_name}")
        self._ble.request_connect(device.address, device.display_name)

    def disconnect(self) -> None:
        if self._state is ConnectionState.DEMO:
            self.stop_demo()
            return
        if self._ble is not None:
            self._ble.request_disconnect()
        # 状态最终由 worker 的 IDLE/DISCONNECTED 回传，界面无需抢跑。

    def forget_preferred_device(self) -> None:
        self.config.settings.preferred_device_address = ""
        self.config.settings.preferred_device_name = ""
        try:
            self.config.save()
        except OSError:
            logger.exception("清除首选设备后保存配置失败")

    def apply_settings(self) -> None:
        """把最新用户设置同步给蓝牙线程（不负责写文件）。"""

        if self._ble is not None:
            self._ble.set_auto_reconnect(self.config.settings.auto_reconnect)

    def start_demo(self) -> None:
        """进入演示模式，会先停止真实蓝牙连接。"""

        if self._state is ConnectionState.DEMO:
            return
        if self._ble is not None:
            self._ble.request_disconnect()
        self._end_active_session()
        self._source = "demo"
        self._device_name = "演示心率带"
        self._device_address = "DEMO"
        self._simulator.start()
        self._set_state(ConnectionState.DEMO, "正在生成演示心率数据")

    def stop_demo(self) -> None:
        # 即便模拟器的定时器已因异常停止，只要仍处于演示来源，也应完整收尾。
        if self._state is not ConnectionState.DEMO and self._source != "demo":
            return
        self._simulator.stop()
        self._end_active_session()
        self._source = None
        self._device_name = ""
        self._device_address = ""
        self._set_state(ConnectionState.IDLE, "演示已停止")

    # ------------------------------------------------------------------
    # BLE 信号处理
    # ------------------------------------------------------------------
    def _wire_ble(self) -> None:
        worker = self._ble
        assert worker is not None
        worker.devices_found.connect(self._on_devices_found)
        worker.scan_failed.connect(self._on_scan_failed)
        worker.scan_finished.connect(lambda: self.scan_state_changed.emit(False))
        worker.connection_state.connect(self._on_ble_state)
        worker.connected.connect(self._on_ble_connected)
        worker.connection_lost.connect(self._on_ble_connection_lost)
        worker.measurement.connect(self._on_sample)
        worker.warning.connect(self._on_warning)
        worker.error.connect(self._on_ble_error)

    def _on_devices_found(self, devices: list[DiscoveredDevice]) -> None:
        self.devices_found.emit(devices)

    def _on_scan_failed(self, message: str) -> None:
        # 扫描结束状态由 worker.scan_finished 统一发出，这里只传递错误。
        self.scan_failed.emit(message)

    def _on_ble_state(self, state_value: str, detail: str) -> None:
        # 演示模式下忽略迟到的 BLE 断开状态，避免把演示界面覆盖成未连接。
        if self._source == "demo" and state_value != ConnectionState.CONNECTED.value:
            return
        try:
            state = ConnectionState(state_value)
        except ValueError:
            state = ConnectionState.IDLE
        self._set_state(state, detail)

    def _on_ble_connected(self, name: str, address: str) -> None:
        self._source = "ble"
        self._device_name = name
        self._device_address = address
        self._remember_device(name, address)
        self._set_state(ConnectionState.CONNECTED, f"{name} · 心率广播")

    def _on_ble_connection_lost(self, reason: str) -> None:
        if self._source == "demo":
            return
        self._end_active_session()
        logger.info("会话因蓝牙断开而结束: %s", reason)
        self._detail = reason

    def _on_ble_error(self, message: str) -> None:
        logger.warning("BLE 错误: %s", message)
        self.error.emit(message)

    def _on_warning(self, message: str) -> None:
        logger.warning("BLE 警告: %s", message)
        self.error.emit(message)

    # ------------------------------------------------------------------
    # 样本与会话
    # ------------------------------------------------------------------
    def _on_sample(self, sample: HeartSample) -> None:
        if self._shut_down:
            return
        if sample.source == "demo" and self._state is not ConnectionState.DEMO:
            # 停止演示后可能还有排队中的定时信号，丢弃。
            return
        if sample.source == "ble" and self._source != "ble":
            return

        if self._active_session is None:
            self._start_session(sample)

        assert self._active_session is not None
        try:
            self.database.add_sample(self._active_session.id, sample)
        except Exception as exc:  # noqa: BLE001 - 存储失败不应终止实时监控
            logger.exception("写入心率样本失败")
            self.error.emit(f"心率数据保存失败：{exc}")
        self.reading.emit(sample)

    def _start_session(self, sample: HeartSample) -> None:
        name = self._device_name or ("演示心率带" if sample.source == "demo" else "心率设备")
        address = self._device_address
        try:
            session = self.database.start_session(
                device_name=name,
                device_address=address,
                source=sample.source,
                started_at=sample.timestamp,
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("创建心率会话失败")
            self.error.emit(f"无法创建记录会话：{exc}")
            return
        self._active_session = session
        logger.info("会话开始: %s / %s", name, sample.source)
        self.session_started.emit(session)

    def _end_active_session(self) -> None:
        session = self._active_session
        if session is None:
            return
        self._active_session = None
        try:
            self.database.end_session(session.id)
            finished = self.database.get_session(session.id) or session
        except Exception:  # noqa: BLE001
            logger.exception("结束心率会话失败")
            finished = session
        logger.info("会话结束: %s (%s 条样本)", session.id[:8], finished.sample_count)
        self.session_ended.emit(finished)

    # ------------------------------------------------------------------
    # 内部工具
    # ------------------------------------------------------------------
    def _set_state(self, state: ConnectionState, detail: str) -> None:
        self._state = state
        self._detail = detail
        logger.debug("监控状态: %s | %s", state.value, detail)
        self.state_changed.emit(state.value, detail)

    def _remember_device(self, name: str, address: str) -> None:
        settings = self.config.settings
        if settings.preferred_device_address == address and settings.preferred_device_name == name:
            return
        settings.preferred_device_address = address
        settings.preferred_device_name = name
        try:
            self.config.save()
        except OSError:
            logger.warning("无法保存首选设备")
