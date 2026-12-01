# 交接说明（Handoff）

> 更新时间：2026-12-01 · 版本：1.0.0
> 给接手开发/维护的人：先读完本页，再打开代码。

## 1. 一句话状态

一个可运行的 Windows 桌面心率接收器已经完成：标准 BLE 心率广播 → 实时界面 →
桌面浮窗 → SQLite 自动保存 → 分钟图表 → 历史 → 完整归档 → 便携版打包。
**尚未完成的是“在真实手表上复核成功连接”**，因为交付此版本的电脑蓝牙适配器
返回“设备未就绪”。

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

# 重新打包
powershell -ExecutionPolicy Bypass -File .\scripts\build.ps1
```

打包产物：`dist\HeartTrace\HeartTrace.exe`；
发布包：`release\HeartTrace-v1.0.0-win64.zip`。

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
- [x] 46 项自动化测试、Ruff 检查、UI 截图脚本、诊断脚本
- [x] PyInstaller 便携版构建，并通过 UI 自动化实际触发扫描，确认 winrt/bleak
  打包依赖可加载（本机蓝牙适配器不可用，扫描返回预期错误）

## 4. 最高优先级待办

### P0：真实手表连接验证（必须）

在至少两台支持标准心率广播的设备上验证：

1. 手表开启“心率广播”后能出现在扫描列表并显示「心率广播」徽标；
2. 连接成功、浮窗出现、曲线在 1–2 分钟内出现；
3. 戴着走动/运动时，BPM 与手表显示基本一致（允许几秒延迟）；
4. 关闭手表蓝牙/走远，确认会话结束、状态“正在重连”，恢复后自动接上并开新会话；
5. 断开后历史页有完整记录，归档可打开且样本时间正确；
6. 在目标 Windows 机器上（最好干净用户配置）测试一次便携版。

若失败，优先看：
`%LOCALAPPDATA%\HeartTrace\logs\hearttrace.log`、
`scripts\diagnose_bluetooth.py`、[BLE_PROTOCOL.md](../BLE_PROTOCOL.md)。

### P1：打包环境验证

- 在一个**没有安装 Python** 的干净 Windows 10/11 虚拟机运行便携版，
  确认 winrt/bleak 原生依赖齐全；
- 用真实手表跑一次打包版（源码能连不代表打包版能连）；
- 若杀毒软件误报 PyInstaller 产物，可考虑代码签名或改用安装器。

### P2：产品增强（非阻塞）

- 会话备注编辑、删除/合并会话（需确认的数据安全交互）；
- 单实例锁 + 第二次启动时唤起已有窗口（Windows 命名管道/QLocalServer）；
- 更长的历史分析：日/周趋势、区间占比、HRV（RR 数据已保存）；
- 暂停/继续会话；
- 高 DPI 与屏幕阅读器无障碍检查；
- 自动更新与安装器（当前刻意保持离线、便携）。

## 5. 代码地图与修改入口

| 想改什么 | 去哪里 |
| --- | --- |
| 心率协议/区间/时间规则 | `hearttrace/domain.py` + `tests/test_domain.py` |
| 数据库/统计 | `hearttrace/storage.py`，迁移见 `_migrate()` |
| 蓝牙行为 | `hearttrace/ble_worker.py`，状态机注释在文件头 |
| 会话与来源切换 | `hearttrace/monitor.py` |
| 归档格式 | `hearttrace/archive.py` + `tests/test_archive.py` |
| 页面布局/文案 | `hearttrace/ui/*_page.py` |
| 设计颜色/QSS | `hearttrace/ui/theme.py` |
| 折线图 | `hearttrace/ui/chart.py` |
| 浮窗 | `hearttrace/ui/floating.py` |
| 主窗口/托盘 | `hearttrace/ui/main_window.py` |
| 打包 | `packaging/hearttrace.spec` + `scripts/build.ps1` |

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

## 7. 环境备注

- 开发机 Python 3.12.10 x64；PySide6 6.10.3；bleak 1.1.1；Windows 11 26200。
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
