"""后台 BLE 工作线程。

为什么单独开线程？
``bleak`` 是 asyncio 库，而 Qt 界面有自己的事件循环。把蓝牙扫描、连接和
重连放进独立 `QThread` 中运行 asyncio loop，可以避免界面卡顿，也让连接
超时/断线重试不阻塞 UI。线程与界面之间只通过 Qt signal 通信，数据库只由
主线程写入（见 ``MonitorController``）。

线程内状态机概述：
    idle -> connecting -> connected
                         | 意外断开
                         v
                    reconnecting -> connected / disconnected

所有用户动作都通过 ``run_coroutine_threadsafe`` 投递到蓝牙线程，不直接
跨线程修改 asyncio 对象。
"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Awaitable
from typing import Any

from bleak import BleakClient, BleakScanner
from bleak.exc import BleakError
from PySide6.QtCore import QThread, Signal

from .domain import (
    HEART_RATE_MEASUREMENT_UUID,
    HEART_RATE_SERVICE_UUID,
    ConnectionState,
    DiscoveredDevice,
    HeartRateParseError,
    HeartSample,
    explain_bluetooth_error,
    now_local,
    parse_heart_rate_measurement,
)

logger = logging.getLogger(__name__)


def _normalize_uuid(value: str) -> str:
    raw = value.strip().lower()
    if len(raw) == 4:
        return f"0000{raw}-0000-1000-8000-00805f9b34fb"
    if len(raw) == 8:
        return f"{raw}-0000-1000-8000-00805f9b34fb"
    return raw


class BleWorker(QThread):
    """蓝牙扫描/订阅/重连的 QThread 封装。"""

    devices_found = Signal(list)
    scan_started = Signal()
    scan_finished = Signal()
    scan_failed = Signal(str)

    connection_state = Signal(str, str)  # state, human-readable detail
    connected = Signal(str, str)  # device name, address
    connection_lost = Signal(str)  # reason
    measurement = Signal(object)  # HeartSample
    warning = Signal(str)
    error = Signal(str)

    # 可调参数（只读取，跨线程赋值是原子的）。
    auto_reconnect: bool = True
    reconnect_attempts: int = 4

    def __init__(self, parent: Any = None):
        super().__init__(parent)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._loop_ready = threading.Event()
        self._pending_lock = threading.Lock()
        self._pending_coroutines: list[Any] = []
        self._client: BleakClient | None = None
        self._address = ""
        self._device_name = ""
        self._connected = False
        self._manual_disconnect = False
        self._stopping = False
        self._cancel_reconnect = threading.Event()
        self._scan_task: asyncio.Task[None] | None = None
        self._reconnect_task: asyncio.Task[None] | None = None
        self._io_lock: asyncio.Lock | None = None
        self._last_protocol_warning = 0.0
        self._known_names: dict[str, str] = {}

    # ------------------------------------------------------------------
    # 线程生命周期
    # ------------------------------------------------------------------
    def run(self) -> None:  # noqa: D401 - QThread 入口
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._io_lock = asyncio.Lock()
        with self._pending_lock:
            self._loop = loop
            pending = list(self._pending_coroutines)
            self._pending_coroutines.clear()
        self._loop_ready.set()
        # UI 可能在 QThread.start() 后立刻点击扫描；这些请求先进入队列，
        # 等事件循环就绪后统一投递，避免 run_coroutine_threadsafe 丢失任务。
        for coroutine in pending:
            self._schedule_coroutine(coroutine, loop)
        try:
            loop.run_forever()
        finally:
            pending = asyncio.all_tasks(loop)
            for task in pending:
                task.cancel()
            if pending:
                loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            loop.run_until_complete(loop.shutdown_asyncgens())
            loop.close()
            self._loop = None
            logger.info("BLE 工作线程已退出")

    def stop_worker(self, timeout_ms: int = 5000) -> None:
        """优雅关闭蓝牙线程；由应用退出流程调用。"""

        self._stopping = True
        self._cancel_reconnect.set()
        if not self.isRunning() and not self._loop_ready.is_set():
            self._close_pending_coroutines()
            return
        if self._loop_ready.wait(timeout=1.0) and self._loop is not None:
            try:
                future = asyncio.run_coroutine_threadsafe(self._shutdown(), self._loop)
                future.result(timeout=max(1.0, timeout_ms / 1000 - 1.0))
            except Exception as exc:  # noqa: BLE001 - 退出流程必须容错
                logger.warning("关闭 BLE 连接时出现异常: %s", exc)
            finally:
                loop = self._loop
                if loop is not None and not loop.is_closed():
                    loop.call_soon_threadsafe(loop.stop)
        self._close_pending_coroutines()
        self.wait(timeout_ms)

    async def _shutdown(self) -> None:
        self._stopping = True
        if self._scan_task and not self._scan_task.done():
            self._scan_task.cancel()
        async with self._io_lock or asyncio.Lock():
            await self._close_client()

    # ------------------------------------------------------------------
    # UI 线程调用入口
    # ------------------------------------------------------------------
    def request_scan(self, timeout: float = 7.0) -> None:
        self._submit(self._scan(timeout))

    def request_connect(self, address: str, name: str = "") -> None:
        self._submit(self._connect_flow(address, name))

    def request_disconnect(self) -> None:
        self._manual_disconnect = True
        self._cancel_reconnect.set()
        self._submit(self._disconnect_flow())

    def set_auto_reconnect(self, enabled: bool) -> None:
        self.auto_reconnect = bool(enabled)

    def _submit(self, coroutine: Awaitable[None]) -> None:
        if self._stopping:
            self._close_coroutine(coroutine)
            logger.debug("BLE 线程正在退出，忽略操作")
            return
        with self._pending_lock:
            loop = self._loop
            if loop is None:
                self._pending_coroutines.append(coroutine)
                logger.debug("BLE 事件循环尚未就绪，操作已排队")
                return
        self._schedule_coroutine(coroutine, loop)

    def _schedule_coroutine(
        self, coroutine: Awaitable[None], loop: asyncio.AbstractEventLoop
    ) -> None:
        if self._stopping or loop.is_closed():
            self._close_coroutine(coroutine)
            return
        try:
            future = asyncio.run_coroutine_threadsafe(coroutine, loop)
        except RuntimeError:
            self._close_coroutine(coroutine)
            logger.debug("BLE 事件循环已关闭，忽略操作")
            return
        future.add_done_callback(self._log_future_exception)

    @staticmethod
    def _close_coroutine(coroutine: Awaitable[None]) -> None:
        close = getattr(coroutine, "close", None)
        if callable(close):
            close()

    def _close_pending_coroutines(self) -> None:
        with self._pending_lock:
            pending = list(self._pending_coroutines)
            self._pending_coroutines.clear()
        for coroutine in pending:
            self._close_coroutine(coroutine)

    @staticmethod
    def _log_future_exception(future: asyncio.Future[None]) -> None:
        try:
            error = future.exception()
        except (asyncio.CancelledError, Exception):  # noqa: B014 - future 已取消
            return
        if error:
            logger.error("BLE 异步任务异常", exc_info=error)

    def _set_state(self, state: ConnectionState, detail: str = "") -> None:
        self.connection_state.emit(state.value, detail)

    # ------------------------------------------------------------------
    # 扫描
    # ------------------------------------------------------------------
    async def _scan(self, timeout: float) -> None:
        if (
            self._scan_task
            and not self._scan_task.done()
            and self._scan_task is not asyncio.current_task()
        ):
            self._scan_task.cancel()
        self._scan_task = asyncio.current_task()
        self.scan_started.emit()
        try:
            logger.info("开始 BLE 扫描，超时 %.1fs", timeout)
            discovered = await BleakScanner.discover(timeout=timeout, return_adv=True)
            devices = self._convert_devices(discovered)
            logger.info("扫描完成，发现 %s 台候选设备", len(devices))
            self.devices_found.emit(devices)
            self.scan_finished.emit()
        except asyncio.CancelledError:
            logger.debug("扫描被取消")
            raise
        except (BleakError, OSError, Exception) as exc:  # noqa: BLE001
            if self._stopping:
                return
            message = explain_bluetooth_error(exc)
            logger.warning("BLE 扫描失败: %s | 原始错误: %s", message, exc)
            self.scan_failed.emit(message)
            self.scan_finished.emit()

    def _convert_devices(self, discovered: dict[str, tuple[Any, Any]]) -> list[DiscoveredDevice]:
        result: list[DiscoveredDevice] = []
        for address, (device, adv) in discovered.items():
            raw_services = getattr(adv, "service_uuids", None) or []
            services = tuple(_normalize_uuid(str(service)) for service in raw_services)
            has_hr = HEART_RATE_SERVICE_UUID in services

            # 名字优先取广播中的 local_name，Windows 某些设备此时 device.name 为空。
            name = (getattr(adv, "local_name", None) or getattr(device, "name", None) or "").strip()
            if name:
                self._known_names[address] = name
            else:
                name = self._known_names.get(address, "")
            if not name and not has_hr:
                # 完全匿名且不广播心率服务的设备对用户没有操作价值。
                continue

            manufacturer = tuple(
                str(key) for key in (getattr(adv, "manufacturer_data", None) or {})
            )
            result.append(
                DiscoveredDevice(
                    address=address,
                    name=name,
                    rssi=getattr(adv, "rssi", None),
                    has_heart_rate_service=has_hr,
                    service_uuids=services,
                    manufacturer_names=manufacturer,
                )
            )

        # 支持心率服务的排在前面；同组按信号强度降序。
        result.sort(
            key=lambda item: (
                not item.has_heart_rate_service,
                -(item.rssi if item.rssi is not None else -999),
                item.name.casefold(),
            )
        )
        return result

    # ------------------------------------------------------------------
    # 连接 / 断开
    # ------------------------------------------------------------------
    async def _connect_flow(self, address: str, name: str) -> None:
        """首次或用户主动发起的连接。"""

        self._manual_disconnect = False
        self._cancel_reconnect.set()
        if self._scan_task and not self._scan_task.done():
            self._scan_task.cancel()

        async with self._io_lock or asyncio.Lock():
            await self._close_client()
            self._address = address
            self._device_name = name or self._known_names.get(address) or "心率设备"
            self._set_state(ConnectionState.CONNECTING, f"正在连接 {self._device_name}")
            client: BleakClient | None = None
            try:
                client = BleakClient(
                    address,
                    disconnected_callback=self._on_unexpected_disconnect,
                    timeout=15.0,
                )
                await client.connect()
                await self._start_heart_rate_notify(client)
                self._client = client
                self._connected = True
                self._manual_disconnect = False
                logger.info("已连接 %s (%s)", self._device_name, address)
                self.connected.emit(self._device_name, address)
                self._set_state(ConnectionState.CONNECTED, f"{self._device_name} · 心率广播")
            except Exception as exc:  # noqa: BLE001
                if client is not None:
                    try:
                        await client.disconnect()
                    except Exception:  # noqa: BLE001
                        pass
                self._client = None
                self._connected = False
                message = self._connection_error_message(exc)
                logger.warning("连接 %s 失败: %s | 原始错误: %s", address, message, exc)
                self.error.emit(message)
                self._set_state(ConnectionState.DISCONNECTED, message)

    async def _start_heart_rate_notify(self, client: BleakClient) -> None:
        """校验 Heart Rate Service 并开始订阅 0x2A37。"""

        characteristic = client.services.get_characteristic(HEART_RATE_MEASUREMENT_UUID)
        if characteristic is None:
            raise BleakError("设备没有标准心率测量特征（0x2A37），可能未开启心率广播")
        await client.start_notify(characteristic, self._on_heart_rate_data)
        logger.debug("已订阅心率特征 %s", characteristic.uuid)

    def _on_heart_rate_data(self, _sender: Any, data: bytearray) -> None:
        """bleak 回调，运行在 BLE 线程；只做解析和发射信号。"""

        try:
            parsed = parse_heart_rate_measurement(data)
        except HeartRateParseError as exc:
            now = asyncio.get_running_loop().time()
            if now - self._last_protocol_warning > 30:
                self._last_protocol_warning = now
                logger.warning("收到非法心率数据: %s (%s)", exc, bytes(data).hex())
                self.warning.emit("设备发送了无法解析的心率数据，已跳过。")
            return

        sample = HeartSample(
            timestamp=now_local(),
            bpm=parsed.bpm,
            rr_intervals_ms=parsed.rr_intervals_ms,
            sensor_contact=parsed.sensor_contact,
            energy_expended_kj=parsed.energy_expended_kj,
            source="ble",
        )
        self.measurement.emit(sample)

    def _on_unexpected_disconnect(self, _client: BleakClient) -> None:
        """bleak 的断开回调只负责调度，不在回调里执行异步清理。"""

        if self._manual_disconnect or self._stopping or not self._connected:
            return
        logger.info("检测到 BLE 连接意外断开")
        self._connected = False
        if self._loop and not self._loop.is_closed():
            self._loop.create_task(self._handle_link_loss())

    async def _handle_link_loss(self) -> None:
        if self._reconnect_task and not self._reconnect_task.done():
            return
        self._reconnect_task = asyncio.current_task()
        address, name = self._address, self._device_name
        await self._close_client(notify=False)
        self.connection_lost.emit("蓝牙连接中断")

        if not self.auto_reconnect or self._manual_disconnect or self._stopping:
            self._set_state(ConnectionState.DISCONNECTED, "已断开，可手动重新连接")
            return

        self._cancel_reconnect.clear()
        self._set_state(ConnectionState.RECONNECTING, "连接中断，正在自动重连…")
        delays = (2.0, 3.0, 5.0, 8.0)
        for index, delay in enumerate(delays[: self.reconnect_attempts], start=1):
            if self._cancel_reconnect.wait(delay):
                return
            if self._stopping or self._manual_disconnect:
                return
            async with self._io_lock or asyncio.Lock():
                if self._stopping or self._manual_disconnect:
                    return
                attempt_client: BleakClient | None = None
                self._set_state(
                    ConnectionState.RECONNECTING,
                    f"第 {index}/{min(self.reconnect_attempts, len(delays))} 次重连…",
                )
                try:
                    attempt_client = BleakClient(
                        address,
                        disconnected_callback=self._on_unexpected_disconnect,
                        timeout=12.0,
                    )
                    await attempt_client.connect()
                    await self._start_heart_rate_notify(attempt_client)
                    self._client = attempt_client
                    self._address = address
                    self._device_name = name
                    self._connected = True
                    self._manual_disconnect = False
                    logger.info("自动重连成功: %s", name)
                    self.connected.emit(name, address)
                    self._set_state(ConnectionState.CONNECTED, f"{name} · 已恢复连接")
                    return
                except Exception as exc:  # noqa: BLE001
                    if attempt_client is not None:
                        try:
                            await attempt_client.disconnect()
                        except Exception:  # noqa: BLE001
                            pass
                    logger.info("自动重连第 %s 次失败: %s", index, exc)

        if not self._stopping:
            self._set_state(
                ConnectionState.DISCONNECTED,
                "自动重连失败。请确认手表仍在附近并开启广播后重试。",
            )
            self.error.emit("自动重连失败。手表可能已远离或关闭了心率广播。")

    async def _disconnect_flow(self) -> None:
        self._cancel_reconnect.set()
        self._manual_disconnect = True
        async with self._io_lock or asyncio.Lock():
            was_connected = self._connected
            await self._close_client()
            if was_connected:
                self.connection_lost.emit("已断开连接")
            self._set_state(ConnectionState.IDLE, "未连接")

    async def _close_client(self, notify: bool = True) -> None:
        client = self._client
        self._client = None
        was_connected = self._connected
        self._connected = False
        if client is not None:
            try:
                if client.is_connected:
                    await client.disconnect()
            except Exception as exc:  # noqa: BLE001
                logger.debug("关闭 BLE 客户端时出错（可忽略）: %s", exc)
        if notify and was_connected:
            logger.debug("关闭已建立的 BLE 连接")

    def _connection_error_message(self, exc: BaseException) -> str:
        raw = str(exc)
        if "0x2A37" in raw or "心率测量" in raw or "Heart Rate" in raw:
            return raw
        return explain_bluetooth_error(exc)
