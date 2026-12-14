# 心迹 · HeartTrace

**把智能手表发出的心率广播，变成桌面上一条持续、可回看、可归档的心跳轨迹。**

心迹是一款 Windows 桌面应用：通过蓝牙低功耗（BLE）接收手表的标准心率广播，
以秒级频率记录，按分钟聚合展示折线图，并提供桌面实时浮窗、历史检索、
CSV 导出与带完整性校验的完整归档。界面支持深色 / 浅色 / 跟随 Windows 主题。

接手开发或交付项目时，先读 [交接手册.md](交接手册.md) 与
[详细交接说明](docs/history/HANDOFF.md)。

<p align="center">
  <img src="assets/screenshots/01-live.png" alt="心迹实时监测界面（深色）" width="100%">
</p>

## 目录

- [功能](#功能)
- [系统要求](#系统要求)
- [快速开始](#快速开始)
- [手表准备](#手表准备)
- [数据在哪里](#数据在哪里)
- [开发](#开发)
- [项目结构](#项目结构)
- [文档索引](#文档索引)
- [隐私与医疗免责声明](#隐私与医疗免责声明)

## 功能

- **标准 BLE 心率接收**：使用 Bluetooth SIG Heart Rate Service（0x180D）
  与 Heart Rate Measurement（0x2A37），兼容支持该标准的运动手表/心率带。
  支持 8/16 位心率、传感器接触状态、能量消耗和 RR 间期解析。
- **实时大屏**：当前 BPM、心率区间、本次平均/峰值/样本数、连接状态。
- **每分钟折线图**：实时显示本次监测最近 60 分钟（可设）的分钟均值，
  浅色带表示每分钟最低~最高范围；悬停可查看该分钟详情。
- **桌面浮窗**：无边框、可拖动、可自由调整大小、可置顶的实时浮窗；内容随窗口
  等比缩放，大小自动记忆，右键可恢复默认尺寸；关闭浮窗不会中断记录。
- **自动保存**：所有秒级样本自动写入本机 SQLite，无需手动保存。
- **历史记录**：按今天 / 近 7 天 / 近 30 天 / 全部筛选，查看完整会话曲线与统计，导出单次 CSV。
- **双主题**：跟随 Windows 应用主题，或手动固定浅色 / 深色；右上角日/月按钮
  一键切换，设置页提供三段式外观选项，切换即时生效并同步原生标题栏。
- **分区扫描结果**：扫描页把「心率设备」和「其它蓝牙设备」分开，普通蓝牙设备
  默认收起，避免在大量电脑/耳机的广播中挑不到手表。
- **数据归档**：一键生成自包含 ZIP（一致性数据库快照 + 两份 CSV + 清单 + SHA-256 + 恢复说明）。
- **设置与自动重连**：记住上次设备、断线自动重试、图表窗口、浮窗行为、最大心率区间。
- **演示模式**：没有手表也能完整走通监测、浮窗、历史和归档流程；演示记录带明确标记。
- **托盘常驻**：关闭主窗口后继续记录，可从托盘恢复或彻底退出。

浅色主题（可在右上角一键切换）：

![浅色主题](assets/screenshots/06-live-light.png)

浮窗使用低不透明度灰色玻璃，可以透出桌面/窗口内容；下图为浮窗叠加在主界面上
的透明度细节：

<img src="assets/screenshots/10-floating-detail.png" alt="透明灰色浮窗" width="100%">

浮窗也可以直接拖动四边或四角放大，BPM、心形和文字会一起等比缩放：

<img src="assets/screenshots/12-floating-large.png" alt="放大后的浮窗" width="100%">

历史记录页：

![历史记录页](assets/screenshots/02-history.png)

数据归档页：

![数据归档页](assets/screenshots/03-archive.png)

## 系统要求

| 项目 | 要求 |
| --- | --- |
| 操作系统 | Windows 10 / 11（64 位）；开发与验证环境为 Windows 11 |
| 蓝牙 | 支持 Bluetooth LE 4.0+ 的适配器，Windows 蓝牙已开启 |
| 运行方式 | EXE 安装版、便携版或 Python 源码；窗口最小 1180×640，推荐 1366×768 以上 |
| 源码环境 | Python 3.10+，推荐 3.12 x64 |
| 手表 | 能广播标准 BLE 心率服务（0x180D）；部分型号需要手动开启“心率广播” |

Apple Watch、Garmin、Polar、COROS、华为、华米等品牌中支持
“Broadcast Heart Rate / 心率广播”的型号通常可用。具体取决于手表型号和固件，
请参考 [手表准备](#手表准备) 与 [BLE 协议说明](docs/BLE_PROTOCOL.md)。

## 快速开始

### 方式 A：EXE 安装版（推荐给普通使用者）

1. 双击 `release/HeartTrace-Setup-v1.2.0-win64.exe`；
2. 按简体中文向导完成安装（仅为当前 Windows 用户安装，不需要管理员权限）；
3. 从开始菜单或桌面快捷方式启动「心迹」；
4. 安装程序会注册标准的 Windows 卸载入口；卸载不会删除
   `%LOCALAPPDATA%\HeartTrace` 中的心率记录。

安装目录默认为 `%LOCALAPPDATA%\Programs\HeartTrace`。

### 方式 B：便携版

1. 解压 `release/HeartTrace-v1.2.0-win64.zip`；
2. 打开 `HeartTrace` 文件夹，双击 **`HeartTrace.exe`**；
3. 首次打开若没有手表，可选择「试用演示」先体验；
4. 正式使用：打开手表的“心率广播”，点击首屏 **「扫描并连接」**。

若使用仓库里的构建产物，也可以直接运行 `dist/HeartTrace/HeartTrace.exe`。
程序不会在所在文件夹写数据，卸载时删除程序文件夹即可，心率数据仍保留在用户目录。

### 方式 C：源码运行（推荐给继续开发者）

要求已安装 Python 3.12，并在安装时勾选 *Add python.exe to PATH*。

```powershell
# 在项目根目录打开 PowerShell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -Dev
.\scripts\run.ps1
```

或者双击 `启动心迹.bat`：首次运行会创建一个隔离的 `.venv` 并安装依赖，
之后直接启动。

手动方式的等价命令：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

演示模式（不需要蓝牙硬件）：

```powershell
.\.venv\Scripts\python.exe main.py --demo
```

## 手表准备

1. 在手表上开启 **“心率广播 / Broadcast Heart Rate / 广播心率”**。
   常见位置：设置 → 传感器 / 连接 / 运动设置。
   部分手表要在“开始运动”后才允许广播。
2. 让手表保持亮屏或广播状态，靠近电脑（2 米内）。
3. 先从手机上断开与该手表的连接（有些手表同一时间只允许一个 BLE 连接）。
4. 在电脑上确认蓝牙已开启，且不在飞行模式。
5. 在心迹首屏点击「扫描并连接」，在 **「心率设备」** 分组中选择手表。
   普通电脑/耳机等会收在「其它蓝牙设备」里，默认不展开，避免干扰。

![扫描结果分组](assets/screenshots/07-scan-devices.png)

> 心迹读取的是标准 BLE 心率服务，不需要读取手表账号、GPS 或健康云数据。
> 如果不能被发现，请先运行蓝牙诊断脚本：
> `.\.venv\Scripts\python.exe scripts\diagnose_bluetooth.py`

## 数据在哪里

默认路径：

```text
%LOCALAPPDATA%\HeartTrace\
├── hearttrace.db          # SQLite 数据库（全部会话与秒级样本）
├── config.json            # 连接/浮窗/区间偏好
├── archives\              # 「创建完整归档」生成的 ZIP
├── exports\               # CSV 导出
└── logs\hearttrace.log    # 运行日志（自动轮转）
```

- 你可以在「设置 → 数据与存储」中看到实际路径并打开目录。
- 数据不会写进源码或安装目录，因此替换程序版本不会丢数据。
- 换电脑或做长期备份时，请在「数据归档」页点击 **创建完整归档**。

归档 ZIP 结构：

```text
hearttrace-archive-YYYYMMDD-HHMMSS.zip
├── hearttrace.db   SQLite 一致性快照
├── sessions.csv    会话清单（Excel 可直接打开）
├── samples.csv     全部原始样本（时间已转本地时区）
├── manifest.json   版本、统计、各文件 SHA-256
└── README.txt      恢复与校验说明
```

恢复步骤：先退出心迹 → 备份当前 `hearttrace.db` → 解压归档并把它放回数据目录 →
重新打开心迹。详细步骤见 [用户指南](docs/USER_GUIDE.md#恢复归档)。

## 开发

```powershell
# 安装开发依赖
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -Dev

# 自动化测试（54 项，不需要真实蓝牙）
.\.venv\Scripts\python.exe -m pytest -q

# 代码检查与格式
.\.venv\Scripts\ruff.exe check hearttrace tests scripts main.py
.\.venv\Scripts\ruff.exe format --check hearttrace tests scripts main.py

# 重新生成文档截图（不会触碰真实数据）
.\.venv\Scripts\python.exe scripts\capture_screenshots.py

# 构建便携版 + release ZIP + EXE 安装包（需 Inno Setup 6）
powershell -ExecutionPolicy Bypass -File .\scripts\build.ps1
```

开发入口与约定、数据库迁移、BLE 调试、发布流程等，见
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)。

## 项目结构

```text
hearttrace/
├── app.py             应用入口：日志、配置、数据库、Qt 生命周期
├── domain.py          领域模型 / BLE 协议解析 / 心率区间 / 时间工具
├── storage.py         SQLite 存取与分钟聚合
├── archive.py         CSV 导出、完整 ZIP 归档与校验清单
├── ble_worker.py      独立 asyncio QThread：扫描、连接、订阅、重连
├── simulator.py       演示数据源
├── monitor.py         数据源与会话编排
├── config.py          用户设置读写
├── paths.py           数据库/配置/日志路径
└── ui/                PySide6 界面
    ├── main_window.py 导航、生命周期、托盘
    ├── live_page.py   实时监测首屏
    ├── history_page.py历史浏览与导出
    ├── archive_page.py归档管理
    ├── settings_page.py设置
    ├── dialogs.py     设备扫描/连接
    ├── floating.py    桌面浮窗
    ├── chart.py       自绘分钟折线图
    ├── widgets.py     通用控件
    ├── icons.py       矢量图标
    └── theme.py       设计系统 / QSS
tests/                 领域、存储、归档、控制器、UI 冒烟测试
scripts/               安装、运行、构建、诊断、截图脚本
docs/                  架构、用户、BLE、开发、决策与交接文档
packaging/             PyInstaller 配置
assets/                图标与文档截图
```

## 文档索引

| 文档 | 适合谁 | 内容 |
| --- | --- | --- |
| [用户指南](docs/USER_GUIDE.md) | 使用者 | 安装、连接手表、浮窗、历史、归档、恢复、常见问题 |
| [BLE 协议](docs/BLE_PROTOCOL.md) | 使用者 + 开发者 | 0x180D/0x2A37、flags、手表设置、排错 |
| [架构说明](docs/ARCHITECTURE.md) | 开发者 | 分层、线程模型、数据库结构、归档格式、扩展点 |
| [开发指南](docs/DEVELOPMENT.md) | 开发者 | 环境、测试、迁移、调试、打包、发布 |
| [交接说明](docs/history/HANDOFF.md) | 接手开发者 | 当前完成度、下一步、已知问题、环境注意事项 |
| [开发日志](docs/history/DEVELOPMENT_LOG.md) | 项目参与者 | 每次主要变更与验证记录 |
| [技术决策](docs/decisions/) | 开发者 | 为什么选择 Python/Qt/SQLite、BLE 线程模型等 |
| [发布检查清单](docs/RELEASE_CHECKLIST.md) | 维护者 | 发版前逐项检查 |

## 隐私与医疗免责声明

- **本地优先**：心迹不包含账号系统、网络同步或遥测；心率数据只写入本机 SQLite。
- **仅接收广播**：应用不会向手表写入数据，也不会访问账号、GPS 或云端健康记录。
- **非医疗器械**：本软件及心率区间仅供运动与个人参考，不能用于诊断、治疗或
  监测疾病。如有不适或健康疑问，请咨询专业医疗人员。
- 归档中只有心率样本、设备名称/地址和时间，不存在账号密码；仍建议按个人健康
  数据妥善保管。

---

版本：见 [VERSION](VERSION) · 变更记录：[CHANGELOG.md](CHANGELOG.md) · 许可证：[MIT](LICENSE)
