"""领域模型、蓝牙心率协议解析和通用统计规则。

本模块不依赖 Qt、bleak 或数据库，因此可以被单元测试独立验证，
也可以被脚本、导出工具或未来其他界面复用。

蓝牙规范参考：
Bluetooth SIG, Heart Rate Service (HRS) 1.0, Heart Rate Measurement
characteristic (UUID 0x2A37)。
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

HEART_RATE_SERVICE_UUID = "0000180d-0000-1000-8000-00805f9b34fb"
HEART_RATE_MEASUREMENT_UUID = "00002a37-0000-1000-8000-00805f9b34fb"

# 允许写入数据库的合理心率范围。部分设备在未佩戴时会发送 0，
# 这类数据不进入图表，避免污染平均值。
MIN_VALID_BPM = 20
MAX_VALID_BPM = 300


class HeartRateParseError(ValueError):
    """心率特征值格式不合法。"""


class ConnectionState(str, Enum):
    """监控连接状态，供界面统一展示。"""

    IDLE = "idle"
    SCANNING = "scanning"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    DISCONNECTED = "disconnected"
    DEMO = "demo"


# 给界面使用的中文状态文本。
STATE_LABELS: dict[str, str] = {
    ConnectionState.IDLE.value: "未连接",
    ConnectionState.SCANNING.value: "正在扫描",
    ConnectionState.CONNECTING.value: "正在连接",
    ConnectionState.CONNECTED.value: "已连接",
    ConnectionState.RECONNECTING.value: "正在重连",
    ConnectionState.DISCONNECTED.value: "已断开",
    ConnectionState.DEMO.value: "演示模式",
}


# ---------------------------------------------------------------------------
# BLE 心率测量解析
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class HeartRateMeasurement:
    """一次蓝牙心率测量（可能包含不止一个 RR 间期）。"""

    bpm: int
    sensor_contact: bool | None = None
    energy_expended_kj: int | None = None
    rr_intervals_ms: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        if not MIN_VALID_BPM <= self.bpm <= MAX_VALID_BPM:
            raise HeartRateParseError(f"心率值超出合理范围: {self.bpm}")


def parse_heart_rate_measurement(data: bytes | bytearray | memoryview) -> HeartRateMeasurement:
    """按 Bluetooth SIG Heart Rate Measurement 格式解析特征值。

    标志位（flags）定义：
    - bit 0：心率值宽度，0=uint8，1=uint16 little-endian；
    - bit 1..2：传感器接触状态，3=支持且接触，2=支持但未接触，
      0/1=设备不支持检测；
    - bit 3：是否包含能量消耗字段（uint16，kJ）；
    - bit 4：是否包含一个或多个 RR 间期（uint16，单位 1/1024 秒）。

    该函数对截断数据抛出 ``HeartRateParseError``，调用方只需忽略该次样本，
    不应让异常穿到 UI 线程之外。
    """

    payload = bytes(data)
    if len(payload) < 2:
        raise HeartRateParseError("心率特征值过短")

    flags = payload[0]
    offset = 1
    wide_value = bool(flags & 0x01)

    if wide_value:
        if len(payload) < offset + 2:
            raise HeartRateParseError("16 位心率值被截断")
        bpm = int.from_bytes(payload[offset : offset + 2], "little")
        offset += 2
    else:
        bpm = payload[offset]
        offset += 1

    contact_bits = (flags >> 1) & 0x03
    if contact_bits == 3:
        sensor_contact: bool | None = True
    elif contact_bits == 2:
        sensor_contact = False
    else:
        sensor_contact = None

    energy: int | None = None
    if flags & 0x08:
        if len(payload) < offset + 2:
            raise HeartRateParseError("能量消耗字段被截断")
        energy = int.from_bytes(payload[offset : offset + 2], "little")
        offset += 2

    rr_intervals: list[int] = []
    if flags & 0x10:
        while offset + 1 < len(payload):
            raw_rr = int.from_bytes(payload[offset : offset + 2], "little")
            offset += 2
            # 1/1024 秒 -> 毫秒；避免 0 值扰乱展示。
            rr_ms = round(raw_rr * 1000 / 1024)
            if 200 <= rr_ms <= 3000:
                rr_intervals.append(rr_ms)

    return HeartRateMeasurement(
        bpm=bpm,
        sensor_contact=sensor_contact,
        energy_expended_kj=energy,
        rr_intervals_ms=tuple(rr_intervals),
    )


# ---------------------------------------------------------------------------
# 事件与记录模型
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class HeartSample:
    """即将写入数据库的一条心率样本。

    时间统一使用“带本地时区的 aware datetime”，UI 直接展示；
    storage 层负责转换成 UTC ISO 字符串保存。
    """

    timestamp: datetime
    bpm: int
    rr_intervals_ms: tuple[int, ...] = ()
    sensor_contact: bool | None = None
    energy_expended_kj: int | None = None
    source: str = "ble"

    def __post_init__(self) -> None:
        if self.timestamp.tzinfo is None:
            raise ValueError("HeartSample.timestamp 必须带时区")
        if not MIN_VALID_BPM <= self.bpm <= MAX_VALID_BPM:
            raise ValueError(f"心率值超出合理范围: {self.bpm}")


@dataclass(frozen=True, slots=True)
class DiscoveredDevice:
    """扫描结果中的一台 BLE 设备。"""

    address: str
    name: str
    rssi: int | None
    has_heart_rate_service: bool
    service_uuids: tuple[str, ...] = ()
    manufacturer_names: tuple[str, ...] = ()

    @property
    def display_name(self) -> str:
        return self.name.strip() or "未命名设备"


@dataclass(slots=True)
class SessionRecord:
    """一次监测会话（从第一条有效心率到最后断开/停止）。"""

    id: str
    started_at: datetime
    device_name: str
    device_address: str
    source: str
    ended_at: datetime | None = None
    note: str = ""
    sample_count: int = 0
    avg_bpm: float | None = None
    min_bpm: int | None = None
    max_bpm: int | None = None

    @property
    def duration_seconds(self) -> int:
        end = self.ended_at or datetime.now(self.started_at.tzinfo)
        return max(0, int((end - self.started_at).total_seconds()))

    @property
    def is_active(self) -> bool:
        return self.ended_at is None

    @property
    def is_demo(self) -> bool:
        return self.source == "demo"


@dataclass(frozen=True, slots=True)
class MinuteBucket:
    """某一分钟的心率聚合，图表的基本数据点。"""

    minute: datetime  # 本地时区，秒和微秒为 0
    avg_bpm: float
    min_bpm: int
    max_bpm: int
    sample_count: int


@dataclass(frozen=True, slots=True)
class PeriodSummary:
    """一段时间内的概览指标。"""

    session_count: int = 0
    sample_count: int = 0
    avg_bpm: float | None = None
    min_bpm: int | None = None
    max_bpm: int | None = None
    active_seconds: int = 0


@dataclass(frozen=True, slots=True)
class StorageStats:
    """数据归档页使用的数据库统计。"""

    db_size_bytes: int = 0
    session_count: int = 0
    sample_count: int = 0
    archive_count: int = 0
    archive_size_bytes: int = 0
    first_sample_at: datetime | None = None
    last_sample_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class ZoneInfo:
    """心率区间定义。"""

    key: str
    name: str
    lower_pct: float
    upper_pct: float | None
    color: str


# 依据最大心率的百分比划分；颜色同时用于主界面、浮窗与历史页。
HEART_ZONES: tuple[ZoneInfo, ...] = (
    ZoneInfo("rest", "静息", 0.0, 0.50, "#69A7FF"),
    ZoneInfo("warmup", "热身", 0.50, 0.60, "#53D6C4"),
    ZoneInfo("fat_burn", "燃脂", 0.60, 0.70, "#7DDC7D"),
    ZoneInfo("aerobic", "有氧", 0.70, 0.80, "#F4C95D"),
    ZoneInfo("anaerobic", "无氧", 0.80, 0.90, "#FF9F55"),
    ZoneInfo("maximum", "极限", 0.90, None, "#FF6978"),
)


def zone_for_bpm(bpm: int, max_heart_rate: int = 190) -> ZoneInfo:
    """返回心率所在区间；无效心率回落到“静息”。"""

    safe_max = max(100, min(230, int(max_heart_rate or 190)))
    pct = max(0.0, float(bpm)) / safe_max
    for zone in HEART_ZONES:
        if zone.upper_pct is None or pct < zone.upper_pct:
            return zone
    return HEART_ZONES[-1]


# ---------------------------------------------------------------------------
# 时间 / 格式化工具
# ---------------------------------------------------------------------------


def now_local() -> datetime:
    """当前本地时间（aware）。"""

    return datetime.now().astimezone()


def to_local(value: datetime) -> datetime:
    """将任意 aware datetime 转为运行环境的本地时区。"""

    if value.tzinfo is None:
        raise ValueError("时间必须带时区")
    return value.astimezone()


def to_utc_iso(value: datetime) -> str:
    """数据库时间格式：UTC、毫秒精度、以 Z 结尾。"""

    if value.tzinfo is None:
        raise ValueError("时间必须带时区")
    utc = value.astimezone(timezone.utc)
    return utc.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_db_time(value: str) -> datetime:
    """解析数据库中的 UTC 时间并返回本地 aware datetime。"""

    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    parsed = datetime.fromisoformat(raw)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone()


def format_clock(value: datetime | None) -> str:
    if value is None:
        return "--:--"
    return value.astimezone().strftime("%H:%M")


def format_date_time(value: datetime | None, *, with_seconds: bool = False) -> str:
    if value is None:
        return "--"
    pattern = "%Y-%m-%d %H:%M:%S" if with_seconds else "%Y-%m-%d %H:%M"
    return value.astimezone().strftime(pattern)


def format_duration(total_seconds: int) -> str:
    """把秒数变为适合界面展示的中文时长。"""

    total = max(0, int(total_seconds))
    hours, remainder = divmod(total, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours} 小时 {minutes:02d} 分"
    if minutes:
        return f"{minutes} 分 {seconds:02d} 秒"
    return f"{seconds} 秒"


def format_relative_day(value: datetime) -> str:
    """今天/昨天/具体日期，供历史列表使用。"""

    local = value.astimezone()
    today = datetime.now().astimezone().date()
    delta = (today - local.date()).days
    if delta == 0:
        return "今天"
    if delta == 1:
        return "昨天"
    return local.strftime("%m月%d日")


def aggregate_minutes(samples: Iterable[HeartSample]) -> list[MinuteBucket]:
    """将样本按分钟聚合（内存工具函数，及测试用）。

    数据库查询使用 SQL 完成同样逻辑；此函数利于单元测试和脚本处理。
    """

    grouped: dict[datetime, list[int]] = {}
    for sample in samples:
        local = sample.timestamp.astimezone()
        minute = local.replace(second=0, microsecond=0)
        grouped.setdefault(minute, []).append(sample.bpm)

    buckets: list[MinuteBucket] = []
    for minute in sorted(grouped):
        values = grouped[minute]
        buckets.append(
            MinuteBucket(
                minute=minute,
                avg_bpm=sum(values) / len(values),
                min_bpm=min(values),
                max_bpm=max(values),
                sample_count=len(values),
            )
        )
    return buckets


# ---------------------------------------------------------------------------
# 蓝牙错误的人性化说明
# ---------------------------------------------------------------------------


def explain_bluetooth_error(error: BaseException | str) -> str:
    """把底层英文/错误码转换成可操作的中文提示。"""

    text = str(error)
    lower = text.lower()
    if "device not ready" in lower or "-2147020577" in text or "设备未就绪" in text:
        return (
            "蓝牙适配器尚未就绪。请确认电脑蓝牙已开启、未处于飞行模式，"
            "并尝试在 Windows「设置 → 蓝牙和设备」中关闭后重新打开蓝牙。"
        )
    if "access is denied" in lower or "access denied" in lower or "0x80070005" in lower:
        return (
            "Windows 拒绝了蓝牙访问。请检查「设置 → 隐私和安全性 → 蓝牙」"
            "中是否允许桌面应用访问蓝牙，然后重启心迹。"
        )
    if "not found" in lower or "not discovered" in lower:
        return "没有找到该设备。请确认手表在附近且心率广播处于开启状态，然后重新扫描。"
    if "timeout" in lower or "timed out" in lower:
        return "连接超时。请让手表保持亮屏/广播状态，靠近电脑后再试一次。"
    if "in progress" in lower or "operation already" in lower:
        return "蓝牙正在执行上一次操作，请稍等几秒再试。"
    return f"蓝牙操作失败：{text}"
