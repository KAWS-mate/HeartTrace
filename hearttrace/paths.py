"""应用数据目录与路径解析。

设计原则：
1. 用户数据绝不写入源码/安装目录，便于升级和迁移；
2. 允许通过 ``HEARTTRACE_DATA_DIR`` 或 ``--data-dir`` 覆盖目录（测试与便携使用）；
3. 所有目录在真正使用时才创建，不影响仅导入模块的场景。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

APP_DIR_NAME = "HeartTrace"


def default_data_dir() -> Path:
    """返回当前系统默认的本地数据根目录。

    Windows 使用 ``%LOCALAPPDATA%\\HeartTrace``；其他平台使用
    ``~/.local/share/HeartTrace``。这样卸载程序/替换源码不会误删数据。
    """

    env_override = os.environ.get("HEARTTRACE_DATA_DIR", "").strip()
    if env_override:
        return Path(env_override).expanduser().resolve()

    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
        return base / APP_DIR_NAME

    # 为未来跨平台开发和测试保留合理回退。
    return Path.home() / ".local" / "share" / APP_DIR_NAME


@dataclass(frozen=True, slots=True)
class DataPaths:
    """应用关键路径的只读集合。"""

    root: Path
    database: Path
    config: Path
    archives: Path
    exports: Path
    logs: Path
    log_file: Path

    @classmethod
    def from_root(cls, root: str | Path | None = None) -> DataPaths:
        root_path = Path(root).expanduser().resolve() if root else default_data_dir()
        return cls(
            root=root_path,
            database=root_path / "hearttrace.db",
            config=root_path / "config.json",
            archives=root_path / "archives",
            exports=root_path / "exports",
            logs=root_path / "logs",
            log_file=root_path / "logs" / "hearttrace.log",
        )

    def ensure(self) -> DataPaths:
        """创建运行所需目录（幂等），返回自身以支持链式调用。"""

        for directory in (self.root, self.archives, self.exports, self.logs):
            directory.mkdir(parents=True, exist_ok=True)
        return self
