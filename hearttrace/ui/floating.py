"""桌面悬浮心率窗。

无边框、半透明、可拖动、可置顶。它是主界面的补充，而不是独立进程；
所有数据来自同一个 ``MonitorController``，关闭浮窗不会影响记录。
"""

from __future__ import annotations

from collections import deque

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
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

from ..config import AppSettings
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

    def __init__(self, settings: AppSettings, parent: QWidget | None = None):
        super().__init__(parent)
        self.settings = settings
        self._topmost_applied = settings.floating_always_on_top
        self._drag_origin: QPoint | None = None
        self._recent_values: deque[int] = deque(maxlen=80)
        self._zone_color = QColor(theme.CORAL)
        self._source_text = "等待数据"
        self.setWindowTitle("心迹 · 实时心率")
        self.setFixedSize(274, 142)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowFlags(self._flags())
        self.setToolTip("拖动可移动位置 · 双击打开主界面")

        self._build_ui()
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
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 14, 11)
        layout.setSpacing(2)

        header = QHBoxLayout()
        header.setSpacing(6)
        brand_icon = QLabel()
        brand_icon.setPixmap(svg_like_icon("pulse", theme.CORAL, 14).pixmap(14, 14))
        header.addWidget(brand_icon)
        brand = QLabel("心迹 · 实时")
        brand.setStyleSheet(f"color: {theme.FLOAT_MUTED}; font-size: 10px; font-weight: 600;")
        header.addWidget(brand)
        header.addStretch(1)
        self.source_label = QLabel("等待数据")
        self.source_label.setStyleSheet(f"color: {theme.FLOAT_DIM}; font-size: 9px;")
        header.addWidget(self.source_label)
        close = GraphicButton("close", "隐藏浮窗", self, size=22, color=theme.FLOAT_DIM)
        close.clicked.connect(self._hide_by_user)
        header.addWidget(close)
        layout.addLayout(header)

        main = QHBoxLayout()
        main.setSpacing(10)
        self.heart = HeartGlyph(theme.CORAL, 40)
        main.addWidget(self.heart, 0, Qt.AlignmentFlag.AlignVCenter)

        value_box = QVBoxLayout()
        value_box.setSpacing(0)
        value_line = QHBoxLayout()
        value_line.setSpacing(5)
        self.bpm_label = QLabel("--")
        self.bpm_label.setStyleSheet(
            f"color: {theme.FLOAT_TEXT}; font-size: 47px; font-weight: 700;"
        )
        unit = QLabel("BPM")
        unit.setStyleSheet(f"color: {theme.FLOAT_MUTED}; font-size: 9px; font-weight: 600;")
        unit.setContentsMargins(0, 0, 0, 11)
        value_line.addWidget(self.bpm_label, 0, Qt.AlignmentFlag.AlignBottom)
        value_line.addWidget(unit, 0, Qt.AlignmentFlag.AlignBottom)
        value_line.addStretch(1)
        value_box.addLayout(value_line)
        self.zone_label = QLabel("等待连接")
        self.zone_label.setStyleSheet(f"color: {theme.FLOAT_DIM}; font-size: 10px;")
        value_box.addWidget(self.zone_label)
        main.addLayout(value_box, 1)
        layout.addLayout(main, 1)

        footer = QHBoxLayout()
        footer.setSpacing(5)
        self.status_dot = QLabel()
        self.status_dot.setFixedSize(5, 5)
        self.status_dot.setStyleSheet(f"background: {theme.FLOAT_DIM}; border-radius: 2px;")
        footer.addWidget(self.status_dot)
        self.status_label = QLabel("等待心率数据")
        self.status_label.setStyleSheet(f"color: {theme.FLOAT_DIM}; font-size: 9px;")
        footer.addWidget(self.status_label)
        footer.addStretch(1)
        self.range_label = QLabel("")
        self.range_label.setStyleSheet(f"color: {theme.FLOAT_DIM}; font-size: 9px;")
        footer.addWidget(self.range_label)
        layout.addLayout(footer)

    # ------------------------------------------------------------------
    def update_reading(self, sample: HeartSample, max_heart_rate: int) -> None:
        zone = zone_for_bpm(sample.bpm, max_heart_rate)
        zone_color = theme.zone_color(zone.key)
        self._zone_color = QColor(zone_color)
        self.bpm_label.setText(str(sample.bpm))
        self.heart.set_bpm(sample.bpm, zone_color)
        self.zone_label.setText(f"{zone.name}区间")
        self.zone_label.setStyleSheet(f"color: {zone_color}; font-size: 10px; font-weight: 600;")
        self._recent_values.append(sample.bpm)
        if len(self._recent_values) >= 2:
            self.range_label.setText(f"{min(self._recent_values)}–{max(self._recent_values)}")
        self._source_text = "演示数据" if sample.source == "demo" else "蓝牙心率"
        self.source_label.setText(self._source_text)
        self.source_label.setStyleSheet(
            f"color: {theme.AMBER if sample.source == 'demo' else theme.MINT};"
            "font-size: 9px; font-weight: 600;"
        )
        self.status_label.setText(f"{sample.timestamp.strftime('%H:%M:%S')} 更新 · 已记录")
        self.status_label.setStyleSheet(f"color: {theme.FLOAT_DIM}; font-size: 9px;")
        self.status_dot.setStyleSheet(f"background: {theme.MINT}; border-radius: 2px;")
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
        self.status_label.setStyleSheet(f"color: {theme.FLOAT_DIM}; font-size: 9px;")
        self.status_dot.setStyleSheet(f"background: {color}; border-radius: 2px;")
        if state_value in ("idle", "disconnected"):
            self.bpm_label.setText("--")
            self.heart.set_bpm(None)
            self.zone_label.setText("未连接")
            self.zone_label.setStyleSheet(f"color: {theme.FLOAT_DIM}; font-size: 10px;")
            self.source_label.setText("等待数据")
            self.range_label.setText("")
            self._recent_values.clear()
        elif detail and state_value in ("connecting", "reconnecting"):
            self.status_label.setText(detail)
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

        # 手绘软阴影（透明度很低，不破坏玻璃感）
        for index in range(3):
            shadow_rect = QRectF(
                4 + index,
                5 + index,
                self.width() - 8 - index * 2,
                self.height() - 9 - index * 2,
            )
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, max(6, theme.FLOAT_SHADOW_ALPHA - index * 7)))
            painter.drawRoundedRect(shadow_rect, 19, 19)

        panel = QRectF(4, 4, self.width() - 8, self.height() - 9)
        gradient = QLinearGradient(panel.topLeft(), panel.bottomRight())
        top = theme.FLOAT_TOP_RGB
        bottom = theme.FLOAT_BOTTOM_RGB
        gradient.setColorAt(0.0, QColor(*top, theme.FLOAT_TOP_ALPHA))
        gradient.setColorAt(0.55, QColor(*top, max(0, theme.FLOAT_TOP_ALPHA - 8)))
        gradient.setColorAt(1.0, QColor(*bottom, theme.FLOAT_BOTTOM_ALPHA))
        border_rgb = theme.FLOAT_BORDER_RGB
        painter.setPen(QPen(QColor(*border_rgb, theme.FLOAT_BORDER_ALPHA), 1))
        painter.setBrush(gradient)
        painter.drawRoundedRect(panel, 18, 18)

        # 顶部一束极淡的区间色光晕
        glow_color = QColor(self._zone_color)
        glow_color.setAlpha(theme.FLOAT_GLOW_ALPHA)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow_color)
        painter.drawEllipse(QRectF(self.width() - 120, -38, 120, 80))

        # 背景微型心电图
        if len(self._recent_values) >= 2:
            values = list(self._recent_values)[-40:]
            low, high = min(values), max(values)
            span = max(1, high - low)
            path = QPainterPath()
            left = 18.0
            usable = self.width() - 36
            for index, value in enumerate(values):
                x = left + usable * index / (len(values) - 1)
                y = panel.bottom() - 10 - ((value - low) / span) * 14
                if index == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)
            pen = QPen(
                QColor(
                    self._zone_color.red(),
                    self._zone_color.green(),
                    self._zone_color.blue(),
                    theme.FLOAT_MICRO_ALPHA,
                ),
                1.2,
            )
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)

    # ------------------------------------------------------------------
    # 拖动与菜单
    # ------------------------------------------------------------------
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_origin = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_origin and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_origin)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._drag_origin is not None:
            self._drag_origin = None
            self.position_changed.emit(self.pos())
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.show_main_requested.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        menu = QMenu(self)
        menu.addAction("打开主界面", self.show_main_requested.emit)
        menu.addAction("隐藏浮窗", self._hide_by_user)
        menu.addSeparator()
        menu.addAction("退出心迹", self.quit_requested.emit)
        menu.exec(event.globalPos())
