"""手绘心率折线图。

使用 QPainter 而不依赖 matplotlib/pyqtgraph，原因：
- 依赖更少，打包更小，启动更快；
- 完全控制与深色 UI 一致的字体、颜色、间距和悬浮提示；
- 数据量仅为分钟聚合点（通常 < 240），重绘成本极低。

图表展示每分钟平均心率，浅色区域表示该分钟内的最低~最高范围；
鼠标移动时会显示该分钟的数据气泡。
"""

from __future__ import annotations

from datetime import datetime, timedelta

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import QToolTip, QWidget

from ..domain import MinuteBucket
from . import theme


class HeartRateChart(QWidget):
    """分钟心率趋势图。"""

    PADDING_LEFT = 45
    PADDING_RIGHT = 19
    PADDING_TOP = 19
    PADDING_BOTTOM = 30

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMinimumHeight(210)
        self.setMinimumWidth(300)
        self.setMouseTracking(True)
        self.setSizePolicy(self.sizePolicy().horizontalPolicy(), self.sizePolicy().verticalPolicy())
        self._buckets: list[MinuteBucket] = []
        self._hover_index: int | None = None
        self._x_start: datetime | None = None
        self._x_end: datetime | None = None
        self._empty_title = "等待心率数据"
        self._empty_subtitle = "连接手表或开启演示模式后，曲线将按分钟自动生成"
        self._accent = QColor(theme.CORAL)

    # ------------------------------------------------------------------
    # 数据
    # ------------------------------------------------------------------
    def set_buckets(
        self,
        buckets: list[MinuteBucket],
        *,
        x_start: datetime | None = None,
        x_end: datetime | None = None,
    ) -> None:
        self._buckets = sorted(buckets, key=lambda bucket: bucket.minute)
        if self._buckets:
            if x_start is None:
                x_start = self._buckets[0].minute - timedelta(seconds=30)
            if x_end is None:
                x_end = self._buckets[-1].minute + timedelta(seconds=90)
            if x_end <= x_start:
                x_end = x_start + timedelta(minutes=2)
            self._x_start, self._x_end = x_start, x_end
        else:
            self._x_start = self._x_end = None
        self._hover_index = None
        self.update()

    def set_empty_text(self, title: str, subtitle: str) -> None:
        self._empty_title = title
        self._empty_subtitle = subtitle
        self.update()

    def has_data(self) -> bool:
        return bool(self._buckets)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(640, 260)

    # ------------------------------------------------------------------
    # 坐标
    # ------------------------------------------------------------------
    def _plot_rect(self) -> QRectF:
        return QRectF(
            self.PADDING_LEFT,
            self.PADDING_TOP,
            max(10.0, self.width() - self.PADDING_LEFT - self.PADDING_RIGHT),
            max(10.0, self.height() - self.PADDING_TOP - self.PADDING_BOTTOM),
        )

    def _y_range(self) -> tuple[int, int]:
        if not self._buckets:
            return 50, 150
        low = min(bucket.min_bpm for bucket in self._buckets)
        high = max(bucket.max_bpm for bucket in self._buckets)
        low = max(30, int((low - 12) // 10) * 10)
        high = min(230, int((high + 12 + 9) // 10) * 10)
        if high - low < 40:
            center = (high + low) / 2
            low = max(30, int(center - 20))
            high = min(230, low + 40)
        return low, high

    def _point_coords(self, plot: QRectF) -> list[QPointF]:
        if not self._buckets or not self._x_start or not self._x_end:
            return []
        span = max(1.0, (self._x_end - self._x_start).total_seconds())
        low, high = self._y_range()
        span_y = max(1, high - low)
        points: list[QPointF] = []
        for bucket in self._buckets:
            elapsed = (bucket.minute - self._x_start).total_seconds()
            x = plot.left() + (elapsed / span) * plot.width()
            y = plot.bottom() - ((bucket.avg_bpm - low) / span_y) * plot.height()
            points.append(QPointF(x, y))
        return points

    def _x_for_time(self, value: datetime, plot: QRectF) -> float:
        assert self._x_start is not None and self._x_end is not None
        span = max(1.0, (self._x_end - self._x_start).total_seconds())
        return plot.left() + ((value - self._x_start).total_seconds() / span) * plot.width()

    # ------------------------------------------------------------------
    # 绘制
    # ------------------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            plot = self._plot_rect()
            low, high = self._y_range()
            self._paint_grid(painter, plot, low, high)
            if not self._buckets:
                self._paint_empty(painter, plot)
                return
            self._paint_band(painter, plot, low, high)
            self._paint_area(painter, plot)
            self._paint_line(painter, plot)
            self._paint_latest(painter, plot)
            if self._hover_index is not None:
                self._paint_hover(painter, plot)
        finally:
            painter.end()

    def _paint_grid(self, painter: QPainter, plot: QRectF, low: int, high: int) -> None:
        grid_pen = QPen(QColor(theme.BORDER), 1)
        grid_pen.setStyle(Qt.PenStyle.SolidLine)
        painter.setPen(grid_pen)
        divisions = 4
        font = QFont(self.font())
        font.setPixelSize(10)
        painter.setFont(font)
        for index in range(divisions + 1):
            ratio = index / divisions
            y = plot.bottom() - ratio * plot.height()
            painter.setPen(QPen(QColor(theme.BORDER), 1))
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            value = round(low + ratio * (high - low))
            painter.setPen(QColor(theme.TEXT_DIM))
            painter.drawText(
                QRectF(0, y - 8, self.PADDING_LEFT - 10, 16),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                str(value),
            )

        # X 轴时间刻度：根据跨度自动选择 5~7 个位置，并对齐整分钟。
        # 空状态还没有 x 范围，使用以当前时刻结尾的 10 分钟占位刻度。
        if self._x_start is None or self._x_end is None:
            end = datetime.now().astimezone().replace(second=0, microsecond=0)
            x_start = end - timedelta(minutes=10)
            x_end = end
        else:
            x_start, x_end = self._x_start, self._x_end
        total_minutes = max(1.0, (x_end - x_start).total_seconds() / 60)
        ticks = 5 if total_minutes <= 45 else 6
        metrics = QFontMetrics(font)
        for index in range(ticks + 1):
            ratio = index / ticks
            x = plot.left() + ratio * plot.width()
            moment = x_start + (x_end - x_start) * ratio
            text = moment.strftime("%H:%M")
            text_width = metrics.horizontalAdvance(text)
            x_left = min(max(2.0, x - text_width / 2), self.width() - text_width - 2)
            painter.setPen(QColor(theme.TEXT_DIM))
            painter.drawText(
                QRectF(x_left, plot.bottom() + 9, text_width + 2, 16),
                Qt.AlignmentFlag.AlignCenter,
                text,
            )

        # “bpm”小标识
        font.setPixelSize(9)
        painter.setFont(font)
        painter.setPen(QColor(theme.TEXT_DIM))
        painter.drawText(
            QRectF(4, 0, 40, 14),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "BPM",
        )

    def _band_polygon(self, plot: QRectF, low: int, high: int) -> QPainterPath:
        assert self._x_start is not None and self._x_end is not None
        span = max(1.0, (self._x_end - self._x_start).total_seconds())
        span_y = max(1, high - low)
        upper: list[QPointF] = []
        lower: list[QPointF] = []
        for bucket in self._buckets:
            x = (
                plot.left()
                + ((bucket.minute - self._x_start).total_seconds() / span) * plot.width()
            )
            upper.append(
                QPointF(x, plot.bottom() - ((bucket.max_bpm - low) / span_y) * plot.height())
            )
            lower.append(
                QPointF(x, plot.bottom() - ((bucket.min_bpm - low) / span_y) * plot.height())
            )
        path = QPainterPath(upper[0])
        for point in upper[1:]:
            path.lineTo(point)
        for point in reversed(lower):
            path.lineTo(point)
        path.closeSubpath()
        return path

    def _paint_band(self, painter: QPainter, plot: QRectF, low: int, high: int) -> None:
        painter.save()
        painter.setClipRect(plot.adjusted(0, 0, 0, 1))
        fill = QColor(self._accent)
        fill.setAlpha(18)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawPath(self._band_polygon(plot, low, high))
        painter.restore()

    def _smooth_path(self, points: list[QPointF]) -> QPainterPath:
        path = QPainterPath(points[0])
        if len(points) == 1:
            return path
        for index in range(len(points) - 1):
            p0 = points[max(0, index - 1)]
            p1 = points[index]
            p2 = points[index + 1]
            p3 = points[min(len(points) - 1, index + 2)]
            c1 = QPointF(
                p1.x() + (p2.x() - p0.x()) / 6.0,
                p1.y() + (p2.y() - p0.y()) / 6.0,
            )
            c2 = QPointF(
                p2.x() - (p3.x() - p1.x()) / 6.0,
                p2.y() - (p3.y() - p1.y()) / 6.0,
            )
            path.cubicTo(c1, c2, p2)
        return path

    def _paint_area(self, painter: QPainter, plot: QRectF) -> None:
        points = self._point_coords(plot)
        if len(points) < 2:
            return
        painter.save()
        painter.setClipRect(plot.adjusted(0, 0, 0, 1))
        line = self._smooth_path(points)
        area = QPainterPath(line)
        area.lineTo(points[-1].x(), plot.bottom())
        area.lineTo(points[0].x(), plot.bottom())
        area.closeSubpath()
        gradient = QLinearGradient(0, plot.top(), 0, plot.bottom())
        top = QColor(self._accent)
        top.setAlpha(58)
        bottom = QColor(self._accent)
        bottom.setAlpha(0)
        gradient.setColorAt(0.0, top)
        gradient.setColorAt(1.0, bottom)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawPath(area)
        painter.restore()

    def _paint_line(self, painter: QPainter, plot: QRectF) -> None:
        points = self._point_coords(plot)
        if not points:
            return
        painter.save()
        painter.setClipRect(plot.adjusted(-2, -2, 2, 2))
        path = self._smooth_path(points)
        if len(points) == 1:
            # 单点没有折线：画一个小圆点即可。
            painter.setPen(QPen(QColor(self._accent), 3))
            painter.drawPoint(points[0])
        else:
            pen = QPen(QColor(self._accent), 2.4)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
        painter.restore()

    def _paint_latest(self, painter: QPainter, plot: QRectF) -> None:
        points = self._point_coords(plot)
        if not points:
            return
        latest = points[-1]
        glow = QColor(self._accent)
        glow.setAlpha(35)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(latest, 8, 8)
        painter.setPen(QPen(QColor(self._accent), 2))
        painter.setBrush(QColor(theme.SURFACE))
        painter.drawEllipse(latest, 4.2, 4.2)

    def _paint_hover(self, painter: QPainter, plot: QRectF) -> None:
        if self._hover_index is None or not (0 <= self._hover_index < len(self._buckets)):
            return
        points = self._point_coords(plot)
        bucket = self._buckets[self._hover_index]
        point = points[self._hover_index]

        guide = QColor(theme.BORDER_STRONG)
        guide.setAlpha(180)
        painter.setPen(QPen(guide, 1, Qt.PenStyle.DashLine))
        painter.drawLine(QPointF(point.x(), plot.top()), QPointF(point.x(), plot.bottom()))
        painter.setPen(QPen(QColor(self._accent), 2))
        painter.setBrush(QColor(theme.SURFACE))
        painter.drawEllipse(point, 4.5, 4.5)

        font = QFont(self.font())
        font.setPixelSize(11)
        title_font = QFont(font)
        title_font.setWeight(QFont.Weight.DemiBold)
        box_width = 162.0
        box_height = 52.0
        x = point.x() - box_width / 2
        x = max(plot.left() - 4, min(x, plot.right() - box_width + 4))
        y = point.y() - box_height - 13
        if y < 3:
            y = point.y() + 13
        box = QRectF(x, y, box_width, box_height)

        background = QColor(theme.SURFACE_SOFT)
        background.setAlpha(246)
        border = QColor(theme.BORDER_STRONG)
        painter.setPen(QPen(border, 1))
        painter.setBrush(background)
        painter.drawRoundedRect(box, 8, 8)

        painter.setFont(title_font)
        painter.setPen(QColor(theme.TEXT))
        painter.drawText(
            box.adjusted(11, 7, -10, -27),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"{bucket.minute.strftime('%H:%M')}  ·  {bucket.avg_bpm:.0f} BPM",
        )
        font.setWeight(QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor(theme.TEXT_MUTED))
        painter.drawText(
            box.adjusted(11, 26, -10, -7),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"区间 {bucket.min_bpm}–{bucket.max_bpm} · {bucket.sample_count} 个样本",
        )

    def _paint_empty(self, painter: QPainter, plot: QRectF) -> None:
        # 空状态只补中心提示；网格已由 paintEvent 绘制，避免重复。
        center = plot.center()

        path = QPainterPath(QPointF(center.x() - 56, center.y() - 14))
        for point in (
            (center.x() - 31, center.y() - 14),
            (center.x() - 20, center.y() - 32),
            (center.x() - 3, center.y() + 8),
            (center.x() + 10, center.y() - 22),
            (center.x() + 21, center.y() - 14),
            (center.x() + 56, center.y() - 14),
        ):
            path.lineTo(QPointF(*point))
        pen = QPen(QColor(theme.TEXT_DIM), 1.5)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

        font = QFont(self.font())
        font.setPixelSize(13)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(theme.TEXT_SECONDARY))
        painter.drawText(
            QRectF(plot.left(), center.y() + 18, plot.width(), 22),
            Qt.AlignmentFlag.AlignHCenter,
            self._empty_title,
        )
        font.setPixelSize(10)
        font.setWeight(QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor(theme.TEXT_MUTED))
        painter.drawText(
            QRectF(plot.left(), center.y() + 41, plot.width(), 20),
            Qt.AlignmentFlag.AlignHCenter,
            self._empty_subtitle,
        )

    # ------------------------------------------------------------------
    # 交互
    # ------------------------------------------------------------------
    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if not self._buckets:
            return
        plot = self._plot_rect()
        position = event.position()
        if not plot.adjusted(-10, 0, 10, 0).contains(position):
            if self._hover_index is not None:
                self._hover_index = None
                self.update()
            return
        points = self._point_coords(plot)
        nearest = min(
            range(len(points)),
            key=lambda index: abs(points[index].x() - position.x()),
        )
        if nearest != self._hover_index:
            self._hover_index = nearest
            self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._hover_index is not None:
            self._hover_index = None
            self.update()
        super().leaveEvent(event)

    def hideEvent(self, event) -> None:  # noqa: N802
        QToolTip.hideText()
        super().hideEvent(event)
