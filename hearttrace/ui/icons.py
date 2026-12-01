"""轻量矢量图标。

不额外依赖图标字体或 SVG 渲染插件：使用 QPainter 在 24x24 的逻辑网格中
绘制线条图标，并按 2 倍分辨率生成 QPixmap，保证高分屏清晰。视觉风格与
应用整体一致（1.8px 圆角描边）。
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)

_ASSET_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "icons"


def heart_path(rect: QRectF) -> QPainterPath:
    """在任意矩形中构造一个饱满的心形路径。"""

    path = QPainterPath()
    x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()

    def point(px: float, py: float) -> QPointF:
        return QPointF(x + px * w, y + py * h)

    path.moveTo(point(0.5, 0.88))
    path.cubicTo(point(0.42, 0.79), point(0.055, 0.54), point(0.055, 0.28))
    path.cubicTo(point(0.055, 0.095), point(0.255, 0.02), point(0.5, 0.205))
    path.cubicTo(point(0.745, 0.02), point(0.945, 0.095), point(0.945, 0.28))
    path.cubicTo(point(0.945, 0.54), point(0.58, 0.79), point(0.5, 0.88))
    path.closeSubpath()
    return path


def _icon_pixmap(name: str, color: str, size: int) -> QPixmap:
    scale = 2
    pixmap = QPixmap(size * scale, size * scale)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.scale(scale * size / 24.0, scale * size / 24.0)
    pen = QPen(QColor(color), 1.8)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    _draw(painter, name, QColor(color))
    painter.end()
    return pixmap


def _draw(painter: QPainter, name: str, color: QColor) -> None:
    if name == "pulse":
        path = QPainterPath(QPointF(2.5, 12.5))
        for point in (
            (6.2, 12.5),
            (8.4, 6.2),
            (12.2, 18.4),
            (14.7, 9.3),
            (16.8, 12.5),
            (21.5, 12.5),
        ):
            path.lineTo(QPointF(*point))
        painter.drawPath(path)
    elif name == "heart":
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawPath(heart_path(QRectF(3, 3.6, 18, 17.4)))
    elif name == "history":
        painter.drawArc(QRectF(3.2, 3.2, 17.6, 17.6), 35 * 16, 315 * 16)
        painter.drawLine(QPointF(12, 6.8), QPointF(12, 12.2))
        painter.drawLine(QPointF(12, 12.2), QPointF(15.8, 14.2))
        painter.drawLine(QPointF(3.8, 3.2), QPointF(3.8, 7.2))
        painter.drawLine(QPointF(3.8, 3.2), QPointF(7.8, 3.2))
    elif name == "archive":
        painter.drawRoundedRect(QRectF(3, 4, 18, 4.5), 1.5, 1.5)
        painter.drawRoundedRect(QRectF(4.3, 8.8, 15.4, 11.2), 2, 2)
        painter.drawLine(QPointF(9.2, 12.2), QPointF(14.8, 12.2))
    elif name == "settings":
        for y, knob_x in ((7.0, 9.0), (12.0, 15.0), (17.0, 8.0)):
            painter.drawLine(QPointF(3.5, y), QPointF(20.5, y))
            painter.setBrush(QColor("#111923"))
            painter.drawEllipse(QPointF(knob_x, y), 2.2, 2.2)
            painter.setBrush(Qt.BrushStyle.NoBrush)
    elif name == "bluetooth":
        path = QPainterPath(QPointF(7.3, 7.0))
        path.lineTo(QPointF(16.7, 16.4))
        path.lineTo(QPointF(12.0, 21.0))
        path.lineTo(QPointF(12.0, 3.0))
        path.lineTo(QPointF(16.7, 7.6))
        path.lineTo(QPointF(7.3, 17.0))
        painter.drawPath(path)
    elif name == "float":
        painter.drawRoundedRect(QRectF(3.0, 4.2, 14.5, 11.0), 2.4, 2.4)
        painter.drawRoundedRect(QRectF(8.0, 10.5, 13.0, 9.3), 2.4, 2.4)
        path = QPainterPath(QPointF(10.3, 15.2))
        path.lineTo(QPointF(12.4, 15.2))
        path.lineTo(QPointF(13.7, 12.9))
        path.lineTo(QPointF(15.2, 17.4))
        path.lineTo(QPointF(16.6, 15.2))
        path.lineTo(QPointF(18.6, 15.2))
        painter.setPen(
            QPen(
                color,
                1.4,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        painter.drawPath(path)
    elif name == "close":
        painter.drawLine(QPointF(6.5, 6.5), QPointF(17.5, 17.5))
        painter.drawLine(QPointF(17.5, 6.5), QPointF(6.5, 17.5))
    elif name == "minimize":
        painter.drawLine(QPointF(5.5, 12), QPointF(18.5, 12))
    elif name == "pause":
        painter.drawLine(QPointF(9, 6), QPointF(9, 18))
        painter.drawLine(QPointF(15, 6), QPointF(15, 18))
    elif name == "play":
        path = QPainterPath(QPointF(8.2, 5.5))
        path.lineTo(QPointF(19.0, 12.0))
        path.lineTo(QPointF(8.2, 18.5))
        path.closeSubpath()
        painter.setBrush(color)
        painter.drawPath(path)
    elif name == "stop":
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(7, 7, 10, 10), 1.8, 1.8)
    elif name == "folder":
        path = QPainterPath(QPointF(3, 7))
        path.lineTo(QPointF(9.3, 7))
        path.lineTo(QPointF(11.0, 9.0))
        path.lineTo(QPointF(21.0, 9.0))
        path.lineTo(QPointF(21.0, 19.3))
        path.lineTo(QPointF(3.0, 19.3))
        path.closeSubpath()
        painter.drawPath(path)
    elif name == "export":
        painter.drawRoundedRect(QRectF(4.2, 10.5, 15.6, 9.5), 2.0, 2.0)
        painter.drawLine(QPointF(12, 3.5), QPointF(12, 12.6))
        path = QPainterPath(QPointF(8.8, 8.5))
        path.lineTo(QPointF(12.0, 11.8))
        path.lineTo(QPointF(15.2, 8.5))
        painter.drawPath(path)
    elif name == "refresh":
        painter.drawArc(QRectF(3.4, 3.4, 17.2, 17.2), 30 * 16, 295 * 16)
        path = QPainterPath(QPointF(18.2, 3.2))
        path.lineTo(QPointF(21.5, 7.0))
        path.lineTo(QPointF(17.1, 8.4))
        painter.drawPath(path)
    elif name == "scan":
        painter.drawArc(QRectF(6, 6, 12, 12), 0, 360 * 16)
        painter.drawArc(QRectF(2.5, 2.5, 19, 19), 315 * 16, 90 * 16)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(12, 12), 1.3, 1.3)
    elif name == "chevron_right":
        path = QPainterPath(QPointF(9.5, 5.5))
        path.lineTo(QPointF(16.2, 12.0))
        path.lineTo(QPointF(9.5, 18.5))
        painter.drawPath(path)
    elif name == "chevron_down":
        path = QPainterPath(QPointF(5.5, 9.5))
        path.lineTo(QPointF(12.0, 16.2))
        path.lineTo(QPointF(18.5, 9.5))
        painter.drawPath(path)
    elif name == "chevron_up":
        path = QPainterPath(QPointF(5.5, 14.5))
        path.lineTo(QPointF(12.0, 7.8))
        path.lineTo(QPointF(18.5, 14.5))
        painter.drawPath(path)
    elif name == "chevron_left":
        path = QPainterPath(QPointF(14.5, 5.5))
        path.lineTo(QPointF(7.8, 12.0))
        path.lineTo(QPointF(14.5, 18.5))
        painter.drawPath(path)
    elif name == "check":
        path = QPainterPath(QPointF(5.0, 12.4))
        path.lineTo(QPointF(10.0, 17.2))
        path.lineTo(QPointF(19.2, 7.0))
        painter.drawPath(path)
    elif name == "plus":
        painter.drawLine(QPointF(12, 5.0), QPointF(12, 19.0))
        painter.drawLine(QPointF(5.0, 12), QPointF(19.0, 12))
    elif name == "minus":
        painter.drawLine(QPointF(5.0, 12), QPointF(19.0, 12))
    elif name == "watch":
        painter.drawRoundedRect(QRectF(6.5, 6.5, 11, 11), 3.2, 3.2)
        painter.drawLine(QPointF(9.4, 2.7), QPointF(14.6, 2.7))
        painter.drawLine(QPointF(9.4, 21.3), QPointF(14.6, 21.3))
        path = QPainterPath(QPointF(8.6, 12.0))
        path.lineTo(QPointF(10.8, 12.0))
        path.lineTo(QPointF(12.0, 9.8))
        path.lineTo(QPointF(13.4, 14.0))
        path.lineTo(QPointF(14.4, 12.0))
        path.lineTo(QPointF(15.5, 12.0))
        painter.setPen(
            QPen(
                color,
                1.1,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        painter.drawPath(path)
    elif name == "database":
        painter.drawEllipse(QRectF(4.3, 3.4, 15.4, 5.0))
        painter.drawLine(QPointF(4.3, 5.9), QPointF(4.3, 18.1))
        painter.drawLine(QPointF(19.7, 5.9), QPointF(19.7, 18.1))
        painter.drawArc(QRectF(4.3, 15.6, 15.4, 5.0), 180 * 16, 180 * 16)
        painter.drawArc(QRectF(4.3, 10.9, 15.4, 4.4), 180 * 16, 180 * 16)
    elif name == "clock":
        painter.drawEllipse(QRectF(3.5, 3.5, 17, 17))
        painter.drawLine(QPointF(12, 7.2), QPointF(12, 12.2))
        painter.drawLine(QPointF(12, 12.2), QPointF(15.2, 14.1))
    elif name == "trend_up":
        path = QPainterPath(QPointF(3.5, 17.2))
        path.lineTo(QPointF(9.0, 11.2))
        path.lineTo(QPointF(13.0, 14.6))
        path.lineTo(QPointF(20.5, 6.5))
        painter.drawPath(path)
        painter.drawLine(QPointF(16.2, 6.5), QPointF(20.5, 6.5))
        painter.drawLine(QPointF(20.5, 6.5), QPointF(20.5, 10.8))
    elif name == "info":
        painter.drawEllipse(QRectF(3.5, 3.5, 17, 17))
        painter.setBrush(color)
        painter.drawEllipse(QPointF(12, 7.7), 1.0, 1.0)
        painter.drawLine(QPointF(12, 11.0), QPointF(12, 16.7))
    elif name == "menu":
        for y in (7, 12, 17):
            painter.drawLine(QPointF(4.5, y), QPointF(19.5, y))
    elif name == "sun":
        painter.drawEllipse(QPointF(12, 12), 4.2, 4.2)
        for angle in range(0, 360, 45):
            painter.save()
            painter.translate(12, 12)
            painter.rotate(angle)
            painter.drawLine(QPointF(7.6, 0), QPointF(10.0, 0))
            painter.restore()
    elif name == "moon":
        outer = QPainterPath()
        outer.addEllipse(QRectF(4.2, 3.2, 15.2, 17.6))
        cutout = QPainterPath()
        cutout.addEllipse(QRectF(9.8, 1.2, 15.5, 16.4))
        crescent = outer.subtracted(cutout)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawPath(crescent)
    else:
        # 未知图标画一个中性圆点，避免静默空白。
        painter.setBrush(color)
        painter.drawEllipse(QPointF(12, 12), 2.5, 2.5)


@lru_cache(maxsize=128)
def svg_like_icon(name: str, color: str, size: int = 20) -> QIcon:
    """返回缓存后的 QIcon。颜色变化会产生新的缓存键。"""

    return QIcon(_icon_pixmap(name, color, size))


def app_icon() -> QIcon:
    """应用图标优先使用打包资源，缺失时回退到矢量心形。"""

    icon = QIcon()
    for filename in ("hearttrace.ico", "hearttrace.png"):
        path = _ASSET_DIR / filename
        if path.exists():
            icon.addFile(str(path))
    if icon.isNull():
        pixmap = QPixmap(256, 256)
        pixmap.fill(QColor("#111923"))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#FF6873"))
        painter.drawPath(heart_path(QRectF(34, 40, 188, 168)))
        painter.end()
        icon.addPixmap(pixmap)
    return icon


def logo_pixmap(size: int = 36) -> QPixmap:
    """侧边栏品牌图标；使用应用图标的高质量缩放。"""

    path = _ASSET_DIR / "hearttrace.png"
    if path.exists():
        pixmap = QPixmap(str(path))
        return pixmap.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    return _icon_pixmap("heart", "#FF6873", size)
