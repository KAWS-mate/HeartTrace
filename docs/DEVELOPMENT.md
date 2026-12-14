# 开发指南

## 1. 环境

- Windows 10/11 x64（当前验证：Windows 11 专业版 26200 + Python 3.12.10）
- Python 3.10+（推荐 3.12；类型标注使用 `X | Y`，不要降到 3.9）
- Node.js 不需要；本项目使用 Python + PySide6 + bleak
- 真实 BLE 验证需要支持心率广播的手表/心率带

一键安装：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -Dev
```

手动安装：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

## 2. 运行与调试

```powershell
# 正常启动（显示控制台日志）
.\scripts\run.ps1

# 演示模式，不需要蓝牙
.\scripts\run.ps1 -Demo

# 用独立数据目录，避免污染日常数据
.\scripts\run.ps1 -DataDir C:\HeartTraceDevData

# 无托盘，便于自动化调试
.\scripts\run.ps1 -NoTray
```

启动参数（`python main.py --help`）：

| 参数 | 作用 |
| --- | --- |
| `--data-dir PATH` | 覆盖数据目录（优先级高于 `HEARTTRACE_DATA_DIR`） |
| `--demo` | 启动后进入演示模式 |
| `--no-tray` | 禁用托盘（CI/调试） |
| `--version` | 打印版本 |

日志文件：`<data-dir>\logs\hearttrace.log`，2 MB 轮转，保留 4 份。
控制台日志只在有 stderr 时输出。

## 3. 测试与质量门禁

```powershell
# 全部测试（离屏，无需真实蓝牙）
.\.venv\Scripts\python.exe -m pytest -q

# 单个文件
.\.venv\Scripts\python.exe -m pytest tests\test_storage.py -q

# Lint + 格式检查
.\.venv\Scripts\ruff.exe check hearttrace tests scripts main.py
.\.venv\Scripts\ruff.exe format --check hearttrace tests scripts main.py

# 自动格式化
.\.venv\Scripts\ruff.exe format hearttrace tests scripts main.py
```

测试自动设置 `QT_QPA_PLATFORM=offscreen`（见 `tests/conftest.py`），
不依赖桌面。当前共有 54 项测试，覆盖协议、存储、归档、控制器、四页导航、
浮窗缩放与尺寸恢复、主题即时切换/跟随系统、设备分组收展、数字步进器和
“蓝牙不可用”错误态；
真实设备回归必须按 [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md) 手工验证。

### CI

`.github/workflows/ci.yml` 在 Windows runner 上运行 pytest、Ruff lint 和格式检查。
如接入 GitHub，直接启用即可。

## 4. 代码结构与约定

目录说明见 [ARCHITECTURE.md](ARCHITECTURE.md)。编码约定：

- 使用 `from __future__ import annotations`，优先 dataclass 和明确类型。
- 领域层（`domain.py`）不得导入 Qt、bleak 或 sqlite；保持可单测。
- 所有数据库访问走 `Database`；不要在其他模块直接持有 sqlite 连接写库。
- 只有主线程写数据库/操作 Qt Widget；BLE 回调只 emit。
- UI 文案使用中文，标识符/日志使用英文。
- 颜色、字体统一从 `ui/theme.py` 取；新增控件放 `ui/widgets.py`，不要在页面里
  复制样式。
- 任何捕获异常的 UI 边界都应写日志并给出可操作提示；避免静默 `pass`。
- 提交信息使用 `feat:`, `fix:`, `test:`, `docs:`, `chore:` 等前缀。

## 5. 数据库变更

1. 提升 `hearttrace/storage.py` 中的 `_SCHEMA_VERSION`；
2. 在 `_migrate()` 中按 `PRAGMA user_version` 写**幂等**迁移；
3. 更新 `docs/ARCHITECTURE.md` 的 schema 说明；
4. 为新旧数据库各写一个测试；
5. 归档 manifest 记录 schema 版本，恢复时不要用新版程序打开更高版本的库
   （代码会警告，但可能有不兼容）。

不要直接编辑用户数据库来“修复”问题；先备份。`finalize_orphan_sessions()` 只处理
未结束会话，不会修改已结束数据。

## 6. 调试 BLE

### 诊断脚本

```powershell
.\.venv\Scripts\python.exe scripts\diagnose_bluetooth.py
```

它扫描 10 秒，打印设备、RSSI、服务 UUID，并标记是否广播 0x180D。

### 当前构建机的已知限制

开发机蓝牙适配器（Intel Wireless Bluetooth）虽被系统识别，但 WinRT 扫描返回
`[WinError -2147020577] 设备未就绪`。因此开发机上的自动化验证覆盖：

- 扫描失败到 UI 的中文错误提示；
- BLE 线程启动、排队、取消与关闭；
- 协议解析、会话、断线与重连状态机的代码路径与单元测试；
- 全部 UI、演示、历史、归档与打包程序运行。

用户提供的实机截图已显示 Xiaomi Watch S4 A076 被发现、连接并驱动浮窗；
后续维护者仍应在自己的环境复核断线重连和打包版真机路径。

### 抓包/协议验证

- Windows 上可用 nRF Connect 或 Wireshark + Nordic Sniffer 查看广播与 GATT；
- 确认设备有 `0000180d-...` 服务和 `00002a37-...` 特征，并开启 Notify；
- 参考 [BLE_PROTOCOL.md](BLE_PROTOCOL.md) 的 flags 表；
- 不要依赖厂商私有的 0x2A37 变体；本项目只支持标准格式。

## 7. 修改界面与截图

设计系统在 `ui/theme.py`。改动主要页面后：

```powershell
.\.venv\Scripts\python.exe scripts\capture_screenshots.py
```

脚本会生成深色/浅色实时页、历史、归档、设置、设备分组和浮窗透明细节等文档
截图，使用隔离的演示数据，不会触碰真实用户数据。截图脚本使用真正的 Qt 事件
循环（而不是 `QTest.qWait`），因为后者在某些 Windows/Python 组合下会占用 GIL，
导致 BLE QThread 延迟启动。

### 修改主题

1. 颜色 token 同时添加到 `DARK_PALETTE` 与 `LIGHT_PALETTE`；
2. QSS 或自绘控件统一通过 `theme.<TOKEN>` 读取，不要写死颜色；
3. 控件若在 `__init__` 中缓存颜色，主题切换时会随界面重建自动刷新；
4. 新增可点击行/动态控件时，注意刷新时先 `hide()` 再 `deleteLater()`，避免叠字；
5. 运行 `tests/test_theme.py` 与 `tests/test_ui.py`，并重新生成双主题截图。

## 8. 打包

安装包构建需要 Inno Setup 6.7+。在开发机上安装一次：

```powershell
winget install --id JRSoftware.InnoSetup -e --scope user
```

完整发布构建（测试 + 便携版 + ZIP + EXE 安装包）：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build.ps1
```

- 生成 `dist\HeartTrace\HeartTrace.exe`（one-dir，启动快，便于排查）；
- 生成 `release\HeartTrace-v<版本>-win64.zip`；
- 生成 `release\HeartTrace-Setup-v<版本>-win64.exe`；
- `release\SHA256SUMS.txt` 同时记录 ZIP 和安装包的 SHA-256；
- 构建前会运行测试；
- 配置在 `packaging/hearttrace.spec`，版本资源在 `packaging/version_info.txt`；
- 安装器在 `packaging/hearttrace.iss`，中文向导文本在
  `packaging/ChineseSimplified.isl`，安装前说明在 `packaging/before-install.txt`。

如只想重新生成安装包（已有 `dist`），运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_installer.ps1
```

提交完成后生成源码/文档归档并刷新校验文件：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\package_source.ps1
```

该脚本使用 `git archive HEAD`，只归档 Git 跟踪的源码与文档，不包含 `.venv`、
`dist`、`build`、`release` 或用户数据。若工作区有未提交修改会给出警告。

安装器采用当前用户安装（`PrivilegesRequired=lowest`），不写 Program Files，
卸载不删除 `%LOCALAPPDATA%\HeartTrace`。如果只想跳过安装包生成，可使用
`build.ps1 -SkipInstaller`。

打包后至少做一次冒烟：

```powershell
.\dist\HeartTrace\HeartTrace.exe --demo --data-dir C:\HeartTraceBuildTest --no-tray
```

确认窗口显示、演示曲线出现、日志正常。完整清单见 [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md)。

## 9. 发版流程

1. 更新 `VERSION`、`packaging/version_info.txt`、`CHANGELOG.md`；
2. 更新截图（如 UI 有改动）；
3. 运行测试、Ruff、打包（同时生成 ZIP 与 EXE 安装包）；
4. 在真实手表 + 干净 Windows 用户配置下做连接/断线/重连/浮窗/归档验证；
5. 确认 `release\HeartTrace-vX.Y.Z-win64.zip`、
   `release\HeartTrace-Setup-vX.Y.Z-win64.exe`、
   `release\HeartTrace-vX.Y.Z-source.zip` 和 `SHA256SUMS.txt` 同时存在；
6. 记录变更到 `docs/history/DEVELOPMENT_LOG.md`；
7. 如使用 Git，打 tag：`git tag -a v1.2.0 -m "HeartTrace v1.2.0"`。

## 10. 常见开发问题

**Qt 插件/平台错误**
在 CI 设置 `QT_QPA_PLATFORM=offscreen`；桌面上确保使用系统默认 `windows` 平台。

**PyInstaller 后蓝牙不可用**
确认 spec 的 `hiddenimports` 包含 winrt 子模块；构建后看 `_internal` 是否含
`winrt` 与 `bleak`。无控制台时错误写入日志。

**浮窗在双屏下出现在屏幕外**
`FloatingWindow._is_position_visible()` 会检查所有屏幕；如仍异常，在设置里
关闭/重开浮窗会重置位置。

**采集过程中崩溃**
重新启动后 `finalize_orphan_sessions()` 会收尾上次会话；检查
`%LOCALAPPDATA%\HeartTrace\logs\hearttrace.log`。

## 11. 交接

新接手者请先读 [docs/history/HANDOFF.md](history/HANDOFF.md)，里面有当前完成度、
优先级最高的待办（真实 BLE 验证）和环境特殊性。
