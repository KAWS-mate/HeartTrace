"""数据导出与完整归档。

归档文件是一个自包含 ZIP，包含：
- ``hearttrace.db``：SQLite 一致性快照（可直接作为恢复源）；
- ``sessions.csv``：会话清单，便于 Excel 查看；
- ``samples.csv``：原始样本，时间已转成本地时间，UTF-8 BOM 兼容 Excel；
- ``manifest.json``：版本、时间、行数、各文件 SHA-256；
- ``README.txt``：恢复步骤与本归档的说明。

导出操作不修改原数据库；归档失败不会删除任何用户数据。
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import sqlite3
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import APP_NAME_EN, __version__
from .domain import SessionRecord, parse_db_time
from .paths import DataPaths
from .storage import Database

logger = logging.getLogger(__name__)

CSV_ENCODING = "utf-8-sig"


@dataclass(frozen=True, slots=True)
class ArchiveRecord:
    """归档页展示用的一条 ZIP 信息。"""

    path: Path
    created_at: datetime
    size_bytes: int

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def size_text(self) -> str:
        size = self.size_bytes
        if size >= 1024 * 1024:
            return f"{size / (1024 * 1024):.1f} MB"
        if size >= 1024:
            return f"{size / 1024:.0f} KB"
        return f"{size} B"


class ArchiveService:
    """CSV 导出和 ZIP 归档服务。"""

    def __init__(self, database: Database, paths: DataPaths):
        self.database = database
        self.paths = paths

    # ------------------------------------------------------------------
    # CSV
    # ------------------------------------------------------------------
    def export_session_csv(self, session: SessionRecord, destination: Path | None = None) -> Path:
        """导出单个会话的秒级数据。"""

        if destination is None:
            safe_name = _safe_filename(session.device_name) or "session"
            stamp = session.started_at.strftime("%Y%m%d-%H%M%S")
            destination = self.paths.exports / f"{stamp}-{safe_name}.csv"
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)

        samples = self.database.get_session_samples(session.id)
        with destination.open("w", encoding=CSV_ENCODING, newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["时间", "心率(bpm)", "传感器接触", "RR间期(ms)", "数据来源"])
            for sample in samples:
                contact = (
                    "未检测"
                    if sample.sensor_contact is None
                    else ("接触良好" if sample.sensor_contact else "未接触")
                )
                writer.writerow(
                    [
                        sample.timestamp.astimezone().strftime("%Y-%m-%d %H:%M:%S"),
                        sample.bpm,
                        contact,
                        " ".join(str(rr) for rr in sample.rr_intervals_ms),
                        session.source,
                    ]
                )
        logger.info("已导出单个会话 CSV: %s", destination)
        return destination

    def export_all_csv(self, destination: Path | None = None) -> Path:
        """把全部会话/样本导出为两个 CSV 并打包为 ZIP（不复制数据库）。"""

        stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S")
        destination = Path(destination or self.paths.exports / f"hearttrace-csv-{stamp}.zip")
        destination.parent.mkdir(parents=True, exist_ok=True)
        sessions = self.database.list_sessions(limit=1_000_000)
        with tempfile.TemporaryDirectory(prefix="hearttrace-csv-") as temp_dir:
            temp_path = Path(temp_dir)
            sessions_csv = temp_path / "sessions.csv"
            samples_csv = temp_path / "samples.csv"
            self._write_sessions_csv(sessions, sessions_csv, snapshot_connection=None)
            self._write_samples_csv_from_live(samples_csv)
            with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as bundle:
                bundle.write(sessions_csv, "sessions.csv")
                bundle.write(samples_csv, "samples.csv")
        logger.info("已导出全部 CSV: %s", destination)
        return destination

    def _write_sessions_csv(
        self,
        sessions: list[SessionRecord],
        destination: Path,
        snapshot_connection: sqlite3.Connection | None,
    ) -> None:
        with destination.open("w", encoding=CSV_ENCODING, newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(
                [
                    "会话ID",
                    "开始时间",
                    "结束时间",
                    "设备名称",
                    "设备地址",
                    "数据来源",
                    "样本数",
                    "平均心率",
                    "最低心率",
                    "最高心率",
                    "备注",
                ]
            )
            for session in sessions:
                writer.writerow(
                    [
                        session.id,
                        session.started_at.astimezone().strftime("%Y-%m-%d %H:%M:%S"),
                        (
                            session.ended_at.astimezone().strftime("%Y-%m-%d %H:%M:%S")
                            if session.ended_at
                            else ""
                        ),
                        session.device_name,
                        session.device_address,
                        session.source,
                        session.sample_count,
                        f"{session.avg_bpm:.1f}" if session.avg_bpm is not None else "",
                        session.min_bpm if session.min_bpm is not None else "",
                        session.max_bpm if session.max_bpm is not None else "",
                        session.note,
                    ]
                )

    def _write_samples_csv_from_live(self, destination: Path) -> int:
        """从实时数据库流式读取样本写入 CSV；返回行数。"""

        connection = sqlite3.connect(str(self.database.path))
        connection.row_factory = sqlite3.Row
        try:
            return self._write_samples_csv(connection, destination)
        finally:
            connection.close()

    def _write_samples_csv(self, snapshot: sqlite3.Connection, destination: Path) -> int:
        snapshot.row_factory = sqlite3.Row
        cursor = snapshot.execute(
            """
            SELECT sa.session_id, sa.ts_utc, sa.bpm, sa.contact, sa.rr_ms,
                   s.source
            FROM samples sa
            JOIN sessions s ON s.id = sa.session_id
            ORDER BY sa.ts_utc ASC
            """
        )
        count = 0
        with destination.open("w", encoding=CSV_ENCODING, newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["会话ID", "时间", "心率(bpm)", "传感器接触", "RR间期(ms)", "数据来源"])
            for row in cursor:
                contact_raw = row["contact"]
                contact = (
                    "未检测" if contact_raw is None else ("接触良好" if contact_raw else "未接触")
                )
                try:
                    rr_values = json.loads(row["rr_ms"] or "[]")
                    rr_text = " ".join(str(value) for value in rr_values)
                except (ValueError, TypeError, json.JSONDecodeError):
                    rr_text = ""
                writer.writerow(
                    [
                        row["session_id"],
                        parse_db_time(row["ts_utc"]).strftime("%Y-%m-%d %H:%M:%S"),
                        row["bpm"],
                        contact,
                        rr_text,
                        row["source"],
                    ]
                )
                count += 1
        return count

    # ------------------------------------------------------------------
    # 完整归档
    # ------------------------------------------------------------------
    def create_archive(self, destination_dir: Path | None = None) -> Path:
        """创建带校验清单的完整归档 ZIP，返回文件路径。"""

        now = datetime.now().astimezone()
        stamp = now.strftime("%Y%m%d-%H%M%S")
        target_dir = Path(destination_dir or self.paths.archives)
        target_dir.mkdir(parents=True, exist_ok=True)
        destination = target_dir / f"hearttrace-archive-{stamp}.zip"

        # 避免同一秒重复点击造成覆盖：追加序号。
        serial = 1
        while destination.exists():
            destination = target_dir / f"hearttrace-archive-{stamp}-{serial}.zip"
            serial += 1

        created_at_text = now.strftime("%Y-%m-%d %H:%M:%S")

        with tempfile.TemporaryDirectory(prefix="hearttrace-archive-") as temp_dir:
            staging = Path(temp_dir)
            snapshot_path = staging / "hearttrace.db"

            # 先做一致性快照，再从快照生成 CSV，保证归档内三份数据严格同源。
            # 即使此时仍在记录，也不会出现“CSV 比数据库多一条会话”的竞态。
            self.database.backup_to(snapshot_path)

            snapshot_db = Database(snapshot_path)
            try:
                sessions = snapshot_db.list_sessions(limit=1_000_000)
            finally:
                snapshot_db.close()

            sessions_csv = staging / "sessions.csv"
            samples_csv = staging / "samples.csv"
            self._write_sessions_csv(sessions, sessions_csv, None)

            snapshot = sqlite3.connect(str(snapshot_path))
            try:
                sample_count = self._write_samples_csv(snapshot, samples_csv)
                snapshot_user_version = int(snapshot.execute("PRAGMA user_version").fetchone()[0])
            finally:
                snapshot.close()

            readme = staging / "README.txt"
            readme.write_text(
                _archive_readme(created_at_text, len(sessions), sample_count),
                encoding="utf-8",
            )

            files = [snapshot_path, sessions_csv, samples_csv, readme]
            manifest = {
                "application": APP_NAME_EN,
                "application_version": __version__,
                "created_at": now.isoformat(timespec="seconds"),
                "timezone": str(now.tzinfo),
                "database_schema_version": snapshot_user_version,
                "session_count": len(sessions),
                "sample_count": sample_count,
                "files": [
                    {
                        "name": file.name,
                        "size_bytes": file.stat().st_size,
                        "sha256": _sha256(file),
                    }
                    for file in files
                ],
            }
            manifest_path = staging / "manifest.json"
            manifest_path.write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

            with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as bundle:
                for file in [snapshot_path, sessions_csv, samples_csv, readme, manifest_path]:
                    bundle.write(file, file.name)

        logger.info("已创建归档: %s", destination)
        return destination

    def list_archives(self) -> list[ArchiveRecord]:
        """按时间倒序列出归档目录中的有效 ZIP。"""

        if not self.paths.archives.exists():
            return []
        records: list[ArchiveRecord] = []
        for path in self.paths.archives.glob("*.zip"):
            if not path.is_file():
                continue
            try:
                stat = path.stat()
                created = datetime.fromtimestamp(stat.st_mtime).astimezone()
            except OSError:
                continue
            records.append(ArchiveRecord(path=path, created_at=created, size_bytes=stat.st_size))
        return sorted(records, key=lambda item: item.created_at, reverse=True)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_filename(value: str) -> str:
    cleaned = "".join(char for char in value if char.isalnum() or char in {"-", "_", " "}).strip()
    return cleaned[:40]


def _archive_readme(created_at: str, session_count: int, sample_count: int) -> str:
    return f"""心迹 HeartTrace 数据归档
=========================
创建时间：{created_at}
会话数量：{session_count}
心率样本：{sample_count}

文件说明
--------
hearttrace.db   SQLite 数据库一致性快照，包含全部会话和原始心率样本。
sessions.csv    会话清单（Excel 兼容，UTF-8 BOM）。
samples.csv     原始样本（Excel 兼容，UTF-8 BOM，时间已转本地时区）。
manifest.json   版本、统计、每个文件的 SHA-256 校验值。
README.txt      本说明。

如何查看
--------
1. 用 Excel、Numbers 或 WPS 直接打开两个 CSV 文件；
2. 数据库可用 DB Browser for SQLite 等工具只读打开；
3. 恢复：先退出心迹，备份当前数据库，再将本归档中的 hearttrace.db
   改名为 hearttrace.db 并放回心迹的数据目录。

安全提示
--------
本归档只包含心率记录与设备名称，不包含账号或密码。请仍按个人健康数据
妥善保管。校验文件完整性可对比 manifest.json 中的 SHA-256。
"""
