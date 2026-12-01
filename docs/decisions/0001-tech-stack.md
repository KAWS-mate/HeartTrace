# ADR-0001：Python + PySide6 + bleak + SQLite

- 状态：已采纳
- 日期：2026-12-01
- 影响版本：1.0.0

## 背景

需要在 Windows 上接收手表的标准 BLE 心率广播，做实时桌面界面、置顶浮窗、
分钟曲线、本地持久化与归档，并且把源码交给另一位开发者继续维护。

## 候选方案

1. **Electron + Web Bluetooth**
   - Web Bluetooth 在 Electron/Chromium 的 Windows 支持不稳定，设备/服务发现权限
     限制较多；打包体积大；不能直接使用 Python 生态。
2. **Tauri + Rust BLE**
   - 体积小、性能好，但 BLE 库和 Windows 适配开发成本高，团队接手门槛更高。
3. **Python + PySide6 + bleak + SQLite**（采纳）
   - bleak 是成熟的跨平台 asyncio BLE 库，Windows 后端直接使用 WinRT；
   - PySide6 提供原生桌面窗口、置顶工具窗、托盘、绘图和成熟打包工具；
   - SQLite 标准库零依赖，适合长期本地存档；
   - 单语言栈便于阅读、调试、交接。
4. **Python + Tkinter**
   - 依赖更少，但现代化视觉、图表、托盘、高 DPI 和动画支持明显不足；
     自绘体验和可维护性不如 Qt。

## 决策

采用 **Python 3.12 + PySide6 6.10 + bleak 1.1 + SQLite 3**。

图表不引入 matplotlib/pyqtgraph，而是使用 QPainter 自绘。理由是分钟聚合点数量少
（通常 < 240），自绘可以精确匹配深色设计、减少依赖和打包体积。

## 后果

- 优点：单一语言、快速迭代、Windows BLE 支持直接、应用与源码可交付。
- 代价：PyInstaller 包体较大（PySide6/Qt）；Windows BLE 依赖 winrt；
  macOS/Linux 需要额外适配和打包验证。
- 运行依赖锁定在 `requirements.txt`；升级 PySide6/bleak 前必须重跑测试和
  真实设备验证。
