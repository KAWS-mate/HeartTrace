"""实时监测页。"""

from __future__ import annotations

from datetime import date, datetime

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..config import AppSettings
from ..domain import (
    ConnectionState,
    HeartSample,
    PeriodSummary,
    SessionRecord,
    format_relative_day,
    now_local,
    zone_for_bpm,
)
from ..monitor import MonitorController
from ..storage import local_day_bounds
from . import theme
from .chart import HeartRateChart
from .icons import svg_like_icon
from .widgets import (
    Badge,
    Card,
    HeartOrb,
    MetricBlock,
    StatusPill,
    label,
    primary_button,
)

_WEEKDAYS = "一二三四五六日"


def _state_color(state: ConnectionState) -> str:
    """连接状态色必须动态读取主题，不能在建模块时固化。"""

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


def _clear_layout(layout) -> None:
    """立即隐藏并延后销毁动态控件，避免刷新瞬间新旧控件重叠。"""

    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()
        child_layout = item.layout()
        if child_layout is not None:
            _clear_layout(child_layout)


def _compact_duration(seconds: int) -> str:
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds} 秒"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} 分钟"
    hours, remainder = divmod(minutes, 60)
    return f"{hours} 小时 {remainder:02d} 分"


class _RecentSessionButton(QFrame):
    """自定义点击行。

    不使用 QPushButton：全局按钮 QSS 的 min-height 会覆盖布局指定的高度，
    在紧凑窗口中把两行文字压到一起。QFrame 的尺寸完全由这里控制。
    """

    clicked_session = Signal(str)

    def __init__(self, session: SessionRecord, parent: QWidget | None = None):
        super().__init__(parent)
        self.session_id = session.id
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(
            f"{session.started_at.strftime('%H:%M')} {session.device_name} "
            f"平均心率 {session.avg_bpm or '--'}"
        )
        self.setObjectName("RecentRow")
        self.setStyleSheet(
            "QFrame#RecentRow { background: transparent; border: 1px solid transparent;"
            " border-radius: 8px; }"
            f"QFrame#RecentRow:hover {{ background: {theme.SURFACE_ALT}; }}"
            f"QFrame#RecentRow:focus {{ border: 1px solid {theme.BUTTON_HOVER_BORDER}; }}"
        )
        self.setFixedHeight(46)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 5, 8, 5)
        layout.setSpacing(9)

        dot = QLabel()
        dot.setFixedSize(6, 6)
        dot.setStyleSheet(
            f"background: {theme.CORAL if not session.is_demo else theme.AMBER};border-radius: 3px;"
        )
        layout.addWidget(dot)

        texts = QVBoxLayout()
        texts.setSpacing(1)
        time_label = label(
            f"{format_relative_day(session.started_at)} "
            f"{session.started_at.strftime('%H:%M')} · {session.device_name}",
            color=theme.TEXT_SECONDARY,
            size=11,
        )
        detail = label(
            f"{_compact_duration(session.duration_seconds)} · {session.sample_count} 个样本",
            color=theme.TEXT_MUTED,
            size=9,
        )
        time_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        detail.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        dot.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        texts.addWidget(time_label)
        texts.addWidget(detail)
        layout.addLayout(texts, 1)

        avg = label(
            f"{session.avg_bpm:.0f}" if session.avg_bpm is not None else "--",
            color=theme.TEXT,
            size=16,
            weight=600,
        )
        avg.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(avg)
        unit = label("BPM", color=theme.TEXT_MUTED, size=8)
        unit.setContentsMargins(0, 0, 0, 2)
        avg.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        unit.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(unit, 0, Qt.AlignmentFlag.AlignBottom)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(
            event.position().toPoint()
        ):
            self.clicked_session.emit(self.session_id)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked_session.emit(self.session_id)
            event.accept()
            return
        super().keyPressEvent(event)


class LivePage(QWidget):
    """首屏：实时数字、设备连接、分钟曲线和今日摘要。"""

    request_device_dialog = Signal()
    request_history = Signal(str)
    status_message = Signal(str)

    def __init__(
        self,
        controller: MonitorController,
        settings: AppSettings,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.controller = controller
        self.settings = settings
        self._last_bpm: int | None = None
        self._session_sample_count = 0
        self._session_started_at: datetime | None = None
        self._current_zone_color = theme.TEXT_MUTED
        self._build_ui()
        self._connect_signals()

        self._stats_timer = QTimer(self)
        self._stats_timer.setInterval(2000)
        self._stats_timer.timeout.connect(self._refresh_active_metrics)
        self._stats_timer.start()

        self._chart_timer = QTimer(self)
        self._chart_timer.setInterval(5000)
        self._chart_timer.timeout.connect(self._refresh_chart)
        self._chart_timer.start()

        self._refresh_today_summary()
        self._refresh_recent_sessions()
        self._apply_state(self.controller.state.value, self.controller.detail)
        self._refresh_chart()
        # 主题重建后页面是全新控件：从当前活动会话恢复统计。
        active = self.controller.active_session
        if active is not None:
            self._session_started_at = active.started_at
            self._refresh_active_metrics()

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        page = QVBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(15)

        top_row = QHBoxLayout()
        top_row.setSpacing(15)

        # ---------------- Hero ----------------
        hero = QFrame()
        hero.setObjectName("HeroCard")
        hero.setMinimumHeight(262)
        hero_layout = QVBoxLayout(hero)
        hero_layout.setContentsMargins(23, 18, 23, 0)
        hero_layout.setSpacing(0)

        hero_header = QHBoxLayout()
        hero_title = label("实时心率", object_name="CardTitle")
        hero_header.addWidget(hero_title)
        hero_header.addStretch(1)
        self.source_badge = Badge("等待数据", theme.TEXT_MUTED, theme.SURFACE_SOFT)
        self.source_badge.setFixedHeight(22)
        hero_header.addWidget(self.source_badge)
        hero_layout.addLayout(hero_header)
        hero_layout.addSpacing(2)

        heart_row = QHBoxLayout()
        heart_row.setContentsMargins(2, 0, 0, 0)
        heart_row.setSpacing(18)
        self.orb = HeartOrb(154)
        heart_row.addWidget(self.orb, 0, Qt.AlignmentFlag.AlignVCenter)

        bpm_box = QVBoxLayout()
        bpm_box.setContentsMargins(0, 4, 0, 4)
        bpm_box.setSpacing(0)
        bpm_line = QHBoxLayout()
        bpm_line.setSpacing(8)
        self.bpm_value = label("—", object_name="HeroBpm")
        self.bpm_value.setMinimumWidth(124)
        self.bpm_value.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
        self.bpm_unit = label("BPM", object_name="MetricCaption")
        self.bpm_unit.setContentsMargins(0, 0, 0, 17)
        bpm_line.addWidget(self.bpm_value, 0, Qt.AlignmentFlag.AlignLeft)
        bpm_line.addWidget(self.bpm_unit, 0, Qt.AlignmentFlag.AlignBottom)
        bpm_line.addStretch(1)
        bpm_box.addLayout(bpm_line)
        bpm_box.addSpacing(2)

        zone_row = QHBoxLayout()
        zone_row.setSpacing(7)
        self.zone_badge = Badge("未连接", theme.TEXT_MUTED, theme.SURFACE_SOFT)
        self.zone_badge.setFixedHeight(24)
        zone_row.addWidget(self.zone_badge)
        self.beat_hint = label("等待心率数据", object_name="MutedLabel")
        zone_row.addWidget(self.beat_hint)
        zone_row.addStretch(1)
        bpm_box.addLayout(zone_row)
        bpm_box.addStretch(1)

        self.detail_hint = label(
            "连接手表后，这里会实时显示心跳。\n也可以先开启演示模式体验完整流程。",
            color=theme.TEXT_MUTED,
            size=10,
            wrap=True,
        )
        self.detail_hint.setMaximumWidth(310)
        bpm_box.addWidget(self.detail_hint)
        heart_row.addLayout(bpm_box, 1)
        hero_layout.addLayout(heart_row, 1)

        stat_strip = QFrame()
        stat_strip.setObjectName("StatStrip")
        stat_strip.setFixedHeight(64)
        stat_layout = QHBoxLayout(stat_strip)
        stat_layout.setContentsMargins(0, 9, 0, 9)
        stat_layout.setSpacing(0)
        self.metric_duration = self._hero_metric("本次时长", "00:00")
        self.metric_avg = self._hero_metric("本次平均", "--", "BPM")
        self.metric_peak = self._hero_metric("本次峰值", "--", "BPM")
        self.metric_samples = self._hero_metric("已记录", "0", "条")
        for index, metric in enumerate(
            (self.metric_duration, self.metric_avg, self.metric_peak, self.metric_samples)
        ):
            stat_layout.addWidget(metric, 1)
            if index < 3:
                line = QFrame()
                line.setFixedWidth(1)
                line.setStyleSheet(f"background: {theme.BORDER};")
                line.setFixedHeight(28)
                stat_layout.addWidget(line, 0, Qt.AlignmentFlag.AlignVCenter)
        hero_layout.addWidget(stat_strip)
        top_row.addWidget(hero, 7)

        # ---------------- Connection card ----------------
        connection = Card(margins=(19, 17, 19, 15), spacing=10)
        connection.setMinimumWidth(300)
        conn_header = QHBoxLayout()
        conn_header.setSpacing(6)
        conn_header.addWidget(label("设备连接", object_name="CardTitle"))
        conn_header.addStretch(1)
        self.connection_pill = StatusPill("未连接", theme.TEXT_MUTED)
        conn_header.addWidget(self.connection_pill)
        connection.body.addLayout(conn_header)

        connection.body.addStretch(1)
        device_center = QVBoxLayout()
        device_center.setSpacing(7)
        device_center.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.device_icon = QLabel()
        self.device_icon.setFixedSize(54, 54)
        self.device_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.device_icon.setStyleSheet(
            f"background: {theme.SURFACE_ALT}; border: 1px solid {theme.BORDER};"
            "border-radius: 16px;"
        )
        self._set_device_icon("watch", theme.TEXT_SECONDARY)
        device_center.addWidget(self.device_icon, 0, Qt.AlignmentFlag.AlignHCenter)
        self.device_name = label("尚未连接设备", object_name="DeviceName")
        self.device_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        device_center.addWidget(self.device_name)
        self.device_detail = label(
            "扫描附近的心率广播设备",
            object_name="MutedLabel",
            wrap=True,
        )
        self.device_detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.device_detail.setMinimumWidth(220)
        self.device_detail.setMaximumWidth(280)
        device_center.addWidget(self.device_detail)
        connection.body.addLayout(device_center)
        connection.body.addStretch(1)

        self.connection_actions = QHBoxLayout()
        self.connection_actions.setSpacing(8)
        connection.body.addLayout(self.connection_actions)
        self.preferred_label = label("", object_name="TinyMuted", wrap=True)
        self.preferred_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        connection.body.addWidget(self.preferred_label)
        self._build_connection_actions(ConnectionState.IDLE)
        top_row.addWidget(connection, 4)
        page.addLayout(top_row, 0)

        # ---------------- Bottom row ----------------
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(15)

        chart_card = Card(margins=(21, 17, 17, 13), spacing=9)
        chart_header = QHBoxLayout()
        chart_header.setSpacing(8)
        chart_titles = QVBoxLayout()
        chart_titles.setSpacing(2)
        chart_titles.addWidget(label("每分钟心率", object_name="CardTitle"))
        self.chart_subtitle = label(
            f"每 1 分钟聚合 · 最近 {self.settings.chart_window_minutes} 分钟",
            object_name="CardCaption",
        )
        chart_titles.addWidget(self.chart_subtitle)
        chart_header.addLayout(chart_titles, 1)
        chart_range = Badge("按分钟", theme.CORAL, theme.CORAL_SOFT)
        chart_header.addWidget(chart_range, 0, Qt.AlignmentFlag.AlignTop)
        chart_card.body.addLayout(chart_header)
        self.chart = HeartRateChart()
        self.chart.set_empty_text(
            "等待第一组心跳数据",
            "连接手表或点击「试用演示」，每分钟会自动生成一个数据点",
        )
        chart_card.body.addWidget(self.chart, 1)
        legend = QHBoxLayout()
        legend.setSpacing(6)
        legend_dot = QLabel()
        legend_dot.setFixedSize(5, 5)
        legend_dot.setStyleSheet(f"background: {theme.CORAL}; border-radius: 2px;")
        legend.addWidget(legend_dot)
        legend.addWidget(
            label("实线为每分钟平均，浅色区域为该分钟波动范围", object_name="TinyMuted")
        )
        legend.addStretch(1)
        chart_card.body.addLayout(legend)
        bottom_row.addWidget(chart_card, 7)

        right_col = QVBoxLayout()
        right_col.setSpacing(15)

        today_card = Card(margins=(19, 16, 19, 15), spacing=10)
        today_header = QHBoxLayout()
        today_header.addWidget(label("今日概览", object_name="CardTitle"))
        today_header.addStretch(1)
        self.today_date = label("", object_name="TinyMuted")
        today_header.addWidget(self.today_date)
        today_card.body.addLayout(today_header)
        self.today_grid = QGridLayout()
        self.today_grid.setContentsMargins(0, 2, 0, 0)
        self.today_grid.setHorizontalSpacing(16)
        self.today_grid.setVerticalSpacing(15)
        self.today_avg = MetricBlock("平均心率", "--", "BPM")
        self.today_max = MetricBlock("今日最高", "--", "BPM")
        self.today_time = MetricBlock("记录时长", "0 分钟")
        self.today_sessions = MetricBlock("监测次数", "0", "次")
        for index, metric in enumerate(
            (self.today_avg, self.today_max, self.today_time, self.today_sessions)
        ):
            self.today_grid.addWidget(metric, index // 2, index % 2)
        today_card.body.addLayout(self.today_grid)
        today_card.body.addStretch(1)
        self.today_hint = label("还没有今天的记录", object_name="TinyMuted")
        today_card.body.addWidget(self.today_hint)
        right_col.addWidget(today_card, 1)

        recent_card = Card(margins=(16, 14, 16, 12), spacing=4)
        recent_header = QHBoxLayout()
        recent_header.addWidget(label("最近记录", object_name="CardTitle"))
        recent_header.addStretch(1)
        all_button = QPushButton("查看全部")
        all_button.setObjectName("LinkButton")
        all_button.setCursor(Qt.CursorShape.PointingHandCursor)
        all_button.clicked.connect(lambda: self.request_history.emit(""))
        recent_header.addWidget(all_button)
        recent_card.body.addLayout(recent_header)
        self.recent_container = QVBoxLayout()
        self.recent_container.setSpacing(2)
        recent_card.body.addLayout(self.recent_container)
        recent_card.body.addStretch(1)
        right_col.addWidget(recent_card, 1)
        bottom_row.addLayout(right_col, 4)
        page.addLayout(bottom_row, 1)

        self._update_today_date()

    def _hero_metric(self, caption: str, value: str, unit: str = "") -> MetricBlock:
        metric = MetricBlock(caption, value, unit)
        # Hero 卡片空间有限，指标字号稍小。
        metric.value.setStyleSheet(f"color: {theme.TEXT}; font-size: 20px; font-weight: 650;")
        metric.value.setMinimumWidth(34)
        return metric

    def _set_device_icon(self, name: str, color: str) -> None:
        self.device_icon.setPixmap(svg_like_icon(name, color, 25).pixmap(QSize(25, 25)))

    def _build_connection_actions(self, state: ConnectionState) -> None:
        _clear_layout(self.connection_actions)
        if state is ConnectionState.CONNECTED:
            change = QPushButton("更换设备")
            change.setObjectName("SecondaryButton")
            change.setCursor(Qt.CursorShape.PointingHandCursor)
            change.clicked.connect(self.request_device_dialog.emit)
            self.connection_actions.addWidget(change, 1)
            disconnect = QPushButton("断开")
            disconnect.setObjectName("DangerGhost")
            disconnect.setCursor(Qt.CursorShape.PointingHandCursor)
            disconnect.clicked.connect(self.controller.disconnect)
            self.connection_actions.addWidget(disconnect)
        elif state is ConnectionState.RECONNECTING:
            busy = QPushButton("正在自动重连…")
            busy.setEnabled(False)
            self.connection_actions.addWidget(busy, 1)
            cancel = QPushButton("取消")
            cancel.setObjectName("GhostButton")
            cancel.clicked.connect(self.controller.disconnect)
            self.connection_actions.addWidget(cancel)
        elif state is ConnectionState.DEMO:
            real = QPushButton("连接真实设备")
            real.setObjectName("SecondaryButton")
            real.setCursor(Qt.CursorShape.PointingHandCursor)
            real.clicked.connect(self.request_device_dialog.emit)
            self.connection_actions.addWidget(real, 1)
            stop = QPushButton("停止演示")
            stop.setObjectName("DangerGhost")
            stop.setCursor(Qt.CursorShape.PointingHandCursor)
            stop.clicked.connect(self.controller.stop_demo)
            self.connection_actions.addWidget(stop)
        elif state in (ConnectionState.CONNECTING,):
            busy = QPushButton("正在连接…")
            busy.setEnabled(False)
            self.connection_actions.addWidget(busy, 1)
            cancel = QPushButton("取消")
            cancel.setObjectName("GhostButton")
            cancel.clicked.connect(self.controller.disconnect)
            self.connection_actions.addWidget(cancel)
        else:
            scan = primary_button("scan", "扫描并连接")
            scan.clicked.connect(self.request_device_dialog.emit)
            self.connection_actions.addWidget(scan, 2)
            demo = QPushButton("试用演示")
            demo.setObjectName("DemoButton")
            demo.setCursor(Qt.CursorShape.PointingHandCursor)
            demo.clicked.connect(self.controller.start_demo)
            self.connection_actions.addWidget(demo, 1)

    # ------------------------------------------------------------------
    # 信号
    # ------------------------------------------------------------------
    def _connect_signals(self) -> None:
        self.controller.reading.connect(self._on_reading)
        self.controller.state_changed.connect(self._apply_state)
        self.controller.session_started.connect(self._on_session_started)
        self.controller.session_ended.connect(self._on_session_ended)
        self.controller.error.connect(self._on_error)

    def _on_reading(self, sample: HeartSample) -> None:
        self._last_bpm = sample.bpm
        zone = zone_for_bpm(sample.bpm, self.settings.max_heart_rate)
        zone_color = theme.zone_color(zone.key)
        self._current_zone_color = zone_color
        self.bpm_value.setText(str(sample.bpm))
        self.bpm_value.setStyleSheet(f"color: {theme.TEXT}; font-size: 76px; font-weight: 700;")
        self.orb.set_bpm(sample.bpm, zone_color)
        self.zone_badge.setText(zone.name)
        self.zone_badge.set_tone(zone_color, _tint(zone_color))
        self.source_badge.setText("演示数据" if sample.source == "demo" else "蓝牙实时")
        source_color = theme.AMBER if sample.source == "demo" else theme.MINT
        self.source_badge.set_tone(source_color, _tint(source_color))
        if sample.sensor_contact is False:
            self.beat_hint.setText("未检测到皮肤接触")
            self.beat_hint.setStyleSheet(f"color: {theme.AMBER};")
        else:
            self.beat_hint.setText(
                f"实时接收 · {max(self._session_sample_count, 1)} 个样本 · "
                f"{sample.timestamp.strftime('%H:%M:%S')}"
            )
            self.beat_hint.setStyleSheet(f"color: {theme.TEXT_MUTED};")
        self.detail_hint.setText(
            "保持自然呼吸，数据正以每秒约一次的频率记录。"
            if sample.source == "ble"
            else "当前为演示数据，可在历史页查看对应记录。"
        )
        self._refresh_active_metrics()

    def _apply_state(self, state_value: str, detail: str) -> None:
        try:
            state = ConnectionState(state_value)
        except ValueError:
            state = ConnectionState.IDLE
        color = _state_color(state)
        labels = {
            ConnectionState.IDLE: "未连接",
            ConnectionState.SCANNING: "扫描中",
            ConnectionState.CONNECTING: "连接中",
            ConnectionState.CONNECTED: "已连接",
            ConnectionState.RECONNECTING: "重连中",
            ConnectionState.DISCONNECTED: "已断开",
            ConnectionState.DEMO: "演示模式",
        }
        self.connection_pill.set_status(labels.get(state, "未连接"), color)
        self._build_connection_actions(state)

        if state is ConnectionState.CONNECTED:
            self.device_name.setText(self.controller.device_name or "心率设备")
            self.device_detail.setText("标准 BLE 心率服务 · 实时接收中")
            self._set_device_icon("watch", theme.MINT)
            self.preferred_label.setText(
                "已记住此设备，下次可自动重连" if self.settings.auto_reconnect else "下次需手动连接"
            )
        elif state is ConnectionState.DEMO:
            self.device_name.setText("演示心率带")
            self.device_detail.setText("合成数据 · 不涉及真实心率")
            self._set_device_icon("play", theme.AMBER)
            self.preferred_label.setText("演示记录会标记来源，不会与真实设备混淆")
        elif state in (ConnectionState.CONNECTING, ConnectionState.RECONNECTING):
            self.device_name.setText(self.controller.device_name or "正在连接…")
            self.device_detail.setText(detail or "正在建立蓝牙连接")
            self._set_device_icon("bluetooth", theme.AMBER)
            self.preferred_label.setText("请保持手表靠近电脑并开启广播")
            self._reset_live_number("连接中")
        else:
            self.device_name.setText("尚未连接设备")
            self.device_detail.setText(detail or "扫描附近的心率广播设备")
            self._set_device_icon("watch", theme.TEXT_MUTED)
            preferred = self.settings.preferred_device_name
            self.preferred_label.setText(
                f"上次使用：{preferred}" if preferred else "数据仅保存在这台电脑上"
            )
            self._reset_live_number("等待连接")
        if state in (ConnectionState.IDLE, ConnectionState.DISCONNECTED):
            self._session_sample_count = 0
            self._session_started_at = None
            self._reset_session_metrics()
            self._refresh_chart()

    def _reset_live_number(self, hint: str) -> None:
        self._last_bpm = None
        self._current_zone_color = theme.TEXT_MUTED
        self.bpm_value.setText("—")
        self.bpm_value.setStyleSheet(f"color: {theme.TEXT_DIM}; font-size: 48px; font-weight: 500;")
        self.orb.set_bpm(None)
        self.zone_badge.setText("未开始")
        self.zone_badge.set_tone(theme.TEXT_MUTED, theme.SURFACE_SOFT)
        self.beat_hint.setText(hint)
        self.beat_hint.setStyleSheet(f"color: {theme.TEXT_MUTED};")
        self.source_badge.setText("等待数据")
        self.source_badge.set_tone(theme.TEXT_MUTED, theme.SURFACE_SOFT)

    def _reset_session_metrics(self) -> None:
        self.metric_duration.set_value("00:00")
        self.metric_avg.set_value("--")
        self.metric_peak.set_value("--")
        self.metric_samples.set_value("0")

    def _on_session_started(self, session: SessionRecord) -> None:
        self._session_sample_count = 0
        self._session_started_at = session.started_at
        self._reset_session_metrics()
        self._refresh_chart()
        self._refresh_today_summary()

    def _on_session_ended(self, _session: SessionRecord) -> None:
        self._refresh_today_summary()
        self._refresh_recent_sessions()
        self._refresh_chart()
        self._session_sample_count = 0
        self._session_started_at = None
        self._reset_session_metrics()

    def _on_error(self, message: str) -> None:
        # 错误提示由主窗口统一以 Toast 呈现，这里避免重复对话框。
        pass

    # ------------------------------------------------------------------
    # 统计刷新
    # ------------------------------------------------------------------
    def _refresh_active_metrics(self) -> None:
        """从数据库读取当前会话统计。

        这样主题切换重建页面后，平均值/峰值不会从零开始；1 秒一次的轻量
        aggregate 查询也比在 UI 中维护一份可能与数据库不一致的数组更可靠。
        """

        session = self.controller.active_session
        if session is None:
            if self._session_started_at:
                elapsed = int((now_local() - self._session_started_at).total_seconds())
                self.metric_duration.set_value(_format_clock_duration(elapsed))
            return
        if self._session_started_at is None:
            self._session_started_at = session.started_at
        recorded = None
        try:
            recorded = self.controller.database.get_session(session.id)
        except Exception:  # noqa: BLE001 - 统计失败不应影响实时显示
            pass
        if recorded is not None and recorded.sample_count:
            self._session_sample_count = recorded.sample_count
            self.metric_avg.set_value(
                f"{recorded.avg_bpm:.0f}" if recorded.avg_bpm is not None else "--"
            )
            self.metric_peak.set_value(
                str(recorded.max_bpm) if recorded.max_bpm is not None else "--"
            )
            self.metric_samples.set_value(str(recorded.sample_count))
        if self._session_started_at:
            elapsed = int((now_local() - self._session_started_at).total_seconds())
            self.metric_duration.set_value(_format_clock_duration(elapsed))

    def _refresh_chart(self) -> None:
        session = self.controller.active_session
        if session is None:
            self.chart.set_buckets([])
            return
        try:
            buckets = self.controller.database.buckets_for_session(
                session.id,
                window_minutes=max(5, self.settings.chart_window_minutes),
            )
            self.chart.set_buckets(buckets)
        except Exception:
            self.chart.set_buckets([])
        # 今日概览也跟随正在进行的会话增长，而不是等到会话结束才刷新。
        self._refresh_today_summary()

    def _refresh_today_summary(self) -> None:
        today = date.today()
        self._update_today_date()
        start, end = local_day_bounds(today)
        try:
            summary = self.controller.database.period_summary(start, end)
        except Exception:
            summary = PeriodSummary()
        self.today_avg.set_value(f"{summary.avg_bpm:.0f}" if summary.avg_bpm is not None else "--")
        self.today_max.set_value(str(summary.max_bpm) if summary.max_bpm is not None else "--")
        self.today_time.set_value(_compact_duration(summary.active_seconds))
        self.today_sessions.set_value(str(summary.session_count))
        if summary.sample_count:
            self.today_hint.setText(
                f"今日已记录 {summary.sample_count} 个心率样本 · 最低 {summary.min_bpm} BPM"
            )
            self.today_hint.setStyleSheet(f"color: {theme.TEXT_MUTED};")
        else:
            self.today_hint.setText("还没有今天的记录")
            self.today_hint.setStyleSheet(f"color: {theme.TEXT_MUTED};")

    def _refresh_recent_sessions(self) -> None:
        _clear_layout(self.recent_container)
        try:
            sessions = self.controller.database.recent_sessions(limit=3)
        except Exception:
            sessions = []
        if not sessions:
            empty = label("完成一次监测后，记录会出现在这里", object_name="MutedLabel")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setContentsMargins(0, 18, 0, 18)
            self.recent_container.addWidget(empty)
            return
        for session in sessions:
            row = _RecentSessionButton(session)
            row.clicked_session.connect(self.request_history.emit)
            self.recent_container.addWidget(row)

    def _update_today_date(self) -> None:
        current = date.today()
        self.today_date.setText(
            f"{current.month} 月 {current.day} 日 · 周{_WEEKDAYS[current.weekday()]}"
        )

    def refresh_all(self) -> None:
        """页面切换到首屏或窗口重新显示时刷新。"""

        self._update_today_date()
        self._refresh_today_summary()
        self._refresh_recent_sessions()
        self._refresh_chart()

    def apply_settings(self, settings: AppSettings) -> None:
        self.settings = settings
        self.chart_subtitle.setText(f"每 1 分钟聚合 · 最近 {settings.chart_window_minutes} 分钟")
        preferred = settings.preferred_device_name
        if self.controller.state in (
            ConnectionState.IDLE,
            ConnectionState.DISCONNECTED,
        ):
            self.preferred_label.setText(
                f"上次使用：{preferred}" if preferred else "数据仅保存在这台电脑上"
            )
        if self._last_bpm:
            zone = zone_for_bpm(self._last_bpm, settings.max_heart_rate)
            zone_color = theme.zone_color(zone.key)
            self.zone_badge.setText(zone.name)
            self.zone_badge.set_tone(zone_color, _tint(zone_color))
            self.orb.set_bpm(self._last_bpm, zone_color)
        self._refresh_chart()


def _format_clock_duration(seconds: int) -> str:
    hours, remainder = divmod(max(0, seconds), 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _tint(hex_color: str, alpha: int = 26) -> str:
    color = theme.qcolor(hex_color)
    return f"rgba({color.red()}, {color.green()}, {color.blue()}, {alpha})"
