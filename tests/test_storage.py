"""SQLite 持久化与概览统计测试。"""

from __future__ import annotations

from datetime import timedelta

from hearttrace.domain import HeartSample, now_local


class TestSessions:
    def test_sessions_are_ordered_and_aggregated(self, database):
        sessions = database.list_sessions()
        assert len(sessions) == 2
        assert sessions[0].started_at > sessions[1].started_at
        assert sessions[0].sample_count == 120
        assert sessions[0].avg_bpm is not None
        assert sessions[0].ended_at is not None

    def test_get_missing_session(self, database):
        assert database.get_session("does-not-exist") is None

    def test_session_note(self, database):
        session = database.list_sessions()[0]
        database.set_session_note(session.id, "晨跑")
        assert database.get_session(session.id).note == "晨跑"

    def test_orphan_session_is_closed_on_startup(self, paths):
        from hearttrace.storage import Database

        db = Database(paths.database)
        start = now_local() - timedelta(minutes=3)
        orphan = db.start_session("Orphan", "11:22", "ble", start)
        db.add_sample(
            orphan.id,
            HeartSample(timestamp=start + timedelta(seconds=1), bpm=70),
        )
        repaired = db.finalize_orphan_sessions()
        assert repaired >= 1
        after = db.get_session(orphan.id)
        assert after.ended_at is not None
        assert "未正常退出" in after.note
        # 已结束的会话不应再次修复。
        assert db.finalize_orphan_sessions() == 0
        db.close()


class TestSamplesAndBuckets:
    def test_minute_buckets(self, database, local_base):
        session = database.list_sessions()[0]
        buckets = database.minute_buckets(
            session.started_at - timedelta(minutes=1),
            session.ended_at + timedelta(minutes=1),
            session.id,
        )
        assert len(buckets) == 2
        assert all(bucket.sample_count > 0 for bucket in buckets)
        assert buckets[0].min_bpm <= buckets[0].avg_bpm <= buckets[0].max_bpm
        assert buckets[0].minute.tzinfo is not None

    def test_buckets_for_session_window(self, database):
        session = database.list_sessions()[0]
        buckets = database.buckets_for_session(session.id, window_minutes=5)
        assert isinstance(buckets, list)

    def test_sample_roundtrip_rr(self, database, local_base):
        session = database.list_sessions()[0]
        samples = database.get_session_samples(session.id)
        assert len(samples) == 120
        assert samples[0].rr_intervals_ms == (800,)
        assert samples[0].sensor_contact is True

    def test_period_summary(self, database, local_base):
        start = local_base - timedelta(hours=3)
        end = now_local() + timedelta(minutes=1)
        summary = database.period_summary(start, end)
        assert summary.session_count == 2
        assert summary.sample_count == 240
        assert summary.min_bpm <= summary.avg_bpm <= summary.max_bpm
        assert summary.active_seconds >= 240

    def test_empty_period_summary(self, database):
        start = now_local() - timedelta(days=10)
        end = start + timedelta(seconds=1)
        summary = database.period_summary(start, end)
        assert summary.session_count == 0
        assert summary.avg_bpm is None

    def test_stats(self, database):
        stats = database.stats()
        assert stats.session_count == 2
        assert stats.sample_count == 240
        assert stats.db_size_bytes > 0
        assert stats.first_sample_at is not None

    def test_backup_snapshot(self, database, tmp_path):
        target = tmp_path / "backup.db"
        database.backup_to(target)
        assert target.exists()
        from hearttrace.storage import Database

        copy = Database(target)
        assert copy.stats().sample_count == 240
        copy.close()

    def test_csv_row_times_are_local(self, database):
        from hearttrace.storage import sample_to_csv_rows

        session = database.list_sessions()[0]
        rows = sample_to_csv_rows(database.get_session_samples(session.id))
        assert rows
        assert len(rows[0]) == 5
        assert ":" in rows[0][0]
