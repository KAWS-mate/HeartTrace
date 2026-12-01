"""测试环境配置与共享 fixture。"""

from __future__ import annotations

import os

# 必须在导入 PySide6 前指定无界面平台，保证 CI/服务器也能运行 UI 测试。
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import datetime, timedelta  # noqa: E402

import pytest  # noqa: E402

from hearttrace.config import AppSettings, ConfigStore  # noqa: E402
from hearttrace.domain import HeartSample  # noqa: E402
from hearttrace.paths import DataPaths  # noqa: E402
from hearttrace.storage import Database  # noqa: E402


@pytest.fixture()
def local_base() -> datetime:
    """整分钟、无微秒的本地时间，便于断言分钟聚合。"""

    return datetime.now().astimezone().replace(second=0, microsecond=0) - timedelta(minutes=10)


@pytest.fixture()
def paths(tmp_path) -> DataPaths:
    return DataPaths.from_root(tmp_path / "data").ensure()


@pytest.fixture()
def database(paths, local_base):
    db = Database(paths.database)
    # 预填两个历史会话，覆盖分钟跨度和筛选测试。
    for offset, avg in ((60, 82), (10, 96)):
        start = local_base - timedelta(minutes=offset)
        session = db.start_session("Test Watch", "AA:BB:CC:DD", "ble", start)
        for second in range(120):
            db.add_sample(
                session.id,
                HeartSample(
                    timestamp=start + timedelta(seconds=second),
                    bpm=round(avg + (second % 7) - 3),
                    sensor_contact=True,
                    rr_intervals_ms=(800,),
                ),
            )
        db.end_session(session.id, start + timedelta(seconds=120))
    yield db
    db.close()


@pytest.fixture()
def config(paths) -> ConfigStore:
    store = ConfigStore(path=paths.config, settings=AppSettings())
    return store
