"""用户配置：JSON 持久化 + 容错加载。

配置文件与数据库同放在用户数据目录。读取时对未知字段和损坏字段宽容，
避免升级版本后配置无法启动应用；写入时使用临时文件 + 原子替换。
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

VALID_CHART_WINDOWS = (30, 60, 120, 240)
VALID_THEME_MODES = ("system", "light", "dark")
FLOATING_DEFAULT_SIZE = (244, 128)
FLOATING_MIN_SIZE = (210, 112)
FLOATING_MAX_SIZE = (560, 300)


def _as_bool(value: Any, fallback: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return fallback


def _as_int(value: Any, fallback: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return fallback
    return max(minimum, min(maximum, parsed))


@dataclass(slots=True)
class AppSettings:
    """可持久化的全部用户偏好。"""

    preferred_device_address: str = ""
    preferred_device_name: str = ""
    auto_reconnect: bool = True
    max_heart_rate: int = 190
    chart_window_minutes: int = 60
    floating_auto_show: bool = True
    floating_always_on_top: bool = True
    close_to_tray: bool = True
    # system = 跟随 Windows 应用主题；也可固定为 light / dark。
    theme_mode: str = "system"
    floating_position: list[int] | None = None
    floating_size: list[int] | None = None
    # 是否已经提示过“关闭到托盘”，避免每次启动打扰。
    tray_hint_shown: bool = False

    def normalized(self) -> AppSettings:
        """返回字段合法化后的副本，防止手工改坏 JSON。"""

        address = str(self.preferred_device_address or "").strip()
        name = str(self.preferred_device_name or "").strip()
        position = self.floating_position
        if not (
            isinstance(position, (list, tuple))
            and len(position) == 2
            and all(isinstance(value, (int, float)) for value in position)
        ):
            position = None
        else:
            position = [int(position[0]), int(position[1])]

        size = self.floating_size
        if not (
            isinstance(size, (list, tuple))
            and len(size) == 2
            and all(isinstance(value, (int, float)) for value in size)
        ):
            size = None
        else:
            size = [
                _as_int(
                    size[0],
                    FLOATING_DEFAULT_SIZE[0],
                    FLOATING_MIN_SIZE[0],
                    FLOATING_MAX_SIZE[0],
                ),
                _as_int(
                    size[1],
                    FLOATING_DEFAULT_SIZE[1],
                    FLOATING_MIN_SIZE[1],
                    FLOATING_MAX_SIZE[1],
                ),
            ]

        return AppSettings(
            preferred_device_address=address,
            preferred_device_name=name,
            auto_reconnect=_as_bool(self.auto_reconnect, True),
            max_heart_rate=_as_int(self.max_heart_rate, 190, 100, 230),
            chart_window_minutes=(
                self.chart_window_minutes
                if self.chart_window_minutes in VALID_CHART_WINDOWS
                else 60
            ),
            floating_auto_show=_as_bool(self.floating_auto_show, True),
            floating_always_on_top=_as_bool(self.floating_always_on_top, True),
            close_to_tray=_as_bool(self.close_to_tray, True),
            theme_mode=(self.theme_mode if self.theme_mode in VALID_THEME_MODES else "system"),
            floating_position=position,
            floating_size=size,
            tray_hint_shown=_as_bool(self.tray_hint_shown, False),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self.normalized())


@dataclass(slots=True)
class ConfigStore:
    """配置文件读写器。"""

    path: Path
    settings: AppSettings = field(default_factory=AppSettings)
    load_warning: str = ""

    @classmethod
    def load(cls, path: Path) -> ConfigStore:
        store = cls(path=path)
        if not path.exists():
            return store
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("配置根节点必须是对象")
            allowed = AppSettings.__dataclass_fields__.keys()
            filtered = {key: value for key, value in data.items() if key in allowed}
            store.settings = AppSettings(**filtered).normalized()
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            logger.warning("配置文件读取失败，使用默认配置: %s", exc)
            store.load_warning = "配置文件无法读取，本次已使用默认设置。"
        return store

    def save(self) -> None:
        """原子写入；失败时记录日志而不是中断用户操作。"""

        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".json.tmp")
        payload = json.dumps(self.settings.to_dict(), ensure_ascii=False, indent=2, sort_keys=True)
        try:
            temporary.write_text(payload + "\n", encoding="utf-8")
            os.replace(temporary, self.path)
        except OSError as exc:
            logger.error("配置文件保存失败: %s", exc)
            raise
