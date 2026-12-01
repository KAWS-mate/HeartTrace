"""演示数据源。

没有手表在身边时，演示模式让用户完整了解界面、浮窗和归档流程，
也方便开发者复现问题。生成的数据带有明显的 ``source='demo'`` 标记，
历史页会显示“演示”徽标，不会与真实记录混淆。
"""

from __future__ import annotations

import math
import random

from PySide6.QtCore import QObject, QTimer, Signal

from .domain import HeartSample, now_local


class Simulator(QObject):
    """每秒产生一条平滑但略有抖动的心率样本。"""

    sample_ready = Signal(object)

    def __init__(self, parent: QObject | None = None, *, seed: int | None = None):
        super().__init__(parent)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)
        self._random = random.Random(seed)
        self._elapsed = 0
        self._bpm = 78.0
        self._running = False

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._elapsed = 0
        self._bpm = 78.0
        # 首条数据稍快出现，减少“点击后没有反应”的等待感。
        QTimer.singleShot(350, self._first_tick)
        self._timer.start()

    def stop(self) -> None:
        self._running = False
        self._timer.stop()

    def _first_tick(self) -> None:
        if self._running:
            self._tick()

    def _tick(self) -> None:
        if not self._running:
            return
        self._elapsed += 1

        # 用一个缓慢的“运动-恢复”波形让演示更有故事感：
        # 约 2 分钟一个周期，心率在 72~142 之间自然变化。
        cycle = self._elapsed / 120.0 * math.tau
        target = 104.0 + 27.0 * math.sin(cycle - math.pi / 2) + 8.0 * math.sin(self._elapsed / 9.0)
        target = max(68.0, min(156.0, target))
        self._bpm += (target - self._bpm) * 0.18
        jitter = self._random.uniform(-1.8, 1.8)
        bpm = max(45, min(190, round(self._bpm + jitter)))

        heart_period_ms = 60000.0 / bpm
        rr = (max(300, round(heart_period_ms + self._random.uniform(-18, 18))),)
        self.sample_ready.emit(
            HeartSample(
                timestamp=now_local(),
                bpm=bpm,
                rr_intervals_ms=rr,
                sensor_contact=True,
                source="demo",
            )
        )
