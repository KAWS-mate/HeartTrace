"""心迹（HeartTrace）—— 蓝牙心率广播桌面工作站。

该包分为四层：
- domain：与框架无关的数据模型、BLE 心率协议解析和统计规则；
- storage / archive：SQLite 持久化与归档导出；
- services：蓝牙线程、演示数据源和会话编排；
- ui：PySide6 界面（主窗口、图表、浮窗等）。

入口请见 ``hearttrace.app.main``。
"""

from __future__ import annotations

from pathlib import Path

__all__ = ["APP_NAME", "APP_NAME_EN", "__version__"]


def _read_version() -> str:
    """优先读取仓库根目录的 VERSION，打包后回退到内置版本号。

    保持单一版本来源，方便发布脚本与界面标题使用同一版本。
    """

    version_file = Path(__file__).resolve().parent.parent / "VERSION"
    try:
        return version_file.read_text(encoding="utf-8").lstrip("\ufeff").strip()
    except OSError:
        return "1.1.1"


APP_NAME = "心迹"
APP_NAME_EN = "HeartTrace"
__version__ = _read_version()
