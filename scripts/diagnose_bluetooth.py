"""蓝牙与心率广播诊断工具。

当心迹里“扫描不到手表”时，先关闭心迹，再运行：
    .\\.venv\\Scripts\\python.exe scripts\\diagnose_bluetooth.py

它会列出附近所有 BLE 设备、信号强度以及是否广播标准心率服务（0x180D），
并把常见错误翻译成可操作的中文提示。该脚本不会连接或修改任何一个设备。
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bleak import BleakScanner

from hearttrace.domain import (
    HEART_RATE_SERVICE_UUID,
    explain_bluetooth_error,
    now_local,
)


def normalize_uuid(value: str) -> str:
    raw = value.lower()
    if len(raw) == 4:
        return f"0000{raw}-0000-1000-8000-00805f9b34fb"
    if len(raw) == 8:
        return f"{raw}-0000-1000-8000-00805f9b34fb"
    return raw


async def diagnose() -> int:
    print("心迹 · 蓝牙诊断")
    print("时间:", now_local().strftime("%Y-%m-%d %H:%M:%S"))
    print("正在扫描 10 秒（不会连接任何设备）...\n")
    try:
        found = await BleakScanner.discover(timeout=10.0, return_adv=True)
    except Exception as exc:  # noqa: BLE001
        print("扫描失败：", explain_bluetooth_error(exc))
        print("原始错误：", repr(exc))
        print("\n排查顺序：1) 蓝牙开关/飞行模式  2) 蓝牙适配器驱动  3) Windows 隐私权限")
        return 1

    if not found:
        print("没有发现任何 BLE 广播。")
        print("请让手表进入「心率广播」模式，并靠近电脑；部分手表还需要开始一次运动。")
        return 2

    rows = []
    for address, (device, adv) in found.items():
        services = tuple(normalize_uuid(str(item)) for item in (adv.service_uuids or []))
        name = (adv.local_name or device.name or "").strip()
        rows.append(
            (HEART_RATE_SERVICE_UUID in services, adv.rssi or -999, name, address, services)
        )

    rows.sort(key=lambda item: (not item[0], -item[1], item[2]))
    heart_rate_count = 0
    for has_hr, rssi, name, address, services in rows:
        label = "心率广播 ✓" if has_hr else "未广播心率"
        if has_hr:
            heart_rate_count += 1
        print(f"[{label:10}] {name or '(未命名设备)':28} {address:18} RSSI={rssi}")
        if has_hr:
            print("             services:", ", ".join(services))

    print()
    if heart_rate_count:
        print(f"发现 {heart_rate_count} 台广播心率服务的设备，可以打开心迹连接。")
        return 0
    print("没有发现标准心率广播设备（0x180D）。")
    print("请检查手表是否开启了「广播心率 / Broadcast Heart Rate」而非普通蓝牙配对。")
    print("参考：docs/BLE_PROTOCOL.md 的「手表设置」章节。")
    return 2


def main() -> int:
    try:
        return asyncio.run(diagnose())
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
