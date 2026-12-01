"""历史记录页：按时间筛选会话，查看每分钟曲线并导出。"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..archive import ArchiveService
from ..domain import (
    PeriodSummary,
    SessionRecord,
    format_duration,
    format_relative_day,
    now_local,
)
from ..monitor import MonitorController
from ..paths import DataPaths
from ..storage import Database, local_day_bounds
from . import theme
from .chart import HeartRateChart
from .icons import svg_like_icon
from .widgets import (
    Badge,
    Card,
    EmptyState,
    MetricBlock,
    SegmentedControl,
    divider,
    label,
    primary_button,
)


class _SessionRow(QWidget):
    """历史列表中的单个会话：日期块 + 设备/时间 + 平均心率。"""

    def __init__(self, session: SessionRecord, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(11, 8, 11, 8)
        layout.setSpacing(10)

        date_box = QFrame()
        date_box.setFixedSize(40, 42)
        date_box.setStyleSheet(f"background: {theme.SURFACE_SOFT}; border-radius: 8px;")
        date_layout = QVBoxLayout(date_box)
        date_layout.setContentsMargins(0, 2, 0, 2)
        date_layout.setSpacing(0)
        day = label(session.started_at.strftime("%d"), color=theme.TEXT, size=15, weight=600)
        day.setAlignment(Qt.AlignmentFlag.AlignCenter)
        month = label(session.started_at.strftime("%m月"), color=theme.TEXT_MUTED, size=8)
        month.setAlignment(Qt.AlignmentFlag.AlignCenter)
        date_layout.addWidget(day)
        date_layout.addWidget(month)
        layout.addWidget(date_box)

        info = QVBoxLayout()
        info.setSpacing(3)
        title_row = QHBoxLayout()
        title_row.setSpacing(5)
        title = label(
            f"{format_relative_day(session.started_at)} · {session.started_at.strftime('%H:%M')}",
            color=theme.TEXT,
            size=12,
            weight=600,
        )
        title_row.addWidget(title)
        if session.is_demo:
            title_row.addWidget(_inline_badge("演示", theme.AMBER, theme.AMBER_SOFT))
        title_row.addStretch(1)
        info.addLayout(title_row)
        subtitle = label(
            session.device_name,
            color=theme.TEXT_MUTED,
            size=9,
        )
        subtitle.setToolTip(f"{session.device_name} · {format_duration(session.duration_seconds)}")
        info.addWidget(subtitle)
        layout.addLayout(info, 1)

        right = QVBoxLayout()
        right.setSpacing(1)
        avg = label(
            f"{session.avg_bpm:.0f}" if session.avg_bpm is not None else "--",
            color=theme.CORAL,
            size=17,
            weight=600,
        )
        avg.setAlignment(Qt.AlignmentFlag.AlignRight)
        right.addWidget(avg)
        unit = label("平均 BPM", color=theme.TEXT_DIM, size=8)
        unit.setAlignment(Qt.AlignmentFlag.AlignRight)
        right.addWidget(unit)
        layout.addLayout(right)


def _inline_badge(text: str, color: str, background: str) -> QLabel:
    badge = QLabel(text)
    badge.setStyleSheet(
        f"color: {color}; background: {background}; border-radius: 4px;"
        "padding: 1px 5px; font-size: 8px; font-weight: 600;"
    )
    badge.setFixedHeight(16)
    return badge


class HistoryPage(QWidget):
    """可筛选、可导出的历史心率浏览页。"""

    status_message = Signal(str)

    FILTERS = (
        ("today", "今天"),
        ("7d", "近 7 天"),
        ("30d", "近 30 天"),
        ("all", "全部"),
    )

    def __init__(
        self,
        controller: MonitorController,
        database: Database,
        archive_service: ArchiveService,
        paths: DataPaths,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.controller = controller
        self.database = database
        self.archive_service = archive_service
        self.paths = paths
        self._filter = "today"
        self._sessions: list[SessionRecord] = []
        self._selected_id: str | None = None
        self._loading = False

        self._build_ui()
        self.controller.session_ended.connect(lambda _session: self.refresh())
        self.refresh()

    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        page = QVBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(13)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(10)
        self.filter_control = SegmentedControl(self.FILTERS, self._filter)
        self.filter_control.changed.connect(self._on_filter_changed)
        toolbar.addWidget(self.filter_control)
        toolbar.addStretch(1)
        self.range_label = label("", object_name="TinyMuted")
        toolbar.addWidget(self.range_label)
        refresh_button = QPushButton("刷新")
        refresh_button.setObjectName("GhostButton")
        refresh_button.setIcon(svg_like_icon("refresh", theme.TEXT_SECONDARY, 14))
        refresh_button.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh_button.clicked.connect(self.refresh)
        toolbar.addWidget(refresh_button)
        page.addLayout(toolbar)

        # 期间概览
        summary_card = Card(margins=(20, 12, 20, 12), spacing=0)
        summary_card.setFixedHeight(92)
        summary_row = QHBoxLayout()
        summary_row.setContentsMargins(0, 2, 0, 2)
        summary_row.setSpacing(0)
        self.summary_sessions = MetricBlock("监测会话", "0", "次")
        self.summary_duration = MetricBlock("累计记录", "0 分钟")
        self.summary_avg = MetricBlock("平均心率", "--", "BPM")
        self.summary_range = MetricBlock("心率范围", "--", "BPM")
        for index, metric in enumerate(
            (
                self.summary_sessions,
                self.summary_duration,
                self.summary_avg,
                self.summary_range,
            )
        ):
            metric.value.setStyleSheet(f"color: {theme.TEXT}; font-size: 21px; font-weight: 650;")
            summary_row.addWidget(metric, 1)
            if index < 3:
                line = QFrame()
                line.setFixedWidth(1)
                line.setFixedHeight(36)
                line.setStyleSheet(f"background: {theme.BORDER};")
                summary_row.addWidget(line)
        summary_card.body.addLayout(summary_row)
        page.addWidget(summary_card)

        main = QHBoxLayout()
        main.setSpacing(15)

        # 会话列表
        list_card = Card(margins=(14, 14, 14, 10), spacing=8)
        list_card.setMinimumWidth(320)
        list_card.setMaximumWidth(370)
        list_header = QHBoxLayout()
        list_header.addWidget(label("监测会话", object_name="CardTitle"))
        list_header.addStretch(1)
        self.session_count = label("0 条", object_name="TinyMuted")
        list_header.addWidget(self.session_count)
        list_card.body.addLayout(list_header)
        self.list_stack = QStackedWidget()
        self.session_list = QListWidget()
        self.session_list.setSpacing(3)
        self.session_list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.session_list.currentRowChanged.connect(self._on_row_changed)
        self.list_stack.addWidget(self.session_list)
        empty_list = EmptyState(
            "这个时间段还没有记录",
            "完成一次心率监测后，记录会自动保存在本地。",
            icon_name="history",
        )
        self.list_stack.addWidget(empty_list)
        list_card.body.addWidget(self.list_stack, 1)
        main.addWidget(list_card, 0)

        # 详情
        detail_card = Card(margins=(20, 16, 20, 14), spacing=9)
        self.detail_stack = QStackedWidget()

        empty_detail = EmptyState(
            "选择左侧的一次监测",
            "这里会显示当次监测的每分钟心率曲线、统计和导出入口。",
            icon_name="pulse",
        )
        self.detail_stack.addWidget(empty_detail)

        detail = QWidget()
        detail_layout = QVBoxLayout(detail)
        detail_layout.setContentsMargins(0, 0, 0, 0)
        detail_layout.setSpacing(10)

        detail_header = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(3)
        self.detail_title = label("", object_name="CardTitle")
        titles.addWidget(self.detail_title)
        self.detail_meta = label("", object_name="MutedLabel")
        titles.addWidget(self.detail_meta)
        detail_header.addLayout(titles, 1)
        self.detail_badges = QHBoxLayout()
        self.detail_badges.setSpacing(6)
        detail_header.addLayout(self.detail_badges)
        self.export_button = primary_button("export", "导出本次 CSV")
        self.export_button.clicked.connect(self._export_selected)
        detail_header.addWidget(self.export_button, 0, Qt.AlignmentFlag.AlignTop)
        detail_layout.addLayout(detail_header)
        detail_layout.addWidget(divider())

        self.chart = HeartRateChart()
        self.chart.set_empty_text("这场监测没有可显示的分钟数据", "原始样本可能过少。")
        detail_layout.addWidget(self.chart, 1)

        metrics_row = QHBoxLayout()
        metrics_row.setContentsMargins(0, 2, 0, 0)
        metrics_row.setSpacing(0)
        self.d_avg = self._detail_metric("平均心率", "--", "BPM")
        self.d_max = self._detail_metric("最高心率", "--", "BPM")
        self.d_min = self._detail_metric("最低心率", "--", "BPM")
        self.d_samples = self._detail_metric("样本数", "0", "条")
        self.d_duration = self._detail_metric("时长", "00:00")
        for index, metric in enumerate(
            (self.d_avg, self.d_max, self.d_min, self.d_samples, self.d_duration)
        ):
            metrics_row.addWidget(metric, 1)
            if index < 4:
                line = QFrame()
                line.setFixedWidth(1)
                line.setFixedHeight(28)
                line.setStyleSheet(f"background: {theme.BORDER};")
                metrics_row.addWidget(line)
        detail_layout.addLayout(metrics_row)
        self.detail_note = label("", object_name="TinyMuted", wrap=True)
        detail_layout.addWidget(self.detail_note)
        self.detail_stack.addWidget(detail)
        detail_card.body.addWidget(self.detail_stack, 1)
        main.addWidget(detail_card, 1)
        page.addLayout(main, 1)

        self.filter_control.set_current(self._filter)

    def _detail_metric(self, caption: str, value: str, unit: str = "") -> MetricBlock:
        metric = MetricBlock(caption, value, unit)
        metric.value.setStyleSheet(f"color: {theme.TEXT}; font-size: 19px; font-weight: 650;")
        return metric

    # ------------------------------------------------------------------
    def _on_filter_changed(self, value: str) -> None:
        if value == self._filter:
            return
        self._filter = value
        self.refresh()

    def _range(self) -> tuple[datetime | None, datetime | None]:
        today = now_local().date()
        _, end = local_day_bounds(today)
        if self._filter == "today":
            start, _ = local_day_bounds(today)
            return start, end
        if self._filter == "7d":
            start, _ = local_day_bounds(today - timedelta(days=6))
            return start, end
        if self._filter == "30d":
            start, _ = local_day_bounds(today - timedelta(days=29))
            return start, end
        return None, None

    def refresh(self) -> None:
        """重新查询列表与概览；保留仍在范围内的选中项。"""

        self._loading = True
        start, end = self._range()
        try:
            sessions = self.database.list_sessions(start, end, limit=500)
        except Exception:
            sessions = []
        self._sessions = sessions
        self.session_list.clear()
        for session in sessions:
            item = QListWidgetItem()
            item.setSizeHint(QSize(0, 74))
            item.setData(Qt.ItemDataRole.UserRole, session.id)
            self.session_list.addItem(item)
            self.session_list.setItemWidget(item, _SessionRow(session))

        self.session_count.setText(f"{len(sessions)} 条")
        self.list_stack.setCurrentIndex(0 if sessions else 1)
        self._loading = False

        self._refresh_summary(start, end)
        self._update_range_label()

        if not sessions:
            self._selected_id = None
            self.detail_stack.setCurrentIndex(0)
            return

        selected_row = 0
        if self._selected_id:
            for index, session in enumerate(sessions):
                if session.id == self._selected_id:
                    selected_row = index
                    break
        self._loading = True
        self.session_list.setCurrentRow(selected_row)
        self._loading = False
        self._load_detail(sessions[selected_row])

    def _refresh_summary(self, start: datetime | None, end: datetime | None) -> None:
        if start is None or end is None:
            stats = self.database.stats()
            if stats.first_sample_at:
                start, _ = local_day_bounds(stats.first_sample_at.date())
                end = now_local() + timedelta(minutes=1)
            else:
                summary = PeriodSummary()
                self._set_summary(summary)
                return
        try:
            summary = self.database.period_summary(start, end)
        except Exception:
            summary = PeriodSummary()
        self._set_summary(summary)

    def _set_summary(self, summary: PeriodSummary) -> None:
        self.summary_sessions.set_value(str(summary.session_count))
        self.summary_duration.set_value(_duration_text(summary.active_seconds))
        self.summary_avg.set_value(
            f"{summary.avg_bpm:.0f}" if summary.avg_bpm is not None else "--"
        )
        self.summary_range.set_value(
            f"{summary.min_bpm}–{summary.max_bpm}"
            if summary.min_bpm is not None and summary.max_bpm is not None
            else "--"
        )

    def _update_range_label(self) -> None:
        today = date.today()
        if self._filter == "today":
            text = f"{today.month} 月 {today.day} 日"
        elif self._filter == "7d":
            start = today - timedelta(days=6)
            text = f"{start.month} 月 {start.day} 日 – {today.month} 月 {today.day} 日"
        elif self._filter == "30d":
            start = today - timedelta(days=29)
            text = f"{start.month} 月 {start.day} 日 – {today.month} 月 {today.day} 日"
        else:
            text = "全部历史数据"
        self.range_label.setText(text)

    def _on_row_changed(self, row: int) -> None:
        if self._loading or not (0 <= row < len(self._sessions)):
            return
        self._load_detail(self._sessions[row])

    def _load_detail(self, session: SessionRecord) -> None:
        self._selected_id = session.id
        self.detail_stack.setCurrentIndex(1)
        self.detail_title.setText(
            f"{session.started_at.strftime('%Y 年 %m 月 %d 日')} · "
            f"{session.started_at.strftime('%H:%M')} 开始"
        )
        source_text = "演示数据" if session.is_demo else "蓝牙心率"
        address = f" · {session.device_address}" if session.device_address else ""
        self.detail_meta.setText(
            f"{session.device_name}{address} · {source_text} · "
            f"{format_duration(session.duration_seconds)}"
        )
        while self.detail_badges.count():
            item = self.detail_badges.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if session.is_demo:
            self.detail_badges.addWidget(Badge("演示记录", theme.AMBER, theme.AMBER_SOFT))
        else:
            self.detail_badges.addWidget(Badge("BLE", theme.MINT, theme.MINT_SOFT))

        self.d_avg.set_value(f"{session.avg_bpm:.0f}" if session.avg_bpm is not None else "--")
        self.d_max.set_value(str(session.max_bpm) if session.max_bpm is not None else "--")
        self.d_min.set_value(str(session.min_bpm) if session.min_bpm is not None else "--")
        self.d_samples.set_value(str(session.sample_count))
        self.d_duration.set_value(_clock_duration(session.duration_seconds))

        try:
            end = session.ended_at or now_local()
            buckets = self.database.minute_buckets(
                session.started_at - timedelta(seconds=1),
                end + timedelta(seconds=2),
                session.id,
            )
            self.chart.set_buckets(buckets)
        except Exception:
            self.chart.set_buckets([])

        self.detail_note.setText(
            f"备注：{session.note}"
            if session.note
            else "所有数据均保存在本机。可导出 CSV 做进一步分析，或在「数据归档」创建完整快照。"
        )

    def focus_session(self, session_id: str) -> None:
        """从首屏“最近记录”跳转过来时，自动选择合适的时间范围。"""

        session = self.database.get_session(session_id)
        if session is None:
            self.refresh()
            return
        today = now_local().date()
        delta_days = (today - session.started_at.date()).days
        if delta_days <= 0:
            target = "today"
        elif delta_days < 7:
            target = "7d"
        elif delta_days < 30:
            target = "30d"
        else:
            target = "all"
        self._filter = target
        self.filter_control.set_current(target)
        self._selected_id = session_id
        self.refresh()

    def _export_selected(self) -> None:
        if not self._selected_id:
            return
        session = next((item for item in self._sessions if item.id == self._selected_id), None)
        if session is None:
            session = self.database.get_session(self._selected_id)
        if session is None:
            return
        safe_name = "".join(char for char in session.device_name if char.isalnum()) or "session"
        suggested = (
            self.paths.exports / f"{session.started_at.strftime('%Y%m%d-%H%M')}-{safe_name}.csv"
        )
        self.paths.exports.mkdir(parents=True, exist_ok=True)
        target, _filter = QFileDialog.getSaveFileName(
            self,
            "导出本次会话",
            str(suggested),
            "CSV 文件 (*.csv)",
        )
        if not target:
            return
        try:
            path = self.archive_service.export_session_csv(session, target)
        except Exception as exc:  # noqa: BLE001
            self.status_message.emit(f"导出失败：{exc}")
            return
        self.status_message.emit(f"已导出：{path.name}")

    def on_shown(self) -> None:
        self.refresh()


def _duration_text(seconds: int) -> str:
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds} 秒"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} 分钟"
    hours, remaining = divmod(minutes, 60)
    return f"{hours} 小时 {remaining:02d} 分"


def _clock_duration(seconds: int) -> str:
    hours, remainder = divmod(max(0, int(seconds)), 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _short_duration(seconds: int) -> str:
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds} 秒"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} 分钟"
    hours, remaining = divmod(minutes, 60)
    return f"{hours} 小时 {remaining:02d} 分"
