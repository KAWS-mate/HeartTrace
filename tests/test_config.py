"""配置读写与容错测试。"""

from __future__ import annotations

import json

from hearttrace.config import AppSettings, ConfigStore


def test_missing_config_uses_defaults(paths):
    store = ConfigStore.load(paths.config)
    assert store.settings.max_heart_rate == 190
    assert store.settings.chart_window_minutes == 60
    assert store.settings.floating_auto_show is True
    assert store.settings.theme_mode == "system"
    assert store.settings.floating_size is None


def test_save_and_reload(tmp_path, paths):
    store = ConfigStore.load(paths.config)
    store.settings.preferred_device_name = "Watch"
    store.settings.preferred_device_address = "AA:BB"
    store.settings.max_heart_rate = 201
    store.settings.chart_window_minutes = 120
    store.settings.theme_mode = "light"
    store.settings.floating_position = [100, 200]
    store.settings.floating_size = [320, 180]
    store.save()

    loaded = ConfigStore.load(paths.config)
    assert loaded.settings.preferred_device_name == "Watch"
    assert loaded.settings.max_heart_rate == 201
    assert loaded.settings.chart_window_minutes == 120
    assert loaded.settings.theme_mode == "light"
    assert loaded.settings.floating_position == [100, 200]
    assert loaded.settings.floating_size == [320, 180]
    # 保存格式应为可读 JSON，而不是 pickle 等不可移植格式。
    payload = json.loads(paths.config.read_text(encoding="utf-8"))
    assert payload["max_heart_rate"] == 201


def test_corrupt_config_is_tolerated(paths):
    paths.config.write_text("{not valid json", encoding="utf-8")
    store = ConfigStore.load(paths.config)
    assert store.load_warning
    assert store.settings.max_heart_rate == 190


def test_unknown_fields_are_ignored(paths):
    paths.config.write_text(
        json.dumps({"max_heart_rate": 180, "future_option": "x"}),
        encoding="utf-8",
    )
    store = ConfigStore.load(paths.config)
    assert store.settings.max_heart_rate == 180


def test_normalization_clamps_values():
    settings = AppSettings(
        max_heart_rate=999,
        chart_window_minutes=7,
        theme_mode="neon",
        floating_position=["a", 2],
        floating_size=[999, 1],
    ).normalized()
    assert settings.max_heart_rate == 230
    assert settings.chart_window_minutes == 60
    assert settings.theme_mode == "system"
    assert settings.floating_position is None
    assert settings.floating_size == [560, 112]
