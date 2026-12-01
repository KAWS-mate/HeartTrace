"""数据归档页：本地数据概览、完整备份与历史归档列表。"""

from __future__ import annotations

import logging
import os
import subprocess
from datetime import datetime

from PySide6.QtCore import QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..archive import ArchiveRecord, ArchiveService
from ..domain import StorageStats
from ..paths import DataPaths
from ..storage import Database
from . import theme
from .icons import svg_like_icon
from .widgets import (
    Card,
    EmptyState,
    MetricBlock,
    divider,
    icon_button,
    label,
    primary_button,
    text_button,
)

logger = logging.getLogger(__name__)


class ArchivePage(QWidget):
    """归档与历史文件管理。"""

    status_message = Signal(str)

    def __init__(
        self,
        database: Database,
        archive_service: ArchiveService,
        paths: DataPaths,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.database = database
        self.archive_service = archive_service
        self.paths = paths
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        page = QVBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(14)

        stats_card = Card(margins=(20, 12, 20, 12), spacing=0)
        stats_card.setFixedHeight(92)
        stats_row = QHBoxLayout()
        self.stat_records = MetricBlock("心率样本", "0", "条")
        self.stat_sessions = MetricBlock("监测会话", "0", "次")
        self.stat_days = MetricBlock("数据跨度", "0", "天")
        self.stat_archives = MetricBlock("历史归档", "0", "个")
        self.stat_size = MetricBlock("数据库大小", "0 KB")
        for index, metric in enumerate(
            (
                self.stat_records,
                self.stat_sessions,
                self.stat_days,
                self.stat_archives,
                self.stat_size,
            )
        ):
            metric.value.setStyleSheet(f"color: {theme.TEXT}; font-size: 21px; font-weight: 650;")
            stats_row.addWidget(metric, 1)
            if index < 4:
                line = QFrame()
                line.setFixedWidth(1)
                line.setFixedHeight(36)
                line.setStyleSheet(f"background: {theme.BORDER};")
                stats_row.addWidget(line)
        stats_card.body.addLayout(stats_row)
        page.addWidget(stats_card)

        main = QHBoxLayout()
        main.setSpacing(15)

        # 主操作卡
        action_card = Card(margins=(24, 22, 24, 20), spacing=10)
        icon_row = QHBoxLayout()
        icon_circle = QLabel()
        icon_circle.setFixedSize(48, 48)
        icon_circle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_circle.setStyleSheet(f"background: {theme.CORAL_SOFT}; border-radius: 14px;")
        icon_circle.setPixmap(svg_like_icon("archive", theme.CORAL, 24).pixmap(QSize(24, 24)))
        icon_row.addWidget(icon_circle)
        icon_row.addSpacing(4)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(label("完整数据归档", object_name="CardTitle"))
        titles.addWidget(label("为每一次心跳留下一份可靠快照", object_name="MutedLabel"))
        icon_row.addLayout(titles, 1)
        action_card.body.addLayout(icon_row)
        action_card.body.addSpacing(4)
        action_card.body.addWidget(
            label(
                "归档是一份自带说明和校验值的 ZIP 压缩包，包含 SQLite "
                "数据库快照、会话清单与全部原始样本。它不会修改或删除现有数据，"
                "非常适合每月末或换电脑前做一次完整备份。",
                color=theme.TEXT_SECONDARY,
                size=11,
                wrap=True,
            )
        )

        for icon, title, text in (
            ("database", "数据库快照", "包含全部会话与秒级心率，可直接恢复"),
            ("export", "Excel 可读", "sessions.csv / samples.csv，带 UTF-8 BOM"),
            ("check", "完整性校验", "manifest.json 记录文件 SHA-256"),
        ):
            row = QHBoxLayout()
            row.setSpacing(9)
            mark = QLabel()
            mark.setFixedSize(26, 26)
            mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
            mark.setStyleSheet(f"background: {theme.SURFACE_ALT}; border-radius: 7px;")
            mark.setPixmap(svg_like_icon(icon, theme.MINT, 14).pixmap(QSize(14, 14)))
            row.addWidget(mark)
            text_box = QVBoxLayout()
            text_box.setSpacing(0)
            text_box.addWidget(label(title, color=theme.TEXT, size=11, weight=600))
            text_box.addWidget(label(text, color=theme.TEXT_MUTED, size=9))
            row.addLayout(text_box, 1)
            action_card.body.addLayout(row)

        action_card.body.addStretch(1)
        action_card.body.addWidget(divider())
        action_row = QHBoxLayout()
        action_row.setSpacing(9)
        self.archive_button = primary_button("archive", "创建完整归档")
        self.archive_button.clicked.connect(self._create_archive)
        action_row.addWidget(self.archive_button, 2)
        csv_button = text_button("export", "导出全部 CSV")
        csv_button.setObjectName("SecondaryButton")
        csv_button.clicked.connect(self._export_all_csv)
        action_row.addWidget(csv_button, 1)
        action_card.body.addLayout(action_row)
        open_button = QPushButton("打开数据目录")
        open_button.setObjectName("GhostButton")
        open_button.setIcon(svg_like_icon("folder", theme.TEXT_MUTED, 14))
        open_button.setCursor(Qt.CursorShape.PointingHandCursor)
        open_button.clicked.connect(lambda: self._open_folder(self.paths.root))
        action_card.body.addWidget(open_button)
        main.addWidget(action_card, 5)

        # 历史归档列表
        archive_card = Card(margins=(18, 16, 16, 12), spacing=8)
        archive_header = QHBoxLayout()
        archive_header.addWidget(label("历史归档", object_name="CardTitle"))
        archive_header.addStretch(1)
        self.archive_count_label = label("0 个", object_name="TinyMuted")
        archive_header.addWidget(self.archive_count_label)
        archive_card.body.addLayout(archive_header)
        hint = label(
            "按创建时间倒序 · ZIP 文件保存在本地 archives 目录",
            object_name="TinyMuted",
            wrap=True,
        )
        archive_card.body.addWidget(hint)

        self.archive_scroll = QScrollArea()
        self.archive_scroll.setWidgetResizable(True)
        self.archive_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.archive_list_host = QWidget()
        self.archive_list_layout = QVBoxLayout(self.archive_list_host)
        self.archive_list_layout.setContentsMargins(0, 2, 0, 2)
        self.archive_list_layout.setSpacing(7)
        self.archive_scroll.setWidget(self.archive_list_host)
        archive_card.body.addWidget(self.archive_scroll, 1)
        main.addWidget(archive_card, 4)
        page.addLayout(main, 1)

        # 数据位置 / 恢复提示
        info_card = Card(margins=(19, 12, 19, 12), spacing=7)
        location_row = QHBoxLayout()
        location_icon = QLabel()
        location_icon.setPixmap(svg_like_icon("folder", theme.BLUE, 18).pixmap(QSize(18, 18)))
        location_row.addWidget(location_icon)
        location_row.addWidget(label("数据保存在这台电脑上", color=theme.TEXT, size=11, weight=600))
        self.path_label = label(str(self.paths.root), object_name="TinyMuted")
        self.path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        location_row.addWidget(self.path_label, 1)
        locate = QPushButton("定位")
        locate.setObjectName("GhostButton")
        locate.setCursor(Qt.CursorShape.PointingHandCursor)
        locate.clicked.connect(lambda: self._reveal(self.database.path))
        location_row.addWidget(locate)
        info_card.body.addLayout(location_row)
        info_card.body.addWidget(
            label(
                "恢复方法：退出心迹 → 备份当前数据库 → 解压归档，将 hearttrace.db "
                "放回上述目录。若同时保留旧数据库，请先重命名避免覆盖。",
                object_name="TinyMuted",
                wrap=True,
            )
        )
        page.addWidget(info_card, 0)

    # ------------------------------------------------------------------
    def refresh(self) -> None:
        stats = self.database.stats()
        archives = self.archive_service.list_archives()
        self._refresh_stats(stats, archives)
        self._refresh_archive_list(archives)

    def _refresh_stats(self, stats: StorageStats, archives: list[ArchiveRecord]) -> None:
        self.stat_records.set_value(f"{stats.sample_count:,}")
        self.stat_sessions.set_value(f"{stats.session_count:,}")
        if stats.first_sample_at and stats.last_sample_at:
            days = max(1, (stats.last_sample_at.date() - stats.first_sample_at.date()).days + 1)
        else:
            days = 0
        self.stat_days.set_value(str(days))
        self.stat_archives.set_value(str(len(archives)))
        self.stat_size.set_value(_size_text(stats.db_size_bytes))
        self.path_label.setText(str(self.paths.root))
        self.path_label.setToolTip(str(self.paths.root))

    def _refresh_archive_list(self, archives: list[ArchiveRecord]) -> None:
        while self.archive_list_layout.count():
            item = self.archive_list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.archive_count_label.setText(f"{len(archives)} 个")
        if not archives:
            empty = EmptyState(
                "还没有归档",
                "点击左侧「创建完整归档」，\n会在 archives 目录生成可长期保存的 ZIP。",
                icon_name="archive",
            )
            self.archive_list_layout.addWidget(empty)
            self.archive_list_layout.addStretch(1)
            return

        for archive in archives:
            self.archive_list_layout.addWidget(self._archive_row(archive))
        self.archive_list_layout.addStretch(1)

    def _archive_row(self, archive: ArchiveRecord) -> QFrame:
        frame = QFrame()
        frame.setProperty("card", "soft")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(11, 9, 8, 9)
        layout.setSpacing(9)
        icon = QLabel()
        icon.setFixedSize(34, 34)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setStyleSheet(f"background: {theme.SURFACE_SOFT}; border-radius: 9px;")
        icon.setPixmap(svg_like_icon("archive", theme.TEXT_SECONDARY, 17).pixmap(QSize(17, 17)))
        layout.addWidget(icon)
        text = QVBoxLayout()
        text.setSpacing(2)
        name = label(archive.name, color=theme.TEXT, size=10, weight=600)
        name.setToolTip(archive.name)
        text.addWidget(name)
        meta = label(
            f"{archive.created_at.strftime('%m-%d %H:%M')} · {archive.size_text}",
            color=theme.TEXT_MUTED,
            size=9,
        )
        text.addWidget(meta)
        layout.addLayout(text, 1)
        open_button = icon_button("folder", "在文件夹中显示", button_size=30)
        open_button.clicked.connect(lambda _checked=False, path=archive.path: self._reveal(path))
        layout.addWidget(open_button)
        return frame

    # ------------------------------------------------------------------
    def _create_archive(self) -> None:
        self.archive_button.setEnabled(False)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        QApplication.processEvents()
        try:
            path = self.archive_service.create_archive()
        except Exception as exc:  # noqa: BLE001
            logger.exception("创建归档失败")
            self.status_message.emit(f"创建归档失败：{exc}")
            return
        finally:
            QApplication.restoreOverrideCursor()
            self.archive_button.setEnabled(True)
        self.refresh()
        self.status_message.emit(f"归档已创建：{path.name}")

    def _export_all_csv(self) -> None:
        stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M")
        self.paths.exports.mkdir(parents=True, exist_ok=True)
        suggested = self.paths.exports / f"hearttrace-csv-{stamp}.zip"
        target, _filter = QFileDialog.getSaveFileName(
            self,
            "导出全部 CSV",
            str(suggested),
            "ZIP 文件 (*.zip)",
        )
        if not target:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        QApplication.processEvents()
        try:
            path = self.archive_service.export_all_csv(target)
        except Exception as exc:  # noqa: BLE001
            logger.exception("导出全部 CSV 失败")
            self.status_message.emit(f"导出失败：{exc}")
            return
        finally:
            QApplication.restoreOverrideCursor()
        self.status_message.emit(f"全部 CSV 已导出：{path.name}")

    def _open_folder(self, path) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _reveal(self, path) -> None:
        """在资源管理器中定位文件；非 Windows 平台退化为打开父目录。"""

        target = str(path)
        if os.name == "nt":
            try:
                subprocess.Popen(
                    ["explorer.exe", f"/select,{target}"],
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                return
            except OSError:
                pass
        parent = path.parent if path.suffix else path
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(parent)))

    def on_shown(self) -> None:
        self.refresh()


def _size_text(size_bytes: int) -> str:
    if size_bytes >= 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    if size_bytes >= 1024:
        return f"{size_bytes / 1024:.0f} KB"
    return f"{size_bytes} B"
