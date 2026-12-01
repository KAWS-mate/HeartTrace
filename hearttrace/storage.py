"""SQLite 持久化层。

数据库结构（schema v1）：

``sessions``
    每次监测对话的元信息。连接成功且收到第一条数据时创建，断开或退出时补齐
    ``ended_at``。设备名称、地址、数据来源（ble/demo）一并保存。
``samples``
    原始秒级心率样本。保留 RR 间期 JSON 和接触状态，便于未来扩展分析。
``app_meta``
    迁移/维护信息（当前使用 SQLite 内置的 ``PRAGMA user_version``）。

所有时间在磁盘上保存为 UTC ISO8601 字符串（毫秒精度，Z 结尾），
读取时转换回本地 aware datetime。分钟聚合使用 SQLite ``localtime``，
使图表显示当前电脑本地时区下的钟点。
"""

from __future__ import annotations

import json
import logging
import sqlite3
import uuid
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta
from pathlib import Path

from .domain import (
    HeartSample,
    MinuteBucket,
    PeriodSummary,
    SessionRecord,
    StorageStats,
    parse_db_time,
    to_utc_iso,
)

logger = logging.getLogger(__name__)

_SCHEMA_VERSION = 1

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sessions (
    id              TEXT PRIMARY KEY,
    started_at      TEXT NOT NULL,
    ended_at        TEXT,
    device_name     TEXT NOT NULL DEFAULT '',
    device_address  TEXT NOT NULL DEFAULT '',
    source          TEXT NOT NULL DEFAULT 'ble',
    note            TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS samples (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    ts_utc      TEXT NOT NULL,
    bpm         INTEGER NOT NULL CHECK (bpm BETWEEN 1 AND 300),
    rr_ms       TEXT NOT NULL DEFAULT '[]',
    contact     INTEGER,
    energy_kj   INTEGER
);

CREATE INDEX IF NOT EXISTS idx_samples_session_ts
    ON samples(session_id, ts_utc);
CREATE INDEX IF NOT EXISTS idx_samples_ts
    ON samples(ts_utc);
CREATE INDEX IF NOT EXISTS idx_sessions_started
    ON sessions(started_at DESC);

CREATE TABLE IF NOT EXISTS app_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

_SESSION_SELECT = """
SELECT
    s.id, s.started_at, s.ended_at, s.device_name, s.device_address,
    s.source, s.note,
    COUNT(sa.id) AS sample_count,
    AVG(sa.bpm) AS avg_bpm,
    MIN(sa.bpm) AS min_bpm,
    MAX(sa.bpm) AS max_bpm
FROM sessions s
LEFT JOIN samples sa ON sa.session_id = s.id
"""


def local_day_bounds(day: date) -> tuple[datetime, datetime]:
    """给定本地日期，返回 [当天 00:00, 次日 00:00) 的 aware 时间。"""

    start = datetime.combine(day, time.min).astimezone()
    end = datetime.combine(day + timedelta(days=1), time.min).astimezone()
    return start, end


def _contact_to_db(value: bool | None) -> int | None:
    if value is None:
        return None
    return 1 if value else 0


def _contact_from_db(value: int | None) -> bool | None:
    if value is None:
        return None
    return bool(value)


class Database:
    """应用唯一的 SQLite 访问入口。

    该类不是线程安全的。按照当前架构，它只在 Qt 主线程使用；
    BLE 回调线程通过 Qt signal 把样本送回主线程。
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._closed = False
        self._connection = sqlite3.connect(str(self.path), timeout=15.0)
        self._connection.row_factory = sqlite3.Row
        self._configure()
        self._migrate()

    def _configure(self) -> None:
        cursor = self._connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=10000")
        self._connection.commit()

    def _migrate(self) -> None:
        """以 user_version 管理结构版本，后续大版本可在此追加迁移。"""

        current = int(self._connection.execute("PRAGMA user_version").fetchone()[0])
        if current == 0:
            self._connection.executescript(_SCHEMA_SQL)
            self._connection.execute(f"PRAGMA user_version={_SCHEMA_VERSION}")
            self._connection.commit()
            logger.info("已初始化数据库结构 v%s: %s", _SCHEMA_VERSION, self.path)
        elif current > _SCHEMA_VERSION:
            logger.warning(
                "数据库版本 %s 高于当前程序支持的 %s，将以兼容方式打开",
                current,
                _SCHEMA_VERSION,
            )

    # ------------------------------------------------------------------
    # 会话
    # ------------------------------------------------------------------
    def start_session(
        self,
        device_name: str,
        device_address: str = "",
        source: str = "ble",
        started_at: datetime | None = None,
    ) -> SessionRecord:
        started_at = started_at or datetime.now().astimezone()
        session = SessionRecord(
            id=uuid.uuid4().hex,
            started_at=started_at,
            device_name=device_name.strip() or "未知设备",
            device_address=device_address.strip(),
            source=source,
        )
        with self._connection:
            self._connection.execute(
                """
                INSERT INTO sessions
                    (id, started_at, device_name, device_address, source)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    session.id,
                    to_utc_iso(session.started_at),
                    session.device_name,
                    session.device_address,
                    session.source,
                ),
            )
        logger.info("开始会话 %s：%s (%s)", session.id[:8], session.device_name, source)
        return session

    def end_session(self, session_id: str, ended_at: datetime | None = None) -> None:
        ended = ended_at or datetime.now().astimezone()
        with self._connection:
            self._connection.execute(
                """
                UPDATE sessions SET ended_at = ?
                WHERE id = ? AND ended_at IS NULL
                """,
                (to_utc_iso(ended), session_id),
            )

    def finalize_orphan_sessions(self) -> int:
        """启动时修复异常退出留下的未结束会话。

        用该会话最后一条样本时间作为结束时间；没有样本则用开始时间。
        返回修复数量。正常结束的会话不受影响。
        """

        with self._connection:
            rows = self._connection.execute(
                "SELECT id FROM sessions WHERE ended_at IS NULL"
            ).fetchall()
            for row in rows:
                self._connection.execute(
                    """
                    UPDATE sessions
                    SET ended_at = COALESCE(
                            (SELECT MAX(ts_utc) FROM samples
                             WHERE session_id = sessions.id),
                            started_at
                        ),
                        note = CASE
                            WHEN note = '' THEN '应用上次未正常退出，已自动结束'
                            ELSE note
                        END
                    WHERE id = ?
                    """,
                    (row["id"],),
                )
        if rows:
            logger.info("已收尾 %s 个未结束会话", len(rows))
        return len(rows)

    def add_sample(self, session_id: str, sample: HeartSample) -> int:
        """写入一条样本，返回 SQLite 行号。"""

        with self._connection:
            cursor = self._connection.execute(
                """
                INSERT INTO samples
                    (session_id, ts_utc, bpm, rr_ms, contact, energy_kj)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    to_utc_iso(sample.timestamp),
                    sample.bpm,
                    json.dumps(list(sample.rr_intervals_ms), separators=(",", ":")),
                    _contact_to_db(sample.sensor_contact),
                    sample.energy_expended_kj,
                ),
            )
        return int(cursor.lastrowid)

    def set_session_note(self, session_id: str, note: str) -> None:
        with self._connection:
            self._connection.execute(
                "UPDATE sessions SET note = ? WHERE id = ?", (note.strip(), session_id)
            )

    def get_session(self, session_id: str) -> SessionRecord | None:
        row = self._connection.execute(
            _SESSION_SELECT + " WHERE s.id = ? GROUP BY s.id", (session_id,)
        ).fetchone()
        return self._row_to_session(row) if row else None

    def list_sessions(
        self,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[SessionRecord]:
        """按开始时间倒序列出会话；范围用于历史页筛选。"""

        clauses: list[str] = []
        values: list[object] = []
        if start is not None:
            clauses.append("s.started_at >= ?")
            values.append(to_utc_iso(start))
        if end is not None:
            clauses.append("s.started_at < ?")
            values.append(to_utc_iso(end))
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = _SESSION_SELECT + where + " GROUP BY s.id ORDER BY s.started_at DESC LIMIT ? OFFSET ?"
        values.extend([max(1, int(limit)), max(0, int(offset))])
        rows = self._connection.execute(sql, values).fetchall()
        return [self._row_to_session(row) for row in rows]

    def recent_sessions(self, limit: int = 4) -> list[SessionRecord]:
        return self.list_sessions(limit=limit)

    def _row_to_session(self, row: sqlite3.Row) -> SessionRecord:
        return SessionRecord(
            id=row["id"],
            started_at=parse_db_time(row["started_at"]),
            ended_at=parse_db_time(row["ended_at"]) if row["ended_at"] else None,
            device_name=row["device_name"] or "未知设备",
            device_address=row["device_address"] or "",
            source=row["source"] or "ble",
            note=row["note"] or "",
            sample_count=int(row["sample_count"] or 0),
            avg_bpm=float(row["avg_bpm"]) if row["avg_bpm"] is not None else None,
            min_bpm=int(row["min_bpm"]) if row["min_bpm"] is not None else None,
            max_bpm=int(row["max_bpm"]) if row["max_bpm"] is not None else None,
        )

    # ------------------------------------------------------------------
    # 图表 / 样本
    # ------------------------------------------------------------------
    def get_session_samples(self, session_id: str) -> list[HeartSample]:
        rows = self._connection.execute(
            """
            SELECT ts_utc, bpm, rr_ms, contact, energy_kj
            FROM samples WHERE session_id = ? ORDER BY ts_utc ASC
            """,
            (session_id,),
        ).fetchall()
        samples: list[HeartSample] = []
        for row in rows:
            try:
                rr_raw = json.loads(row["rr_ms"] or "[]")
                rr = tuple(int(value) for value in rr_raw)
            except (ValueError, TypeError, json.JSONDecodeError):
                rr = ()
            samples.append(
                HeartSample(
                    timestamp=parse_db_time(row["ts_utc"]),
                    bpm=int(row["bpm"]),
                    rr_intervals_ms=rr,
                    sensor_contact=_contact_from_db(row["contact"]),
                    energy_expended_kj=row["energy_kj"],
                )
            )
        return samples

    def minute_buckets(
        self,
        start: datetime,
        end: datetime,
        session_id: str | None = None,
    ) -> list[MinuteBucket]:
        """按本地分钟聚合 [start, end)。

        返回的 ``minute`` 是本地时区 aware datetime，方便图表按 HH:mm 标注。
        """

        params: list[object] = [to_utc_iso(start), to_utc_iso(end)]
        session_clause = ""
        if session_id:
            session_clause = " AND session_id = ?"
            params.append(session_id)
        rows = self._connection.execute(
            f"""
            SELECT
                strftime('%Y-%m-%dT%H:%M:00', ts_utc, 'localtime') AS minute_local,
                AVG(bpm) AS avg_bpm,
                MIN(bpm) AS min_bpm,
                MAX(bpm) AS max_bpm,
                COUNT(*) AS sample_count
            FROM samples
            WHERE ts_utc >= ? AND ts_utc < ?{session_clause}
            GROUP BY minute_local
            ORDER BY minute_local ASC
            """,
            params,
        ).fetchall()

        buckets: list[MinuteBucket] = []
        for row in rows:
            naive = datetime.fromisoformat(row["minute_local"])
            local = naive.replace(tzinfo=datetime.now().astimezone().tzinfo)
            buckets.append(
                MinuteBucket(
                    minute=local,
                    avg_bpm=float(row["avg_bpm"]),
                    min_bpm=int(row["min_bpm"]),
                    max_bpm=int(row["max_bpm"]),
                    sample_count=int(row["sample_count"]),
                )
            )
        return buckets

    def buckets_for_session(
        self,
        session_id: str,
        window_minutes: int | None = None,
        until: datetime | None = None,
    ) -> list[MinuteBucket]:
        """取某会话的分钟曲线；给实时卡片用最近 N 分钟。"""

        end = until or datetime.now().astimezone()
        if window_minutes:
            start = end - timedelta(minutes=window_minutes)
        else:
            session = self.get_session(session_id)
            start = session.started_at if session else end - timedelta(days=1)
        return self.minute_buckets(start, end + timedelta(seconds=1), session_id)

    # ------------------------------------------------------------------
    # 概览统计
    # ------------------------------------------------------------------
    def samples_in_range(
        self, start: datetime, end: datetime
    ) -> tuple[int, float | None, int | None, int | None]:
        row = self._connection.execute(
            """
            SELECT COUNT(*) AS sample_count, AVG(bpm) AS avg_bpm,
                   MIN(bpm) AS min_bpm, MAX(bpm) AS max_bpm
            FROM samples WHERE ts_utc >= ? AND ts_utc < ?
            """,
            (to_utc_iso(start), to_utc_iso(end)),
        ).fetchone()
        return (
            int(row["sample_count"] or 0),
            float(row["avg_bpm"]) if row["avg_bpm"] is not None else None,
            int(row["min_bpm"]) if row["min_bpm"] is not None else None,
            int(row["max_bpm"]) if row["max_bpm"] is not None else None,
        )

    def period_summary(self, start: datetime, end: datetime) -> PeriodSummary:
        """汇总指定时间段的心率与活跃时长。

        活跃时长按每个与会话相交的自然时间累计，不使用样本数量估算。
        """

        sample_count, avg_bpm, min_bpm, max_bpm = self.samples_in_range(start, end)
        sessions = self._connection.execute(
            """
            SELECT s.id, s.started_at, s.ended_at,
                   (SELECT MAX(ts_utc) FROM samples sa WHERE sa.session_id = s.id)
                       AS last_sample_at
            FROM sessions s
            WHERE s.started_at < ?
              AND (s.ended_at IS NULL OR s.ended_at >= ?)
            """,
            (to_utc_iso(end), to_utc_iso(start)),
        ).fetchall()

        now = datetime.now().astimezone()
        active_seconds = 0
        for row in sessions:
            session_start = parse_db_time(row["started_at"])
            end_raw = row["ended_at"] or row["last_sample_at"]
            session_end = parse_db_time(end_raw) if end_raw else now
            overlap_start = max(session_start, start)
            overlap_end = min(session_end, end)
            active_seconds += max(0, int((overlap_end - overlap_start).total_seconds()))

        return PeriodSummary(
            session_count=len(sessions),
            sample_count=sample_count,
            avg_bpm=avg_bpm,
            min_bpm=min_bpm,
            max_bpm=max_bpm,
            active_seconds=active_seconds,
        )

    def stats(self) -> StorageStats:
        counts = self._connection.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM sessions) AS session_count,
                (SELECT COUNT(*) FROM samples) AS sample_count,
                (SELECT MIN(ts_utc) FROM samples) AS first_at,
                (SELECT MAX(ts_utc) FROM samples) AS last_at
            """
        ).fetchone()
        # WAL 模式下刚写入的数据可能尚在主库旁的 -wal 文件里，统计时一并计算。
        size = 0
        for candidate in (self.path, Path(str(self.path) + "-wal")):
            try:
                size += candidate.stat().st_size
            except OSError:
                pass
        return StorageStats(
            db_size_bytes=size,
            session_count=int(counts["session_count"] or 0),
            sample_count=int(counts["sample_count"] or 0),
            first_sample_at=(parse_db_time(counts["first_at"]) if counts["first_at"] else None),
            last_sample_at=(parse_db_time(counts["last_at"]) if counts["last_at"] else None),
        )

    def latest_daily_summaries(self, days: int = 7) -> list[tuple[date, int, float | None]]:
        """按本地日期聚合最近若干天，供未来的周趋势扩展使用。"""

        if days <= 0:
            return []
        local_start = (datetime.now().astimezone() - timedelta(days=days - 1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        rows = self._connection.execute(
            """
            SELECT date(ts_utc, 'localtime') AS local_day,
                   COUNT(*) AS sample_count, AVG(bpm) AS avg_bpm
            FROM samples WHERE ts_utc >= ?
            GROUP BY local_day ORDER BY local_day ASC
            """,
            (to_utc_iso(local_start),),
        ).fetchall()
        results: list[tuple[date, int, float | None]] = []
        for row in rows:
            results.append(
                (
                    date.fromisoformat(row["local_day"]),
                    int(row["sample_count"]),
                    float(row["avg_bpm"]) if row["avg_bpm"] is not None else None,
                )
            )
        return results

    # ------------------------------------------------------------------
    def backup_to(self, destination: Path) -> Path:
        """使用 SQLite 在线备份 API 生成一致快照（即使 WAL 尚未合并）。"""

        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        target = sqlite3.connect(str(destination))
        try:
            with target:
                self._connection.backup(target)
        finally:
            target.close()
        return destination

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._connection.commit()
        finally:
            self._connection.close()
            logger.debug("数据库已关闭")

    def __enter__(self) -> Database:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


def sample_to_csv_rows(samples: Sequence[HeartSample], source: str = "") -> list[list[str]]:
    """把样本转成 CSV 行，可供归档/导出复用。"""

    rows: list[list[str]] = []
    for sample in samples:
        contact = (
            "未检测"
            if sample.sensor_contact is None
            else ("接触良好" if sample.sensor_contact else "未接触")
        )
        rows.append(
            [
                sample.timestamp.astimezone().strftime("%Y-%m-%d %H:%M:%S"),
                str(sample.bpm),
                contact,
                " ".join(str(rr) for rr in sample.rr_intervals_ms),
                source,
            ]
        )
    return rows
