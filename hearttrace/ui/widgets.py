"""可复用界面控件：卡片、状态胶囊、动画心形、开关、分段选择器等。

这些控件不访问数据库或蓝牙，只负责展示与交互，方便独立调试和复用。
"""

from __future__ import annotations

from collections.abc import Iterable

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QEvent,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QButtonGroup,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .icons import heart_path, svg_like_icon


# ---------------------------------------------------------------------------
# 基础布局组件
# ---------------------------------------------------------------------------
class Card(QFrame):
    """带统一圆角/描边的内容卡片。"""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        margins: tuple[int, int, int, int] = (20, 18, 20, 18),
        spacing: int = 12,
        variant: str = "true",
    ):
        super().__init__(parent)
        self.setProperty("card", variant)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*margins)
        layout.setSpacing(spacing)
        self.body = layout


class FlatCard(QFrame):
    """次级信息的浅色卡片。"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setProperty("card", "soft")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(14, 12, 14, 12)
        self.body.setSpacing(7)


def divider() -> QFrame:
    line = QFrame()
    line.setProperty("role", "divider")
    line.setFixedHeight(1)
    return line


def label(
    text: str = "",
    *,
    object_name: str = "",
    color: str | None = None,
    size: int | None = None,
    weight: int | None = None,
    wrap: bool = False,
) -> QLabel:
    """创建标签的统一入口，避免重复样式设置。"""

    widget = QLabel(text)
    if object_name:
        widget.setObjectName(object_name)
    if wrap:
        widget.setWordWrap(True)
    if color or size or weight:
        font = widget.font()
        if size:
            font.setPixelSize(size)
        if weight:
            font.setWeight(QFont.Weight(weight))
        widget.setFont(font)
    if color:
        widget.setStyleSheet(f"color: {color};")
    return widget


def icon_button(
    icon_name: str,
    tooltip: str,
    *,
    color: str | None = None,
    size: int = 18,
    button_size: int = 34,
) -> QPushButton:
    button = QPushButton()
    button.setObjectName("IconButton")
    button.setIcon(svg_like_icon(icon_name, color or theme.TEXT_SECONDARY, size))
    button.setIconSize(QSize(size, size))
    button.setFixedSize(button_size, button_size)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setToolTip(tooltip)
    return button


def text_button(icon_name: str, text: str, object_name: str = "SecondaryButton") -> QPushButton:
    button = QPushButton(text)
    button.setObjectName(object_name)
    button.setIcon(svg_like_icon(icon_name, theme.TEXT, 16))
    button.setIconSize(QSize(16, 16))
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


def primary_button(icon_name: str | None, text: str) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName("PrimaryButton")
    if icon_name:
        button.setIcon(svg_like_icon(icon_name, theme.ON_ACCENT, 16))
        button.setIconSize(QSize(16, 16))
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


class Badge(QLabel):
    """小型状态徽标，如“蓝牙”“演示”“有氧区间”。"""

    def __init__(
        self,
        text: str,
        color: str | None = None,
        background: str | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedHeight(22)
        self._apply(color or theme.TEXT_SECONDARY, background or theme.SURFACE_SOFT)

    def _apply(self, color: str, background: str) -> None:
        self.setStyleSheet(
            "QLabel {"
            f"color: {color}; background: {background};"
            f"border: 1px solid {theme.WEAK_BORDER};"
            "border-radius: 6px; padding: 0 8px; font-size: 10px; font-weight: 600;"
            "}"
        )

    def set_tone(self, color: str, background: str) -> None:
        self._apply(color, background)


class MetricBlock(QWidget):
    """“指标数字 + 单位 + 描述”的纵向小单元。"""

    def __init__(
        self,
        caption: str,
        value: str = "--",
        unit: str = "",
        *,
        accent: str | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        self.caption = label(caption, object_name="MetricCaption")
        value_row = QHBoxLayout()
        value_row.setContentsMargins(0, 0, 0, 0)
        value_row.setSpacing(4)
        self.value = label(value, object_name="MetricValue")
        if accent:
            self.value.setStyleSheet(f"color: {accent};")
        self.unit = label(unit, object_name="MetricUnit")
        self.unit.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
        self.unit.setContentsMargins(0, 0, 0, 4)
        value_row.addWidget(self.value, 0, Qt.AlignmentFlag.AlignLeft)
        value_row.addWidget(self.unit, 0, Qt.AlignmentFlag.AlignLeft)
        value_row.addStretch(1)
        layout.addWidget(self.caption)
        layout.addLayout(value_row)

    def set_value(self, value: str, unit: str | None = None) -> None:
        self.value.setText(value)
        if unit is not None:
            self.unit.setText(unit)


# ---------------------------------------------------------------------------
# 状态胶囊
# ---------------------------------------------------------------------------
class StatusPill(QWidget):
    """彩色圆点 + 文本的在线状态胶囊。"""

    def __init__(
        self,
        text: str = "未连接",
        color: str | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self._text = text
        self._color = QColor(color or theme.TEXT_MUTED)
        self.setFixedHeight(28)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._update_width()

    def _update_width(self) -> None:
        metrics = QFontMetrics(self.font())
        width = metrics.horizontalAdvance(self._text) + 29
        self.setFixedWidth(max(73, width))

    def set_status(self, text: str, color: str) -> None:
        changed = text != self._text
        self._text = text
        self._color = QColor(color)
        if changed:
            self._update_width()
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        background = QColor(self._color)
        background.setAlpha(23)
        border = QColor(self._color)
        border.setAlpha(65)
        painter.setPen(QPen(border, 1))
        painter.setBrush(background)
        painter.drawRoundedRect(rect, 14, 14)

        dot_rect = QRectF(11, self.height() / 2 - 3, 6, 6)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._color)
        painter.drawEllipse(dot_rect)

        painter.setPen(QColor(theme.TEXT_SECONDARY))
        font = self.font()
        font.setPixelSize(11)
        font.setWeight(QFont.Weight.Medium)
        painter.setFont(font)
        painter.drawText(
            QRectF(23, 0, self.width() - 28, self.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self._text,
        )


# ---------------------------------------------------------------------------
# 动画心形
# ---------------------------------------------------------------------------
class HeartGlyph(QWidget):
    """浮窗与详情页使用的小心形，按心率节奏缩放。"""

    def __init__(
        self,
        color: str | None = None,
        size: int = 42,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self._color = QColor(color or theme.CORAL)
        self._scale = 1.0
        self._bpm = 0
        self.setFixedSize(size, size)
        self._animation = QPropertyAnimation(self, b"beat_scale", self)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.setDuration(520)

    def _get_beat_scale(self) -> float:
        return self._scale

    def _set_beat_scale(self, value: float) -> None:
        self._scale = float(value)
        self.update()

    beat_scale = Property(float, _get_beat_scale, _set_beat_scale)

    def set_bpm(self, bpm: int | None, color: str | None = None) -> None:
        if color:
            self._color = QColor(color)
        self._bpm = bpm or 0
        if self._bpm:
            duration = int(max(280, min(900, 55_000 / max(45, self._bpm))))
            self._animation.stop()
            self._animation.setDuration(duration)
            self._animation.setStartValue(1.18)
            self._animation.setEndValue(1.0)
            self._animation.start()
        else:
            self._scale = 1.0
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if self._bpm:
            glow = QRadialGradient(self.rect().center(), self.width() * 0.52)
            glow.setColorAt(
                0.0, QColor(self._color.red(), self._color.green(), self._color.blue(), 55)
            )
            glow.setColorAt(
                1.0, QColor(self._color.red(), self._color.green(), self._color.blue(), 0)
            )
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(glow)
            painter.drawEllipse(self.rect())

        painter.translate(self.width() / 2, self.height() / 2)
        painter.scale(self._scale, self._scale)
        painter.translate(-self.width() / 2, -self.height() / 2)
        padding = self.width() * 0.12
        path = heart_path(
            QRectF(
                padding, padding * 1.2, self.width() - 2 * padding, self.height() - 2.1 * padding
            )
        )
        gradient = QLinearGradient(0, padding, 0, self.height() - padding)
        gradient.setColorAt(0, self._color.lighter(125))
        gradient.setColorAt(1, self._color.darker(112))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawPath(path)


class HeartOrb(QWidget):
    """首屏的实时心率环：刻度、进度弧、心形和轻微呼吸光。"""

    def __init__(self, size: int = 166, parent: QWidget | None = None):
        super().__init__(parent)
        self._bpm = 0
        self._color = QColor(theme.CORAL)
        self._scale = 1.0
        self._progress = 0.0
        self.setFixedSize(size, size)
        self._animation = QPropertyAnimation(self, b"beat_scale", self)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._progress_anim = QPropertyAnimation(self, b"progress_value", self)
        self._progress_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._progress_anim.setDuration(650)

    def _get_beat_scale(self) -> float:
        return self._scale

    def _set_beat_scale(self, value: float) -> None:
        self._scale = float(value)
        self.update()

    beat_scale = Property(float, _get_beat_scale, _set_beat_scale)

    def _get_progress(self) -> float:
        return self._progress

    def _set_progress(self, value: float) -> None:
        self._progress = float(value)
        self.update()

    progress_value = Property(float, _get_progress, _set_progress)

    def set_bpm(self, bpm: int | None, color: str | None = None) -> None:
        if color:
            self._color = QColor(color)
        valid = bpm if bpm and bpm > 0 else 0
        self._bpm = valid
        if valid:
            target = max(0.08, min(1.0, valid / 190))
            self._progress_anim.stop()
            self._progress_anim.setStartValue(self._progress)
            self._progress_anim.setEndValue(target)
            self._progress_anim.start()

            duration = int(max(300, min(900, 58_000 / max(45, valid))))
            self._animation.stop()
            self._animation.setDuration(duration)
            self._animation.setStartValue(1.16)
            self._animation.setEndValue(1.0)
            self._animation.start()
        else:
            self._progress_anim.stop()
            self._progress_anim.setStartValue(self._progress)
            self._progress_anim.setEndValue(0.0)
            self._progress_anim.start()
            self._scale = 1.0
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        size = min(self.width(), self.height())
        center = QPointF(self.width() / 2, self.height() / 2)
        radius = size / 2 - 7

        # 柔和底色
        glow = QRadialGradient(center, radius)
        glow.setColorAt(
            0.0,
            QColor(
                self._color.red(), self._color.green(), self._color.blue(), 38 if self._bpm else 16
            ),
        )
        glow.setColorAt(0.62, QColor(15, 23, 32, 0))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(center, radius, radius)

        # 刻度环：每 3 度一条，整点更亮。
        painter.save()
        painter.translate(center)
        for index in range(72):
            angle = index * 5
            strong = index % 6 == 0
            tick_color = QColor(theme.TEXT_MUTED)
            tick_color.setAlpha(80 if strong else 34)
            painter.setPen(QPen(tick_color, 1))
            painter.save()
            painter.rotate(angle)
            length = 6 if strong else 3
            painter.drawLine(QPointF(radius - length, 0), QPointF(radius, 0))
            painter.restore()
        painter.restore()

        ring_rect = QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2)
        track = QColor(theme.BORDER_STRONG)
        track.setAlpha(150)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(track, 2))
        painter.drawEllipse(ring_rect)

        if self._progress > 0:
            arc_pen = QPen(self._color, 2.6)
            arc_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(arc_pen)
            painter.drawArc(
                ring_rect,
                90 * 16,
                int(-self._progress * 300 * 16),
            )

        inner_radius = radius - 20
        inner = QRadialGradient(center, inner_radius)
        inner.setColorAt(0.0, QColor(theme.ORB_CENTER))
        inner.setColorAt(1.0, QColor(theme.ORB_EDGE))
        painter.setPen(QPen(theme.rgba(theme.TEXT, 20), 1))
        painter.setBrush(inner)
        painter.drawEllipse(center, inner_radius, inner_radius)

        painter.save()
        painter.translate(center)
        painter.scale(self._scale, self._scale)
        heart_w = inner_radius * 1.04
        path = heart_path(QRectF(-heart_w / 2, -heart_w * 0.44, heart_w, heart_w * 0.9))
        heart_gradient = QLinearGradient(0, -heart_w / 2, 0, heart_w / 2)
        if self._bpm:
            heart_gradient.setColorAt(0.0, self._color.lighter(130))
            heart_gradient.setColorAt(1.0, self._color.darker(112))
        else:
            heart_gradient.setColorAt(0.0, QColor(theme.ORB_IDLE_TOP))
            heart_gradient.setColorAt(1.0, QColor(theme.ORB_IDLE_BOTTOM))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(heart_gradient)
        painter.drawPath(path)
        painter.restore()

        # 心形下方的小短线，增加仪表感。
        painter.setPen(QPen(theme.rgba(theme.TEXT, 30), 1))
        y = center.y() + radius - 12
        painter.drawLine(QPointF(center.x() - 14, y), QPointF(center.x() + 14, y))


# ---------------------------------------------------------------------------
# 数字步进器
# ---------------------------------------------------------------------------
class NumberStepper(QFrame):
    """带独立减/加按钮的数字输入框。

    原生 QSpinBox 的上下小箭头在浅色主题和部分 Windows 缩放下几乎不可见，
    因此这里保留可键入的 QSpinBox，同时用两个 26px 的明确按钮替代小箭头。
    按钮和数值共享同一个 QSS 容器，深浅主题都清晰可辨。
    """

    valueChanged = Signal(int)

    def __init__(
        self,
        minimum: int,
        maximum: int,
        value: int,
        suffix: str = " BPM",
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setObjectName("NumberStepper")
        self.setFixedHeight(38)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 3, 4, 3)
        layout.setSpacing(2)

        self.minus_button = self._step_button("minus", "减小最大心率", "减小")
        self.minus_button.clicked.connect(self._decrease)
        layout.addWidget(self.minus_button)

        self.spin_box = QSpinBox()
        self.spin_box.setObjectName("StepperSpinBox")
        self.spin_box.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.spin_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spin_box.setRange(minimum, maximum)
        self.spin_box.setSuffix(suffix)
        self.spin_box.setValue(value)
        self.spin_box.setAccessibleName("最大心率数值")
        self.spin_box.setFixedWidth(84)
        self.spin_box.valueChanged.connect(self._on_value_changed)
        layout.addWidget(self.spin_box)

        self.plus_button = self._step_button("plus", "增大最大心率", "增大")
        self.plus_button.clicked.connect(self._increase)
        layout.addWidget(self.plus_button)

        # 尺寸在样式应用后仍然固定，避免全局按钮 QSS 把按钮压扁。
        for button in (self.minus_button, self.plus_button):
            button.setFixedSize(28, 28)
        self._sync_buttons()

    def _step_button(self, icon_name: str, tooltip: str, label: str) -> QPushButton:
        button = QPushButton()
        button.setObjectName("StepperButton")
        button.setIcon(svg_like_icon(icon_name, theme.TEXT_SECONDARY, 14))
        button.setIconSize(QSize(14, 14))
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setToolTip(tooltip)
        button.setAccessibleName(f"{label}最大心率")
        return button

    def _decrease(self) -> None:
        self.spin_box.stepBy(-1)

    def _increase(self) -> None:
        self.spin_box.stepBy(1)

    def _on_value_changed(self, value: int) -> None:
        self._sync_buttons()
        self.valueChanged.emit(value)

    def _sync_buttons(self) -> None:
        self.minus_button.setEnabled(self.spin_box.value() > self.spin_box.minimum())
        self.plus_button.setEnabled(self.spin_box.value() < self.spin_box.maximum())

    def value(self) -> int:
        return self.spin_box.value()

    def setValue(self, value: int) -> None:  # noqa: N802 - 对齐 QSpinBox API
        self.spin_box.setValue(value)

    def setRange(self, minimum: int, maximum: int) -> None:  # noqa: N802
        self.spin_box.setRange(minimum, maximum)
        self._sync_buttons()


# ---------------------------------------------------------------------------
# 开关与分段选择器
# ---------------------------------------------------------------------------
class ToggleSwitch(QAbstractButton):
    """自绘 iOS 风格开关，避免 QCheckBox 在不同 Windows 主题下走样。"""

    def __init__(self, checked: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(44, 24)
        self._position = 1.0 if checked else 0.0
        self._animation = QPropertyAnimation(self, b"knob_position", self)
        self._animation.setDuration(150)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate)

    def _get_position(self) -> float:
        return self._position

    def _set_position(self, value: float) -> None:
        self._position = max(0.0, min(1.0, float(value)))
        self.update()

    knob_position = Property(float, _get_position, _set_position)

    def _animate(self, checked: bool) -> None:
        self._animation.stop()
        self._animation.setStartValue(self._position)
        self._animation.setEndValue(1.0 if checked else 0.0)
        self._animation.start()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        track = QRectF(1, 2, self.width() - 2, self.height() - 4)
        if self.isChecked():
            painter.setPen(QPen(QColor(theme.CORAL), 1))
            painter.setBrush(QColor(theme.CORAL))
        else:
            painter.setPen(QPen(QColor(theme.BORDER_STRONG), 1))
            painter.setBrush(QColor(theme.SURFACE_SOFT))
        painter.drawRoundedRect(track, track.height() / 2, track.height() / 2)

        knob_x = 4 + self._position * (self.width() - 24 - 4)
        knob = QRectF(knob_x, 4, 16, 16)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.WHITE) if self.isChecked() else QColor(theme.TEXT_MUTED))
        painter.drawEllipse(knob)


class SegmentedControl(QWidget):
    """互斥的分段按钮组。"""

    changed = Signal(str)

    def __init__(
        self,
        options: Iterable[tuple[str, str]],
        current: str = "",
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setObjectName("Segmented")
        self.setStyleSheet(
            f"QWidget#Segmented {{ background: {theme.BG};"
            f"border: 1px solid {theme.BORDER}; border-radius: 10px; }}"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(2)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: dict[str, QPushButton] = {}
        for value, text in options:
            button = QPushButton(text)
            button.setObjectName("Segment")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            self._group.addButton(button)
            layout.addWidget(button)
            self._buttons[value] = button
            button.clicked.connect(lambda _checked=False, val=value: self._select(val))
        if current and current in self._buttons:
            self._buttons[current].setChecked(True)
        elif self._buttons:
            next(iter(self._buttons.values())).setChecked(True)

    def _select(self, value: str) -> None:
        self.changed.emit(value)

    def current_value(self) -> str:
        for value, button in self._buttons.items():
            if button.isChecked():
                return value
        return ""

    def set_current(self, value: str, *, emit: bool = False) -> None:
        button = self._buttons.get(value)
        if button and not button.isChecked():
            button.setChecked(True)
            if emit:
                self.changed.emit(value)

    def button(self, value: str) -> QPushButton | None:
        return self._buttons.get(value)


# ---------------------------------------------------------------------------
# Toast
# ---------------------------------------------------------------------------
class Toast(QLabel):
    """悬浮在窗口底部中央的一次性提示。"""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)
        self.setMaximumWidth(640)
        self.setStyleSheet(
            f"QLabel {{ background: {theme.SURFACE_SOFT}; color: {theme.TEXT};"
            f" border: 1px solid {theme.BORDER_STRONG}; border-radius: 10px;"
            " padding: 9px 16px; font-size: 12px; }"
        )
        self._opacity = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._opacity)
        self._opacity.setOpacity(0)
        self._fade = QPropertyAnimation(self._opacity, b"opacity", self)
        self._fade.setDuration(160)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)
        self.hide()
        parent.installEventFilter(self)

    def show_message(self, text: str, duration: int = 2600) -> None:
        self.setText(text)
        self.adjustSize()
        self._position()
        self.raise_()
        self.show()
        self._timer.stop()
        self._fade.stop()
        self._fade.setStartValue(self._opacity.opacity())
        self._fade.setEndValue(1.0)
        self._fade.start()
        self._timer.start(duration)

    def _fade_out(self) -> None:
        self._fade.stop()
        self._fade.setStartValue(self._opacity.opacity())
        self._fade.setEndValue(0.0)
        self._fade.start()
        QTimer.singleShot(180, self.hide)

    def _position(self) -> None:
        parent = self.parentWidget()
        if not parent:
            return
        x = max(16, (parent.width() - self.width()) // 2)
        y = max(16, parent.height() - self.height() - 26)
        self.move(x, y)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.Resize and watched is self.parentWidget():
            self._position()
        return super().eventFilter(watched, event)


class EmptyState(QWidget):
    """图标 + 标题 + 说明的空状态。"""

    def __init__(
        self,
        title: str,
        subtitle: str,
        icon_name: str = "pulse",
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 22, 12, 22)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon = QLabel()
        icon.setPixmap(svg_like_icon(icon_name, theme.TEXT_DIM, 28).pixmap(QSize(28, 28)))
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title = label(title, object_name="EmptyTitle")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.subtitle = label(subtitle, object_name="EmptySub", wrap=True)
        self.subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.title)
        layout.addWidget(self.subtitle)


class GraphicButton(QAbstractButton):
    """用于浮窗的无边框圆形按钮。"""

    def __init__(
        self,
        icon_name: str,
        tooltip: str,
        parent: QWidget | None = None,
        *,
        size: int = 24,
        color: str | None = None,
    ):
        super().__init__(parent)
        self._icon_name = icon_name
        self._color = color or theme.TEXT_MUTED
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(tooltip)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if self.underMouse():
            overlay = QColor(theme.TEXT)
            overlay.setAlpha(theme.CONTROL_OVERLAY_ALPHA)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(overlay)
            radius = max(5, round(min(self.width(), self.height()) * 0.28))
            painter.drawRoundedRect(self.rect(), radius, radius)
        padding = max(3, round(min(self.width(), self.height()) * 0.22))
        icon_size = max(10, min(self.width(), self.height()) - 2 * padding)
        icon = svg_like_icon(self._icon_name, self._color, icon_size)
        icon.paint(painter, self.rect().adjusted(padding, padding, -padding, -padding))


def window_center(parent: QWidget, dialog: QWidget) -> QPoint:
    """计算相对父窗口的居中位置。"""

    parent_rect = parent.frameGeometry()
    return QPoint(
        parent_rect.center().x() - dialog.width() // 2,
        parent_rect.center().y() - dialog.height() // 2,
    )
