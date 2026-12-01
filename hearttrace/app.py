"""应用入口：日志、配置、数据库、Qt 窗口和演示模式初始化。"""

from __future__ import annotations

import argparse
import logging
import logging.handlers
import multiprocessing
import os
import platform
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QMessageBox

from . import APP_NAME, APP_NAME_EN, __version__
from .config import ConfigStore
from .monitor import MonitorController
from .paths import DataPaths
from .storage import Database
from .ui import theme
from .ui.icons import app_icon
from .ui.main_window import MainWindow

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hearttrace",
        description="心迹 HeartTrace —— 通过 BLE 接收手表心率广播的 Windows 桌面应用。",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="覆盖本地数据目录（默认 %%LOCALAPPDATA%%\\HeartTrace）",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="启动后立即进入演示模式（无需蓝牙硬件）",
    )
    parser.add_argument(
        "--no-tray",
        action="store_true",
        help="不创建系统托盘图标（开发调试用）",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def configure_logging(paths: DataPaths) -> None:
    """文件日志按大小轮转，控制台只在非窗口化环境输出。"""

    paths.ensure()
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for handler in list(root.handlers):
        root.removeHandler(handler)

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler = logging.handlers.RotatingFileHandler(
        paths.log_file,
        maxBytes=2 * 1024 * 1024,
        backupCount=4,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)

    # 打包后的 --windowed 程序没有控制台，stderr 可能为 None。
    if sys.stderr is not None:
        console = logging.StreamHandler()
        console.setFormatter(formatter)
        root.addHandler(console)


def _set_windows_app_id() -> None:
    """让 Windows 任务栏使用应用自己的图标分组，而不是 python.exe。"""

    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "HeartTrace.HeartRateStudio.1"
        )
    except Exception:  # noqa: BLE001 - 仅影响任务栏外观
        pass


def _install_exception_hook(app: QApplication, log_file: Path) -> None:
    """未捕获异常写日志并给用户可操作提示，避免窗口直接消失。"""

    def hook(exc_type, exc_value, exc_tb) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        details = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        logger.critical("未捕获异常:\n%s", details)
        QMessageBox.critical(
            None,
            f"{APP_NAME}遇到问题",
            "程序遇到未处理的错误。\n\n"
            f"错误：{exc_value}\n\n"
            f"日志已保存到：\n{log_file}\n\n"
            "如果问题反复出现，请把日志文件发给开发者。",
        )

    sys.excepthook = hook


def _fit_to_screen(window: MainWindow) -> None:
    """常见笔记本分辨率下不要把窗口撑出屏幕。"""

    screen = QGuiApplication.primaryScreen()
    if screen is None:
        return
    available = screen.availableGeometry()
    width = min(1360, max(1180, available.width() - 48))
    height = min(856, max(640, available.height() - 72))
    window.resize(width, height)
    frame = window.frameGeometry()
    frame.moveCenter(available.center())
    window.move(frame.topLeft())


def main(argv: list[str] | None = None) -> int:
    multiprocessing.freeze_support()
    args = build_parser().parse_args(argv)

    paths = DataPaths.from_root(args.data_dir).ensure()
    configure_logging(paths)
    logger.info(
        "启动 %s v%s | Python %s | %s",
        APP_NAME_EN,
        __version__,
        platform.python_version(),
        platform.platform(),
    )

    _set_windows_app_id()
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv if argv is None else [sys.argv[0], *argv])
    app.setApplicationName(APP_NAME)
    # 不要设置 applicationDisplayName：Windows 会把它追加到 windowTitle 后面，
    # 导致标题显示成“心迹 · 心率广播工作站 v1.1.0 · 心迹 · 心率广播工作站”。
    app.setOrganizationName("HeartTrace Studio")
    app.setApplicationVersion(__version__)
    app.setWindowIcon(app_icon())
    app.setQuitOnLastWindowClosed(False)
    _install_exception_hook(app, paths.log_file)

    database: Database | None = None
    controller: MonitorController | None = None
    window: MainWindow | None = None
    try:
        config = ConfigStore.load(paths.config)
        if config.load_warning:
            logger.warning(config.load_warning)
        resolved_theme = theme.apply_theme(app, config.settings.theme_mode)
        logger.info("主题: %s（当前 %s）", config.settings.theme_mode, resolved_theme)
        database = Database(paths.database)
        repaired = database.finalize_orphan_sessions()
        if repaired:
            logger.info("已自动收尾 %s 个上次异常退出的会话", repaired)
        controller = MonitorController(database, config, enable_bluetooth=True)
        window = MainWindow(
            controller,
            database,
            config,
            paths,
            enable_tray=not args.no_tray,
        )
        _fit_to_screen(window)
        window.show()
        if config.load_warning:
            QTimer.singleShot(
                500,
                lambda: window.toast.show_message(config.load_warning, 4200),
            )
        if args.demo:
            QTimer.singleShot(350, controller.start_demo)
        logger.info("界面已显示，数据目录: %s", paths.root)
        exit_code = app.exec()
        logger.info("应用退出，代码 %s", exit_code)
        return int(exit_code)
    except Exception as exc:  # noqa: BLE001 - 启动失败必须给出清晰提示
        logger.exception("应用初始化失败")
        QMessageBox.critical(
            None,
            f"{APP_NAME}无法启动",
            f"启动失败：{exc}\n\n请确认数据目录可写：\n{paths.root}\n\n日志：{paths.log_file}",
        )
        if window is not None:
            window.shutdown()
        elif controller is not None:
            controller.shutdown()
        elif database is not None:
            database.close()
        return 1
    finally:
        # 用户通过任务管理器以外的方式结束、或异常分支时，确保服务释放。
        if window is not None:
            window.shutdown()
        elif controller is not None:
            try:
                controller.shutdown()
            except Exception:  # noqa: BLE001
                pass
        elif database is not None:
            try:
                database.close()
            except Exception:  # noqa: BLE001
                pass


if __name__ == "__main__":
    raise SystemExit(main())
