"""归档与 CSV 导出测试。"""

from __future__ import annotations

import hashlib
import json
import zipfile

from hearttrace.archive import ArchiveService
from hearttrace.domain import HeartSample


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class TestArchive:
    def test_create_archive_contains_manifest_and_valid_hashes(self, database, paths):
        service = ArchiveService(database, paths)
        archive = service.create_archive()
        assert archive.exists()
        assert archive.stat().st_size > 0
        with zipfile.ZipFile(archive) as bundle:
            names = set(bundle.namelist())
            assert {
                "hearttrace.db",
                "sessions.csv",
                "samples.csv",
                "manifest.json",
                "README.txt",
            } <= names
            manifest = json.loads(bundle.read("manifest.json").decode("utf-8"))
            assert manifest["session_count"] == 2
            assert manifest["sample_count"] == 240
            assert manifest["application_version"]
            for item in manifest["files"]:
                payload = bundle.read(item["name"])
                assert len(payload) == item["size_bytes"]
                assert _sha256(payload) == item["sha256"]
            # CSV 带 BOM，Excel 打开中文表头不会乱码。
            assert bundle.read("sessions.csv").startswith(b"\xef\xbb\xbf")
            assert bundle.read("samples.csv").startswith(b"\xef\xbb\xbf")
            readme = bundle.read("README.txt").decode("utf-8")
            assert "hearttrace.db" in readme
            assert "SHA-256" in readme

    def test_archive_list_sorted_newest_first(self, database, paths):
        service = ArchiveService(database, paths)
        first = service.create_archive()
        second = service.create_archive()
        records = service.list_archives()
        assert len(records) >= 2
        assert records[0].created_at >= records[-1].created_at
        assert {first.name, second.name} <= {record.name for record in records}
        assert records[0].size_text

    def test_export_session_csv(self, database, paths, tmp_path):
        service = ArchiveService(database, paths)
        session = database.list_sessions()[0]
        target = tmp_path / "session.csv"
        result = service.export_session_csv(session, target)
        assert result == target
        raw = target.read_bytes()
        assert raw.startswith(b"\xef\xbb\xbf")
        text = raw.decode("utf-8-sig")
        assert "心率(bpm)" in text
        assert text.count("\n") == 121  # 表头 + 120 个样本

    def test_export_all_csv_bundle(self, database, paths, tmp_path):
        service = ArchiveService(database, paths)
        target = service.export_all_csv(tmp_path / "all.zip")
        with zipfile.ZipFile(target) as bundle:
            assert set(bundle.namelist()) == {"sessions.csv", "samples.csv"}
            sessions = bundle.read("sessions.csv").decode("utf-8-sig")
            samples = bundle.read("samples.csv").decode("utf-8-sig")
            assert "会话ID" in sessions
            assert samples.count("\n") == 241

    def test_snapshot_contains_new_data(self, database, paths):
        from hearttrace.domain import now_local

        session = database.start_session("Later Watch", "FF:11", "ble")
        database.add_sample(session.id, HeartSample(timestamp=now_local(), bpm=99))
        database.end_session(session.id)
        service = ArchiveService(database, paths)
        archive = service.create_archive()
        with zipfile.ZipFile(archive) as bundle:
            manifest = json.loads(bundle.read("manifest.json").decode("utf-8"))
        assert manifest["session_count"] >= 3
        assert manifest["sample_count"] >= 241

    def test_archived_database_is_complete_and_readable(self, database, paths, tmp_path):
        """归档中的数据库快照必须包含与 CSV 相同的数据（WAL 已收尾）。"""

        from hearttrace.storage import Database

        service = ArchiveService(database, paths)
        archive = service.create_archive()
        with zipfile.ZipFile(archive) as bundle:
            bundle.extract("hearttrace.db", tmp_path)
            manifest = json.loads(bundle.read("manifest.json").decode("utf-8"))
            samples_csv = bundle.read("samples.csv").decode("utf-8-sig")

        restored = Database(tmp_path / "hearttrace.db")
        try:
            stats = restored.stats()
            assert stats.session_count == manifest["session_count"]
            assert stats.sample_count == manifest["sample_count"]
            assert stats.sample_count == samples_csv.count("\n") - 1
        finally:
            restored.close()
