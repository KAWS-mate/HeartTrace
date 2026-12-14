"""生成 README / 文档使用的界面截图。

用法：
    .\\.venv\\Scripts\\python.exe scripts\\capture_screenshots.py
    .\\.venv\\Scripts\\python.exe scripts\\capture_screenshots.py --data-dir C:\\HeartTraceDemo

脚本写入**演示数据**后再截图，不会读写真实用户数据。默认使用临时目录；
如果通过 ``--data-dir`` 指定目录，该目录必须为空。

输出：
- 01-live.png（深色）、06-live-light.png（浅色）
- 02-history.png、03-archive.png、04-settings.png
- 07-scan-devices.png / 08-scan-expanded.png
- 05-floating.png（深色玻璃浮窗叠加在主界面截图上）
- 09-floating-light.png
- 10/11-floating*-detail.png（浮窗透明度细节裁切）
- 12-floating-large.png（放大后的浮窗，内容同步缩放）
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

from PIL import Image  # noqa: E402
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from hearttrace.config import ConfigStore  # noqa: E402
from hearttrace.domain import DiscoveredDevice, HeartSample, now_local  # noqa: E402
from hearttrace.monitor import MonitorController  # noqa: E402
from hearttrace.paths import DataPaths  # noqa: E402
from hearttrace.storage import Database  # noqa: E402
from hearttrace.ui import theme  # noqa: E402
from hearttrace.ui.dialogs import DeviceDialog  # noqa: E402
from hearttrace.ui.main_window import MainWindow  # noqa: E402

OUTPUT_DIR = ROOT / "assets" / "screenshots"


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

    # 今天早上的记录（真实蓝牙来源）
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
    """构造一次进行中的演示会话，返回最后一条样本。"""

    now = now_local().replace(microsecond=0)
    controller.start_demo()
    controller._simulator.stop()
    controller._simulator._running = False

    start = now - timedelta(minutes=30)
    session = database.start_session("演示心率带", "DEMO", "demo", start)
    controller._active_session = session
    controller.session_started.emit(session)

    random.seed(7)
    last: HeartSample | None = None
    for second in range(30 * 60):
        if second >= 25 * 60:
            # 最后 5 分钟从 108 缓慢爬升到 124，截图上呈现有活力的尾段。
            progress = (second - 25 * 60) / (5 * 60)
            bpm = round(108 + progress * 16 + random.uniform(-1.4, 1.4))
        else:
            bpm = round(
                96 + 24 * math.sin(second / 200) + 7 * math.sin(second / 24) + random.uniform(-2, 2)
            )
        bpm = max(64, min(132, bpm))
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


def compose_float(background_path: Path, float_path: Path, output_path: Path) -> None:
    """把带 alpha 的浮窗截图叠加在主界面截图上，展示真实透明效果。"""

    background = Image.open(background_path).convert("RGBA")
    overlay = Image.open(float_path).convert("RGBA")
    x = background.width - overlay.width - 128
    y = background.height - overlay.height - 98
    background.alpha_composite(overlay, (x, y))
    background.convert("RGB").save(output_path)


def crop_float_detail(composite_path: Path, output_path: Path) -> None:
    image = Image.open(composite_path)
    # 截取浮窗及其下方图表/最近记录，便于文档中观察玻璃透明度。
    left = max(0, image.width - 620)
    top = max(0, image.height - 315)
    image.crop((left, top, image.width, image.height)).save(output_path)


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
    config.settings.theme_mode = "dark"
    config.save()
    controller = MonitorController(database, config, enable_bluetooth=False)
    app = QApplication(sys.argv[:1])
    theme.apply_theme(app, "dark")
    window = MainWindow(controller, database, config, paths, enable_tray=False)
    window.resize(1380, 870)
    window.show()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    state: dict[str, object] = {}
    raw_float_light = OUTPUT_DIR / "_float-raw-light.png"
    raw_float_dark = OUTPUT_DIR / "_float-raw-dark.png"

    def save_main(filename: str) -> None:
        window.grab().save(str(OUTPUT_DIR / filename))

    def capture_dark() -> None:
        state["latest"] = seed_active_demo(controller, database)
        window.live_page.refresh_all()
        window._update_status(controller.state.value, controller.detail)
        QTimer.singleShot(500, step_dark_main)

    def step_dark_main() -> None:
        save_main("01-live.png")
        config.settings.theme_mode = "light"
        config.save()
        window._apply_theme_change("light", show_toast=False)
        QTimer.singleShot(600, step_light_main)

    def step_light_main() -> None:
        save_main("06-live-light.png")
        window._switch_page(1)
        QTimer.singleShot(350, step_history)

    def step_history() -> None:
        save_main("02-history.png")
        window._switch_page(2)
        try:
            window.archive_service.create_archive()
        except Exception as exc:  # noqa: BLE001
            print("创建归档失败:", exc)
        window.archive_page.refresh()
        QTimer.singleShot(350, step_archive)

    def step_archive() -> None:
        save_main("03-archive.png")
        window._switch_page(3)
        QTimer.singleShot(350, step_settings)

    def step_settings() -> None:
        save_main("04-settings.png")
        open_scan_dialog()

    def open_scan_dialog() -> None:
        # 截图使用合成设备；禁止真实扫描。
        controller.request_scan = lambda: None
        state["dialog"] = DeviceDialog(controller, window)
        dialog = state["dialog"]
        assert isinstance(dialog, DeviceDialog)
        dialog.show()

        def fill() -> None:
            dialog._on_devices(
                [
                    DiscoveredDevice(
                        "AA:BB:CC:DD:EE:FF",
                        "Xiaomi Watch S4 A076",
                        -54,
                        True,
                        ("0000180d-0000-1000-8000-00805f9b34fb",),
                    ),
                    DiscoveredDevice("AA:BB:CC:DD:EE:02", "Demo Fitness Band", -45, False),
                    DiscoveredDevice("AA:BB:CC:DD:EE:03", "LAPTOP-DEMO-01", -71, False),
                    DiscoveredDevice("AA:BB:CC:DD:EE:04", "LAPTOP-DEMO-02", -75, False),
                    DiscoveredDevice("AA:BB:CC:DD:EE:05", "Unknown BLE Device", -80, False),
                ]
            )
            dialog._on_scan_state(False)
            QTimer.singleShot(300, capture_scan_collapsed)

        QTimer.singleShot(250, fill)

    def capture_scan_collapsed() -> None:
        dialog = state.get("dialog")
        assert isinstance(dialog, DeviceDialog)
        dialog.grab().save(str(OUTPUT_DIR / "07-scan-devices.png"))
        dialog.other_toggle.setChecked(True)
        QTimer.singleShot(300, capture_scan_expanded)

    def capture_scan_expanded() -> None:
        dialog = state.get("dialog")
        assert isinstance(dialog, DeviceDialog)
        dialog.grab().save(str(OUTPUT_DIR / "08-scan-expanded.png"))
        dialog.close()
        state.pop("dialog", None)
        window._switch_page(0)
        window.float_window.show()
        QTimer.singleShot(300, capture_float_light)

    def capture_float_light() -> None:
        latest = state.get("latest")
        assert isinstance(latest, HeartSample)
        window.float_window.update_reading(latest, config.settings.max_heart_rate)
        window.float_window.grab().save(str(raw_float_light))
        config.settings.theme_mode = "dark"
        config.save()
        window._apply_theme_change("dark", show_toast=False)
        QTimer.singleShot(600, capture_float_dark)

    def capture_float_dark() -> None:
        latest = state.get("latest")
        assert isinstance(latest, HeartSample)
        window.float_window.show()
        window.float_window.update_reading(latest, config.settings.max_heart_rate)
        QTimer.singleShot(250, save_floats)

    def save_floats() -> None:
        window.float_window.grab().save(str(raw_float_dark))
        window.grab().save(str(OUTPUT_DIR / "01-live.png"))
        compose_float(OUTPUT_DIR / "01-live.png", raw_float_dark, OUTPUT_DIR / "05-floating.png")
        compose_float(
            OUTPUT_DIR / "06-live-light.png",
            raw_float_light,
            OUTPUT_DIR / "09-floating-light.png",
        )
        crop_float_detail(OUTPUT_DIR / "05-floating.png", OUTPUT_DIR / "10-floating-detail.png")
        crop_float_detail(
            OUTPUT_DIR / "09-floating-light.png",
            OUTPUT_DIR / "11-floating-light-detail.png",
        )
        window.float_window.resize(380, 210)
        QTimer.singleShot(300, save_large_float)

    def save_large_float() -> None:
        raw_large = OUTPUT_DIR / "_float-raw-large.png"
        window.float_window.grab().save(str(raw_large))
        compose_float(
            OUTPUT_DIR / "01-live.png",
            raw_large,
            OUTPUT_DIR / "12-floating-large.png",
        )
        for leftover in (raw_float_light, raw_float_dark):
            leftover.unlink(missing_ok=True)
        raw_large.unlink(missing_ok=True)
        finish()

    def finish() -> None:
        print("截图写入:", OUTPUT_DIR)
        window._quitting = True
        window.shutdown()
        window.float_window.close()
        window.close()
        app.quit()

    QTimer.singleShot(700, capture_dark)
    app.exec()

    if temp_dir:
        shutil.rmtree(temp_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
