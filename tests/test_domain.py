"""BLE 心率协议、区间和聚合的单元测试。"""

from __future__ import annotations

from datetime import timedelta

import pytest

from hearttrace.domain import (
    HEART_RATE_SERVICE_UUID,
    HeartRateParseError,
    HeartSample,
    aggregate_minutes,
    explain_bluetooth_error,
    parse_heart_rate_measurement,
    to_utc_iso,
    zone_for_bpm,
)


class TestHeartRateParser:
    def test_uint8_format(self):
        result = parse_heart_rate_measurement(bytes([0x00, 72]))
        assert result.bpm == 72
        assert result.sensor_contact is None
        assert result.rr_intervals_ms == ()

    def test_contact_supported_and_detected(self):
        result = parse_heart_rate_measurement(bytes([0x06, 78]))
        assert result.bpm == 78
        assert result.sensor_contact is True

    def test_contact_supported_but_lost(self):
        result = parse_heart_rate_measurement(bytes([0x04, 78]))
        assert result.sensor_contact is False

    def test_uint16_energy_and_rr(self):
        # flags: 16-bit | contact supported+yes | energy | RR = 0x1F
        data = bytes([0x1F, 0x2C, 0x01, 0x64, 0x00, 0x00, 0x04])
        result = parse_heart_rate_measurement(data)
        assert result.bpm == 300
        assert result.energy_expended_kj == 100
        assert result.rr_intervals_ms == (1000,)

    def test_multiple_rr_intervals(self):
        # RR raw 1024 = 1000 ms，raw 512 = 500 ms。
        data = bytes([0x10, 65, 0x00, 0x04, 0x00, 0x02])
        result = parse_heart_rate_measurement(data)
        assert result.rr_intervals_ms == (1000, 500)

    def test_bad_rr_values_are_skipped(self):
        data = bytes([0x10, 65, 0x00, 0x00, 0x04, 0x00])
        result = parse_heart_rate_measurement(data)
        assert result.rr_intervals_ms == ()

    @pytest.mark.parametrize(
        "data",
        [
            b"",
            b"\x00",
            b"\x01\x40",
            b"\x08\x50\x01",
        ],
    )
    def test_truncated_payload(self, data):
        with pytest.raises(HeartRateParseError):
            parse_heart_rate_measurement(data)

    def test_zero_bpm_is_rejected(self):
        with pytest.raises(HeartRateParseError):
            parse_heart_rate_measurement(bytes([0x00, 0x00]))

    def test_too_high_bpm_is_rejected(self):
        # 16 位格式，值 500 超出合理心率范围。
        with pytest.raises(HeartRateParseError):
            parse_heart_rate_measurement(bytes([0x01, 0xF4, 0x01]))


class TestDomainHelpers:
    def test_zone_boundaries(self):
        assert zone_for_bpm(60, 200).name == "静息"
        assert zone_for_bpm(100, 200).name == "热身"
        assert zone_for_bpm(120, 200).name == "燃脂"
        assert zone_for_bpm(150, 200).name == "有氧"
        assert zone_for_bpm(170, 200).name == "无氧"
        assert zone_for_bpm(190, 200).name == "极限"

    def test_aggregate_minutes(self):
        from datetime import datetime

        base = datetime.now().astimezone().replace(second=0, microsecond=0)
        samples = [
            HeartSample(timestamp=base, bpm=70),
            HeartSample(timestamp=base + timedelta(seconds=30), bpm=80),
            HeartSample(timestamp=base + timedelta(minutes=1), bpm=90),
        ]
        buckets = aggregate_minutes(samples)
        assert len(buckets) == 2
        assert buckets[0].avg_bpm == 75
        assert buckets[0].min_bpm == 70
        assert buckets[0].max_bpm == 80
        assert buckets[1].sample_count == 1

    def test_naive_timestamp_is_rejected(self):
        from datetime import datetime

        with pytest.raises(ValueError):
            HeartSample(timestamp=datetime.now(), bpm=70)

    def test_utc_iso(self):
        from datetime import datetime, timezone

        value = datetime(2026, 1, 2, 3, 4, 5, 678000, tzinfo=timezone.utc)
        assert to_utc_iso(value) == "2026-01-02T03:04:05.678Z"

    def test_bluetooth_error_translation(self):
        assert "蓝牙适配器" in explain_bluetooth_error("WinError -2147020577")
        assert "尚未就绪" in explain_bluetooth_error("OSError: [WinError -2147020577] 设备未就绪。")
        assert "隐私" in explain_bluetooth_error("Access is denied")
        assert HEART_RATE_SERVICE_UUID.startswith("0000180d")
