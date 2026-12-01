"""生成 README / 文档使用的界面截图。

用法：
    .\\.venv\\Scripts\\python.exe scripts\\capture_screenshots.py
    .\\.venv\\Scripts\\python.exe scripts\\capture_screenshots.py --data-dir C:\\HeartTraceDemo

脚本会写入**演示数据**后再截图，绝不会读写真实用户数据。默认使用临时目录，
如果通过 ``--data-dir`` 指定目录，请自行确认该目录没有重要数据。
"""

from __future__ import annotations

import argparse
import math
import random
import shutil
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from hearttrace.config import ConfigStore
from hearttrace.domain import HeartSample, now_local
from hearttrace.monitor import MonitorController
from hearttrace.paths import DataPaths
from hearttrace.storage import Database
from hearttrace.ui import theme
from hearttrace.ui.main_window import MainWindow

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "assets" / "screenshots"


def seed_history(database: Database) -> None:
    """构造 10 天跨度的历史会话，让列表、统计和归档截图都有内容。"""

    random.seed(2026)
    now = now_local().replace(microsecond=0)
    plans = (
        (1, 32, 91, "Amazfit GTR 4"),
        (2, 55, 86, "Polar H10"),
        (4, 24, 104, "Amazfit GTR 4"),
        (6, 18, 79, "HUAWEI WATCH GT 4"),
        (8, 44, 96, "Polar H10"),
        (9, 27, 88, "Amazfit GTR 4"),
    )
    for days_ago, minutes, avg, device in plans:
        start = (now - timedelta(days=days_ago)).replace(hour=18, minute=10, second=0)
        session = database.start_session(device, "AA:BB:CC:DD:EE:01", "ble", start)
        for second in range(minutes * 60):
            bpm = round(avg + 8 * math.sin(second / 55) + random.uniform(-4, 4))
            database.add_sample(
                session.id,
                HeartSample(
                    timestamp=start + timedelta(seconds=second),
                    bpm=max(45, min(190, bpm)),
                    sensor_contact=True,
                    rr_intervals_ms=(round(60_000 / max(45, bpm)),),
                ),
            )
        database.end_session(session.id, start + timedelta(minutes=minutes))

    # 今天早上的真实设备记录
    start = now.replace(hour=8, minute=12, second=0)
    session = database.start_session("Amazfit GTR 4", "AA:BB:CC:DD:EE:01", "ble", start)
    for second in range(25 * 60):
        bpm = round(82 + 7 * math.sin(second / 70) + random.uniform(-4, 4))
        database.add_sample(
            session.id,
            HeartSample(
                timestamp=start + timedelta(seconds=second),
                bpm=bpm,
                sensor_contact=True,
            ),
        )
    database.end_session(session.id, start + timedelta(minutes=25))


def seed_active_demo(controller: MonitorController, database: Database) -> HeartSample:
    """直接在控制器中构造一次进行中的演示会话，并返回最新样本。"""

    now = now_local().replace(microsecond=0)
    controller.start_demo()
    controller._simulator.stop()
    controller._simulator._running = False

    start = now - timedelta(minutes=38)
    session = database.start_session("演示心率带", "DEMO", "demo", start)
    controller._active_session = session
    controller.session_started.emit(session)

    random.seed(7)
    last: HeartSample | None = None
    for second in range(38 * 60):
        if second >= 35 * 60:
            # 最后 3 分钟逐渐爬升，让截图停在一个有活力的区间。
            progress = (second - 35 * 60) / (3 * 60)
            bpm = round(100 + progress * 24 + random.uniform(-2, 2))
        else:
            bpm = round(
                96 + 26 * math.sin(second / 220) + 7 * math.sin(second / 24) + random.uniform(-2, 2)
            )
        bpm = max(64, min(148, bpm))
        last = HeartSample(
            timestamp=start + timedelta(seconds=second),
            bpm=bpm,
            sensor_contact=True,
            rr_intervals_ms=(round(60_000 / bpm),),
            source="demo",
        )
        controller._on_sample(last)

    if last is None:
        raise RuntimeError("演示数据生成失败")
    return last


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=None)
    args = parser.parse_args()

    temp_dir: str | None = None
    if args.data_dir:
        data_root = args.data_dir.resolve()
    else:
        temp_dir = tempfile.mkdtemp(prefix="hearttrace-screenshot-")
        data_root = Path(temp_dir)

    paths = DataPaths.from_root(data_root).ensure()
    database = Database(paths.database)
    if database.stats().session_count > 0:
        database.close()
        print(
            "目标目录已包含心迹数据，为防止破坏真实记录，截图已取消。\n"
            "请换一个空目录：--data-dir C:\\HeartTraceDemo",
            file=sys.stderr,
        )
        return 1
    seed_history(database)
    config = ConfigStore.load(paths.config)
    config.settings.max_heart_rate = 190
    controller = MonitorController(database, config, enable_bluetooth=False)
    app = QApplication(sys.argv[:1])
    theme.apply_theme(app)
    window = MainWindow(controller, database, config, paths, enable_tray=False)
    window.resize(1380, 870)
    window.show()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    state: dict[str, object] = {}

    def save_main(filename: str, continuation) -> None:
        window.grab().save(str(OUTPUT_DIR / filename))
        QTimer.singleShot(80, continuation)

    def capture_live() -> None:
        state["latest"] = seed_active_demo(controller, database)
        window.live_page._refresh_chart()
        window.live_page.refresh_all()
        QTimer.singleShot(500, lambda: save_main("01-live.png", capture_history))

    def capture_history() -> None:
        window._switch_page(1)
        QTimer.singleShot(350, lambda: save_main("02-history.png", capture_archive))

    def capture_archive() -> None:
        window._switch_page(2)
        try:
            window.archive_service.create_archive()
        except Exception as exc:  # noqa: BLE001
            print("创建归档失败:", exc)
        window.archive_page.refresh()
        QTimer.singleShot(350, lambda: save_main("03-archive.png", capture_settings))

    def capture_settings() -> None:
        window._switch_page(3)
        QTimer.singleShot(350, lambda: save_main("04-settings.png", capture_float))

    def capture_float() -> None:
        window.float_window.show()
        window.float_window.raise_()
        latest = state.get("latest")
        if isinstance(latest, HeartSample):
            window.float_window.update_reading(latest, config.settings.max_heart_rate)

        def save_float() -> None:
            window.float_window.grab().save(str(OUTPUT_DIR / "05-floating.png"))
            finish()

        QTimer.singleShot(350, save_float)

    def finish() -> None:
        print("截图写入:", OUTPUT_DIR)
        window._quitting = True
        window.shutdown()
        window.float_window.close()
        window.close()
        app.quit()

    QTimer.singleShot(700, capture_live)
    app.exec()

    if temp_dir:
        shutil.rmtree(temp_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
