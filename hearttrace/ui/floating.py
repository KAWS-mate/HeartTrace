"""桌面悬浮心率窗。

无边框、半透明、可拖动、可置顶。它是主界面的补充，而不是独立进程；
所有数据来自同一个 ``MonitorController``，关闭浮窗不会影响记录。
"""

from __future__ import annotations

from collections import deque

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMenu,
    QVBoxLayout,
    QWidget,
)

from ..config import FLOATING_DEFAULT_SIZE, FLOATING_MAX_SIZE, FLOATING_MIN_SIZE, AppSettings
from ..domain import HeartSample, zone_for_bpm
from . import theme
from .icons import svg_like_icon
from .widgets import GraphicButton, HeartGlyph


class FloatingWindow(QWidget):
    """置顶实时心率浮窗。"""

    hide_requested = Signal()
    show_main_requested = Signal()
    quit_requested = Signal()
    position_changed = Signal(QPoint)
    size_changed = Signal(QSize)

    def __init__(self, settings: AppSettings, parent: QWidget | None = None):
        super().__init__(parent)
        self.settings = settings
        self._topmost_applied = settings.floating_always_on_top
        self._drag_origin: QPoint | None = None
        self._resize_edges: tuple[bool, bool, bool, bool] | None = None
        self._resize_start_geometry = QRect()
        self._resize_start_global = QPoint()
        self._applying_scale = False
        self._scale = 1.0
        self._recent_values: deque[int] = deque(maxlen=80)
        self._zone_color = QColor(theme.CORAL)
        self._zone_text_color = theme.FLOAT_DIM
        self._source_text_color = theme.FLOAT_DIM
        self._source_text = "等待数据"
        self.setWindowTitle("心迹 · 实时心率")
        self.setMinimumSize(*FLOATING_MIN_SIZE)
        self.setMaximumSize(*FLOATING_MAX_SIZE)
        width, height = settings.floating_size or FLOATING_DEFAULT_SIZE
        width = max(FLOATING_MIN_SIZE[0], min(FLOATING_MAX_SIZE[0], int(width)))
        height = max(FLOATING_MIN_SIZE[1], min(FLOATING_MAX_SIZE[1], int(height)))
        self.resize(width, height)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setMouseTracking(True)
        self.setWindowFlags(self._flags())
        self.setToolTip("拖动可移动 · 拖拽边缘调整大小 · 双击打开主界面")

        self._build_ui()
        self._apply_scale()
        self._apply_position(settings.floating_position)

    def _flags(self) -> Qt.WindowType:
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        if not self.settings.floating_always_on_top:
            flags &= ~Qt.WindowType.WindowStaysOnTopHint
        return flags

    def _build_ui(self) -> None:
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(13, 9, 12, 8)
        self._layout.setSpacing(1)

        self._header = QHBoxLayout()
        self._header.setSpacing(5)
        self._brand_icon = QLabel()
        self._brand_icon.setPixmap(svg_like_icon("pulse", theme.CORAL, 12).pixmap(12, 12))
        self._header.addWidget(self._brand_icon)
        self._brand = QLabel("心迹 · 实时")
        self._header.addWidget(self._brand)
        self._header.addStretch(1)
        self.source_label = QLabel("等待数据")
        self._header.addWidget(self.source_label)
        self.close_button = GraphicButton("close", "隐藏浮窗", self, size=20, color=theme.FLOAT_DIM)
        self.close_button.clicked.connect(self._hide_by_user)
        self._header.addWidget(self.close_button)
        self._layout.addLayout(self._header)

        self._main = QHBoxLayout()
        self._main.setSpacing(8)
        self.heart = HeartGlyph(theme.CORAL, 34)
        self._main.addWidget(self.heart, 0, Qt.AlignmentFlag.AlignVCenter)

        value_box = QVBoxLayout()
        value_box.setSpacing(0)
        self._value_line = QHBoxLayout()
        self._value_line.setSpacing(4)
        self.bpm_label = QLabel("--")
        self._unit = QLabel("BPM")
        self._value_line.addWidget(self.bpm_label, 0, Qt.AlignmentFlag.AlignBottom)
        self._value_line.addWidget(self._unit, 0, Qt.AlignmentFlag.AlignBottom)
        self._value_line.addStretch(1)
        value_box.addLayout(self._value_line)
        self.zone_label = QLabel("等待连接")
        value_box.addWidget(self.zone_label)
        self._main.addLayout(value_box, 1)
        self._layout.addLayout(self._main, 1)

        self._footer = QHBoxLayout()
        self._footer.setSpacing(4)
        self.status_dot = QLabel()
        self.status_dot.setFixedSize(4, 4)
        self.status_dot.setStyleSheet(f"background: {theme.FLOAT_DIM}; border-radius: 2px;")
        self._footer.addWidget(self.status_dot)
        self.status_label = QLabel("等待心率数据")
        self._footer.addWidget(self.status_label)
        self._footer.addStretch(1)
        self.range_label = QLabel("")
        self._footer.addWidget(self.range_label)
        self._layout.addLayout(self._footer)

        self._refresh_text_styles()

    # ------------------------------------------------------------------
    # 尺寸与缩放
    # ------------------------------------------------------------------
    @staticmethod
    def _px(base: float, scale: float, minimum: int = 7) -> int:
        return max(minimum, round(base * scale))

    def _apply_scale(self) -> None:
        """按窗口尺寸等比缩放内容，避免放大后只剩空白。"""

        if self._applying_scale or not hasattr(self, "_layout"):
            return
        self._applying_scale = True
        try:
            scale = max(
                0.78,
                min(
                    2.4,
                    min(
                        self.width() / FLOATING_DEFAULT_SIZE[0],
                        self.height() / FLOATING_DEFAULT_SIZE[1],
                    ),
                ),
            )
            self._scale = scale
            self._layout.setContentsMargins(
                round(13 * scale),
                round(9 * scale),
                round(12 * scale),
                round(8 * scale),
            )
            self._layout.setSpacing(max(1, round(scale)))
            self._header.setSpacing(max(3, round(5 * scale)))
            self._main.setSpacing(max(4, round(8 * scale)))
            self._value_line.setSpacing(max(2, round(4 * scale)))
            self._footer.setSpacing(max(3, round(4 * scale)))
            # 右下角留出缩放手柄的位置。
            self._footer.setContentsMargins(0, 0, max(10, round(13 * scale)), 0)

            icon_size = max(10, round(12 * scale))
            self._brand_icon.setPixmap(
                svg_like_icon("pulse", theme.CORAL, icon_size).pixmap(icon_size, icon_size)
            )
            self._brand_icon.setFixedSize(icon_size, icon_size)
            heart_size = max(24, round(34 * scale))
            self.heart.setFixedSize(heart_size, heart_size)
            close_size = max(16, round(20 * scale))
            self.close_button.setFixedSize(close_size, close_size)
            dot_size = max(3, round(4 * scale))
            self.status_dot.setFixedSize(dot_size, dot_size)
            self._unit.setContentsMargins(0, 0, 0, max(4, round(9 * scale)))
            self._refresh_text_styles()
        finally:
            self._applying_scale = False
        self.update()

    def _refresh_text_styles(self) -> None:
        scale = self._scale
        self._brand.setStyleSheet(
            f"color: {theme.FLOAT_MUTED}; font-size: {self._px(9, scale)}px; font-weight: 600;"
        )
        self.source_label.setStyleSheet(
            f"color: {self._source_text_color}; font-size: {self._px(8, scale)}px;"
            " font-weight: 600;"
        )
        self.bpm_label.setStyleSheet(
            f"color: {theme.FLOAT_TEXT}; font-size: {self._px(40, scale, 24)}px; font-weight: 700;"
        )
        self._unit.setStyleSheet(
            f"color: {theme.FLOAT_MUTED}; font-size: {self._px(8, scale)}px; font-weight: 600;"
        )
        self.zone_label.setStyleSheet(
            f"color: {self._zone_text_color}; font-size: {self._px(9, scale)}px; font-weight: 600;"
        )
        dim = f"color: {theme.FLOAT_DIM}; font-size: {self._px(8, scale)}px;"
        self.status_label.setStyleSheet(dim)
        self.range_label.setStyleSheet(dim)

    def reset_size(self) -> None:
        self.resize(*FLOATING_DEFAULT_SIZE)
        self.size_changed.emit(self.size())

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._apply_scale()

    # ------------------------------------------------------------------
    def update_reading(self, sample: HeartSample, max_heart_rate: int) -> None:
        zone = zone_for_bpm(sample.bpm, max_heart_rate)
        zone_color = theme.zone_color(zone.key)
        self._zone_color = QColor(zone_color)
        self.bpm_label.setText(str(sample.bpm))
        self.heart.set_bpm(sample.bpm, zone_color)
        self.zone_label.setText(f"{zone.name}区间")
        self._zone_text_color = zone_color
        self._recent_values.append(sample.bpm)
        if len(self._recent_values) >= 2:
            self.range_label.setText(f"{min(self._recent_values)}–{max(self._recent_values)}")
        self._source_text = "演示数据" if sample.source == "demo" else "蓝牙心率"
        self.source_label.setText(self._source_text)
        self._source_text_color = theme.AMBER if sample.source == "demo" else theme.MINT
        self.status_label.setText(f"{sample.timestamp.strftime('%H:%M:%S')} 更新 · 已记录")
        self.status_dot.setStyleSheet(f"background: {theme.MINT}; border-radius: 2px;")
        self._refresh_text_styles()
        self.update()

    def update_state(self, state_value: str, detail: str) -> None:
        mapping = {
            "connected": ("实时接收中", theme.MINT),
            "demo": ("演示数据生成中", theme.AMBER),
            "reconnecting": ("正在重新连接…", theme.AMBER),
            "connecting": ("正在连接设备…", theme.AMBER),
            "scanning": ("正在扫描设备…", theme.BLUE),
            "idle": ("等待连接设备", theme.FLOAT_DIM),
            "disconnected": ("连接已断开", theme.FLOAT_DIM),
        }
        text, color = mapping.get(state_value, ("等待连接设备", theme.FLOAT_DIM))
        self.status_label.setText(text)
        self.status_dot.setStyleSheet(f"background: {color}; border-radius: 2px;")
        if state_value in ("idle", "disconnected"):
            self.bpm_label.setText("--")
            self.heart.set_bpm(None)
            self.zone_label.setText("未连接")
            self._zone_text_color = theme.FLOAT_DIM
            self.source_label.setText("等待数据")
            self._source_text_color = theme.FLOAT_DIM
            self.range_label.setText("")
            self._recent_values.clear()
        elif detail and state_value in ("connecting", "reconnecting"):
            self.status_label.setText(detail)
        self._refresh_text_styles()
        self.update()

    def reset_for_session(self) -> None:
        self._recent_values.clear()
        self.range_label.setText("")

    def _hide_by_user(self) -> None:
        self.hide()
        self.hide_requested.emit()

    def toggle_from_menu(self) -> None:
        if self.isVisible():
            self.hide()
            self.hide_requested.emit()
        else:
            self.show()
            self.raise_()

    def set_always_on_top(self, enabled: bool) -> None:
        if self._topmost_applied == enabled:
            self.settings.floating_always_on_top = enabled
            return
        self._topmost_applied = enabled
        self.settings.floating_always_on_top = enabled
        was_visible = self.isVisible()
        position = self.pos()
        self.setWindowFlags(self._flags())
        self.move(position)
        if was_visible:
            self.show()
            self.raise_()

    # ------------------------------------------------------------------
    # 位置
    # ------------------------------------------------------------------
    def _apply_position(self, position: list[int] | None) -> None:
        if position and len(position) == 2:
            point = QPoint(int(position[0]), int(position[1]))
            if self._is_position_visible(point):
                self.move(point)
                return
        self._default_position()

    def _is_position_visible(self, point: QPoint) -> bool:
        target = QRectF(point.x(), point.y(), self.width(), self.height()).toRect()
        for screen in QApplication.screens():
            if screen.availableGeometry().intersects(target):
                return True
        return False

    def _default_position(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        self.move(
            area.right() - self.width() - 22,
            area.bottom() - self.height() - 22,
        )

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if not self._is_position_visible(self.pos()):
            self._default_position()
        self.raise_()

    # ------------------------------------------------------------------
    # 绘制
    # ------------------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        # 半透明顶层窗口每帧都从透明画布开始，避免残影累积。
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

        radius = max(14.0, min(24.0, 16.0 * self._scale))
        # 手绘软阴影（透明度很低，不破坏玻璃感）
        for index in range(3):
            shadow_rect = QRectF(
                3 + index,
                4 + index,
                self.width() - 6 - index * 2,
                self.height() - 8 - index * 2,
            )
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, max(5, theme.FLOAT_SHADOW_ALPHA - index * 6)))
            painter.drawRoundedRect(shadow_rect, radius, radius)

        panel = QRectF(3, 3, self.width() - 6, self.height() - 7)
        panel_path = QPainterPath()
        panel_path.addRoundedRect(panel, radius, radius)
        gradient = QLinearGradient(panel.topLeft(), panel.bottomRight())
        top = theme.FLOAT_TOP_RGB
        bottom = theme.FLOAT_BOTTOM_RGB
        gradient.setColorAt(0.0, QColor(*top, theme.FLOAT_TOP_ALPHA))
        gradient.setColorAt(0.55, QColor(*top, max(0, theme.FLOAT_TOP_ALPHA - 8)))
        gradient.setColorAt(1.0, QColor(*bottom, theme.FLOAT_BOTTOM_ALPHA))
        border_rgb = theme.FLOAT_BORDER_RGB
        painter.setPen(QPen(QColor(*border_rgb, theme.FLOAT_BORDER_ALPHA), 1))
        painter.setBrush(gradient)
        painter.drawRoundedRect(panel, radius, radius)

        # 微型心电图只在玻璃面板内部绘制。旧版的装饰光晕会溢出圆角，
        # 这里直接移除，保持小窗边缘干净。
        if len(self._recent_values) >= 2:
            values = list(self._recent_values)[-40:]
            low, high = min(values), max(values)
            span = max(1, high - low)
            path = QPainterPath()
            inset = float(max(8, round(15 * self._scale)))
            left = inset
            usable = self.width() - 2 * inset
            baseline = float(max(7, round(9 * self._scale)))
            amplitude = float(max(7, round(11 * self._scale)))
            for index, value in enumerate(values):
                x = left + usable * index / (len(values) - 1)
                y = panel.bottom() - baseline - ((value - low) / span) * amplitude
                if index == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)
            painter.save()
            painter.setClipPath(panel_path)
            pen = QPen(
                QColor(
                    self._zone_color.red(),
                    self._zone_color.green(),
                    self._zone_color.blue(),
                    theme.FLOAT_MICRO_ALPHA,
                ),
                1.0,
            )
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
            painter.restore()

        # 右下角的缩放提示，和边缘拖动热区一起让缩放可被发现。
        grip = QColor(theme.FLOAT_DIM)
        grip.setAlpha(85)
        grip_size = max(6.0, 9.0 * self._scale)
        grip_right = self.width() - max(7, round(8 * self._scale))
        grip_bottom = self.height() - max(7, round(8 * self._scale))
        painter.save()
        painter.setClipPath(panel_path)
        painter.setPen(QPen(grip, 1.0))
        for offset in (0.0, grip_size / 2, grip_size):
            painter.drawLine(
                QPointF(grip_right - grip_size + offset, grip_bottom),
                QPointF(grip_right, grip_bottom - grip_size + offset),
            )
        painter.restore()

    # ------------------------------------------------------------------
    # 拖动、缩放与菜单
    # ------------------------------------------------------------------
    def _resize_margin(self) -> int:
        return max(6, round(8 * self._scale))

    def _edges_at(self, point: QPoint) -> tuple[bool, bool, bool, bool] | None:
        """返回 (left, top, right, bottom)，不在边框热区时返回 None。"""

        margin = self._resize_margin()
        if not self.rect().contains(point):
            return None
        left = point.x() <= margin
        top = point.y() <= margin
        right = point.x() >= self.width() - margin - 1
        bottom = point.y() >= self.height() - margin - 1
        if left or top or right or bottom:
            return left, top, right, bottom

        # 圆角处的可见边界离窗口矩形角点更远，额外扩大三个角的抓取范围。
        # 右上角留给关闭按钮，不做扩展，避免抢走关闭点击。
        corner = max(margin + 4, round(16 * self._scale))
        if point.x() <= corner and point.y() <= corner:
            return True, True, False, False
        if point.x() <= corner and point.y() >= self.height() - corner - 1:
            return True, False, False, True
        if point.x() >= self.width() - corner - 1 and point.y() >= self.height() - corner - 1:
            return False, False, True, True
        return None

    @staticmethod
    def _cursor_for_edges(edges: tuple[bool, bool, bool, bool] | None):
        if edges is None:
            return Qt.CursorShape.OpenHandCursor
        left, top, right, bottom = edges
        if (left and top) or (right and bottom):
            return Qt.CursorShape.SizeFDiagCursor
        if (right and top) or (left and bottom):
            return Qt.CursorShape.SizeBDiagCursor
        if left or right:
            return Qt.CursorShape.SizeHorCursor
        return Qt.CursorShape.SizeVerCursor

    def _apply_cursor(self, point: QPoint) -> None:
        self.setCursor(self._cursor_for_edges(self._edges_at(point)))

    def _resize_to(self, global_point: QPoint) -> None:
        start = self._resize_start_geometry
        delta = global_point - self._resize_start_global
        left, top = start.left(), start.top()
        right, bottom = start.right(), start.bottom()
        min_width, max_width = self.minimumWidth(), self.maximumWidth()
        min_height, max_height = self.minimumHeight(), self.maximumHeight()
        drag_left, drag_top, drag_right, drag_bottom = self._resize_edges or (
            False,
            False,
            False,
            False,
        )
        if drag_left:
            left = min(start.left() + delta.x(), right - min_width + 1)
            left = max(left, right - max_width + 1)
        if drag_right:
            right = max(start.right() + delta.x(), left + min_width - 1)
            right = min(right, left + max_width - 1)
        if drag_top:
            top = min(start.top() + delta.y(), bottom - min_height + 1)
            top = max(top, bottom - max_height + 1)
        if drag_bottom:
            bottom = max(start.bottom() + delta.y(), top + min_height - 1)
            bottom = min(bottom, top + max_height - 1)
        self.setGeometry(left, top, right - left + 1, bottom - top + 1)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            point = event.position().toPoint()
            edges = self._edges_at(point)
            if edges is not None:
                self._drag_origin = None
                self._resize_edges = edges
                self._resize_start_geometry = self.geometry()
                self._resize_start_global = event.globalPosition().toPoint()
                self.setCursor(self._cursor_for_edges(edges))
                event.accept()
                return
            self._resize_edges = None
            self._drag_origin = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        buttons = event.buttons()
        if self._resize_edges is not None and buttons & Qt.MouseButton.LeftButton:
            self._resize_to(event.globalPosition().toPoint())
            event.accept()
            return
        if self._drag_origin is not None and buttons & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_origin)
            event.accept()
            return
        self._apply_cursor(event.position().toPoint())
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._resize_edges is not None:
            self._resize_edges = None
            self._apply_cursor(event.position().toPoint())
            self.size_changed.emit(self.size())
            self.position_changed.emit(self.pos())
            event.accept()
            return
        if self._drag_origin is not None:
            self._drag_origin = None
            self._apply_cursor(event.position().toPoint())
            self.position_changed.emit(self.pos())
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._resize_edges is None and self._drag_origin is None:
            self.unsetCursor()
        super().leaveEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            if self._edges_at(event.position().toPoint()) is not None:
                event.accept()
                return
            self.show_main_requested.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        menu = QMenu(self)
        menu.addAction("打开主界面", self.show_main_requested.emit)
        menu.addAction("恢复默认大小", self.reset_size)
        menu.addAction("隐藏浮窗", self._hide_by_user)
        menu.addSeparator()
        menu.addAction("退出心迹", self.quit_requested.emit)
        menu.exec(event.globalPos())
