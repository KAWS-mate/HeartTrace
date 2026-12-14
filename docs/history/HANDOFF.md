# 交接说明（Handoff）

> 更新时间：2026-12-14 · 版本：1.2.0
> 给接手开发/维护的人：先读完本页，再打开代码。

## 1. 一句话状态

一个可运行的 Windows 桌面心率接收器已经完成：标准 BLE 心率广播 → 实时界面 →
桌面浮窗 → SQLite 自动保存 → 分钟图表 → 历史 → 完整归档 → 便携版/EXE 安装包，
并新增深/浅/跟随系统主题、设备扫描分组和更透明的玻璃浮窗。

用户实机截图已确认 **Xiaomi Watch S4 A076 能被发现、连接并驱动实时心率浮窗**。
开发构建机自身的蓝牙适配器仍返回“设备未就绪”，因此还需要补做断线重连、
多品牌与打包版的真机回归（见 P0）。

## 2. 立即可做的事

```powershell
# 从源码启动
.\scripts\run.ps1

# 无手表体验
.\scripts\run.ps1 -Demo

# 跑测试
.\.venv\Scripts\python.exe -m pytest -q

# 检查蓝牙环境
.\.venv\Scripts\python.exe scripts\diagnose_bluetooth.py

# 重新打包（便携版 + ZIP + EXE 安装包）
powershell -ExecutionPolicy Bypass -File .\scripts\build.ps1
```

打包产物：`dist\HeartTrace\HeartTrace.exe`；
发布包：`release\HeartTrace-v1.2.0-win64.zip` 与
`release\HeartTrace-Setup-v1.2.0-win64.exe`。
源码/文档归档：`release\HeartTrace-v1.2.0-source.zip`（提交后运行
`.\scripts\package_source.ps1` 生成）。
安装器需要 Inno Setup 6.7+；可用
`winget install --id JRSoftware.InnoSetup -e --scope user` 安装到开发机。

## 3. 已完成且自测通过

- [x] BLE Heart Rate Service 0x180D / Measurement 0x2A37 解析
  （8/16 位心率、接触、能量、RR）
- [x] 扫描、连接、订阅、错误提示、4 次指数退避自动重连的代码路径
- [x] 蓝牙线程安全启动/排队/关闭（扫描请求在 loop 就绪前不会丢）
- [x] SQLite WAL、schema v1、会话/样本、分钟聚合、异常退出收尾
- [x] 实时页、每分钟折线图、悬浮气泡、今日统计、最近记录
- [x] 桌面浮窗（可拖动、置顶、跟随心跳、关闭不中断记录）
- [x] 历史筛选、会话详情、CSV 导出
- [x] 归档 ZIP（一致性数据库快照 + CSV + manifest SHA-256 + 恢复说明）
- [x] 设置持久化、托盘、演示模式、日志轮转
- [x] 深色/浅色/跟随系统主题，右上角快捷切换 + 设置页三段式配置；切换即时重建，
  原生 Windows 标题栏跟随；主题偏好持久化
- [x] 设备扫描按「心率设备 / 其它蓝牙设备」分组，普通设备默认收起、可展开
- [x] 浮窗改为低不透明度灰色玻璃，并适配双主题；透明画布逐帧清理避免残影
- [x] 54 项自动化测试、Ruff 检查、双主题 UI 截图脚本、诊断脚本
- [x] 最大心率设置改为清晰的自定义「− / +」数字步进器
- [x] 浮窗可拖动缩放（210×112～560×300），内容等比缩放，尺寸持久化并可恢复默认
- [x] Inno Setup 简体中文 EXE 安装包：当前用户安装、开始菜单/桌面快捷方式、
  标准卸载项；卸载保留 `%LOCALAPPDATA%\HeartTrace` 用户数据
- [x] PyInstaller 便携版构建，并通过 UI 自动化实际触发扫描，确认 winrt/bleak
  打包依赖可加载（本机蓝牙适配器不可用，扫描返回预期错误）
- [x] 用户实机截图确认 Xiaomi Watch S4 A076 的发现与蓝牙实时心率浮窗

## 4. 最高优先级待办

### P0：真实手表回归（高优先级）

用户实机截图已确认 Xiaomi Watch S4 A076 能出现在扫描列表、连接并显示实时
心率；仍需补测以下边界：

1. 关闭手表蓝牙/走远，确认会话结束、状态“正在重连”，恢复后自动接上并开新会话；
2. 戴着走动/运动时，BPM 与手表显示基本一致（允许几秒延迟）；
3. 断开后历史页有完整记录，归档可打开且样本时间正确；
4. 第二品牌/型号的心率广播兼容性；
5. 在目标 Windows 机器上（最好干净用户配置）用便携版再跑一次真实设备路径。

若失败，优先看：
`%LOCALAPPDATA%\HeartTrace\logs\hearttrace.log`、
`scripts\diagnose_bluetooth.py`、[BLE_PROTOCOL.md](../BLE_PROTOCOL.md)。

### P1：打包环境验证

- 在一个**没有安装 Python** 的干净 Windows 10/11 虚拟机分别运行便携版和
  EXE 安装版，确认 winrt/bleak 原生依赖齐全、快捷方式和卸载正常；
- 用真实手表跑一次打包版（源码能连不代表打包版能连）；
- 检查深/浅主题在 125%/150% 缩放和双屏下的浮窗位置、原生标题栏颜色；
- 若杀毒软件误报 PyInstaller/Inno Setup 产物，需考虑代码签名；安装版已经提供。

### P2：产品增强（非阻塞）

- 会话备注编辑、删除/合并会话（需确认的数据安全交互）；
- 单实例锁 + 第二次启动时唤起已有窗口（Windows 命名管道/QLocalServer）；
- 更长的历史分析：日/周趋势、区间占比、HRV（RR 数据已保存）；
- 暂停/继续会话；
- 高 DPI 与屏幕阅读器无障碍检查；
- 自动更新（当前刻意保持离线；安装包不检查更新）。

## 5. 代码地图与修改入口

| 想改什么 | 去哪里 |
| --- | --- |
| 心率协议/区间/时间规则 | `hearttrace/domain.py` + `tests/test_domain.py` |
| 数据库/统计 | `hearttrace/storage.py`，迁移见 `_migrate()` |
| 蓝牙行为 | `hearttrace/ble_worker.py`，状态机注释在文件头 |
| 会话与来源切换 | `hearttrace/monitor.py` |
| 归档格式 | `hearttrace/archive.py` + `tests/test_archive.py` |
| 页面布局/文案 | `hearttrace/ui/*_page.py` |
| 主题 palette / QSS / 系统检测 | `hearttrace/ui/theme.py` + `tests/test_theme.py` |
| 主题切换重建 | `MainWindow._apply_theme_change()` / `_rebuild_ui_for_theme()` |
| 设备扫描分组 | `hearttrace/ui/dialogs.py` + `tests/test_ui.py` |
| 折线图 | `hearttrace/ui/chart.py` |
| 浮窗透明度 | `FLOAT_*` palette tokens + `floating.py::paintEvent` |
| 主窗口/托盘 | `hearttrace/ui/main_window.py` |
| 便携版打包 | `packaging/hearttrace.spec` + `scripts/build.ps1` |
| EXE 安装包 | `packaging/hearttrace.iss` + `packaging/ChineseSimplified.isl` + `scripts/build_installer.ps1` |
| 源码归档 | `scripts/package_source.ps1`（`git archive HEAD`） |

## 6. 重要约定与坑

1. **不要在 BLE 回调线程里写 SQLite 或操作 Widget。** 回调只 `emit` Qt 信号。
2. **不要在 QThread.start() 后假设 loop 已就绪。** 扫描请求使用 `BleWorker`
   内部待投递队列；新增动作请通过 `_submit()`。
3. **`setFixedHeight` 与全局 QSS 的 `min-height` 会打架。** 曾经的“最近记录”
   重叠问题即源于按钮 QSS 覆盖最小高度；现在用 `QFrame` 自绘行。新增可点击行
   建议沿用自定义 QFrame，而不是在按钮里塞复杂布局。
4. **`QTest.qWait()` 在 Windows 上可能阻止新建 QThread 获得 GIL。** UI 截图
   脚本使用真正的 `app.exec()` + QTimer；写多线程冒烟测试时注意这一点。
5. **数据时间**：领域对象是本地 aware datetime，数据库存 UTC ISO 字符串；
   分钟聚合依赖 SQLite `localtime`。不要混用 naive datetime。
6. **归档要一致快照**：先 backup 再从快照导 CSV，避免采样过程中数据不一致。
7. **用户数据不随包/仓库走**：默认 `%LOCALAPPDATA%\HeartTrace`。改路径通过
   `--data-dir` 或 `HEARTTRACE_DATA_DIR`。
8. **主题重建会替换中央 QWidget**：重建前 `_disconnect_controller_signals()`，
   新页面构建后重连；Toast 必须挂在中央根控件上，否则旧主题 Toast 会残留。
   新增页面若直接连接控制器信号，请确认重建路径能安全断开。
9. **新颜色 token 必须同时加入深/浅 palette**，QSS 中不要写死颜色，否则浅色
   主题会局部失效。`theme.py` 使用动态 globals，Ruff F821 已用文件级 ignore
   处理，不要误删。
10. **浮窗透明**：`FLOAT_TOP_ALPHA` / `FLOAT_BOTTOM_ALPHA` 控制灰度玻璃的
    不透明度；修改后同时检查深/浅主题和复杂桌面背景下的可读性。

## 7. 环境备注

- 开发机 Python 3.12.10 x64；PySide6 6.10.3；bleak 1.1.1；Windows 11 26200。
- 测试/截图环境 Qt colorScheme 为 Light；双主题均通过截图和自动化验证。
- 项目 `.venv` 不纳入交付仓库（可由 setup 脚本重建）。
- 打包版为 one-dir；不要用 `--onefile`，Windows BLE/winrt 原生依赖排查困难。
- 如果接手环境没有蓝牙，所有测试仍可运行；请用演示模式验证 UI。

## 8. 关键文档

- [架构说明](../ARCHITECTURE.md)
- [开发指南](../DEVELOPMENT.md)
- [BLE 协议](../BLE_PROTOCOL.md)
- [用户指南](../USER_GUIDE.md)
- [发布清单](../RELEASE_CHECKLIST.md)
- [开发日志](DEVELOPMENT_LOG.md)
- [技术决策](../decisions/)
