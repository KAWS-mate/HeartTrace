# 架构说明

本文描述心迹 1.0 的内部分层、线程模型、数据流和扩展点。目标读者是接手开发
或需要排查问题的工程师。用户操作说明见 [USER_GUIDE.md](USER_GUIDE.md)。

## 1. 设计目标

1. **蓝牙不卡界面**：扫描、连接、断线重连全部在独立线程事件循环中执行。
2. **数据先落盘**：每一条有效样本先写入 SQLite，再更新显示；异常退出最多丢失
   当前正在传输的一条数据。
3. **实时与历史共用一套领域规则**：BLE 解析、分钟聚合、区间计算独立于 Qt/UI。
4. **可迁移、可恢复**：用户数据不放在安装目录；归档包含一致性数据库快照、
   CSV 和校验清单。
5. **可继续开发**：分层明确，脚本、测试、ADR 和交接文档齐全。

## 2. 分层与数据流

```text
  ┌──────────────────────────── Qt 主线程 ─────────────────────────────┐
  │                                                                    │
  │  BleWorker(QThread)                                                │
  │   ├─ 扫描结果 ─────────────┐                                       │
  │   ├─ 连接状态 ─────────────┤                                       │
  │   └─ HeartSample ──────────┤ Qt queued signals                      │
  │                            ▼                                       │
  │   Simulator(QTimer) ──> MonitorController ──> SQLite (WAL)         │
  │                            │      │                                │
  │                            │      └─> session_started/ended         │
  │                            └────────> reading signal ──> 页面/浮窗  │
  │                                                                    │
  │  MainWindow: LivePage / HistoryPage / ArchivePage / SettingsPage   │
  └────────────────────────────────────────────────────────────────────┘
```

关键约束：

- **只有主线程访问 SQLite 与 Qt Widget**。`BleWorker` 的回调只做协议解析并
  `emit` 信号，不碰数据库。
- `HeartSample`、`SessionRecord`、`MinuteBucket` 都是普通 dataclass，
  易于单元测试，避免把数据库行对象泄漏到 UI。
- `MonitorController` 不依赖具体窗口，可单独构造和测试；它决定会话边界。

## 3. 模块职责

| 模块 | 职责 | 不负责 |
| --- | --- | --- |
| `domain.py` | 协议解析、样本/会话/分钟模型、心率区间、时间格式 | I/O、Qt |
| `storage.py` | schema v1、SQL、事务、聚合查询、孤儿会话修复 | 蓝牙、UI |
| `archive.py` | CSV 导出、ZIP 归档、manifest 校验 | 用户交互 |
| `ble_worker.py` | BLE 扫描、连接、订阅 0x2A37、指数退避重连 | 写数据库 |
| `simulator.py` | 生成可信的演示波形 | 真实测量 |
| `monitor.py` | 数据源切换、会话开始/结束、状态机、错误路由 | 页面布局 |
| `config.py` | 用户偏好的容错读写与范围校验 | 运行期状态 |
| `paths.py` | 本地数据目录解析（支持环境变量/命令行覆盖） | 自动创建所有子目录 |
| `app.py` | QApplication 初始化、日志、生命周期收尾 | 业务逻辑 |
| `ui/*` | 展示、交互、设计系统 | 直接蓝牙/SQL |

## 4. BLE 线程模型

`BleWorker` 继承 `QThread` 并重写 `run()`，在内部创建独立的 asyncio 事件循环：

```text
UI thread                         BLE QThread
─────────                         ───────────
request_scan()  ──queue/submit──> BleakScanner.discover(7s)
request_connect() ──────────────> BleakClient.connect()
                                    start_notify(0x2A37)
measurement signal <──emit──────── 解析 flags → HeartSample
connection_state signal <──emit──── 状态机
```

- UI 在 `QThread.start()` 后可能立刻发出扫描请求，此时 asyncio loop 尚未创建。
  因此 `BleWorker` 维护了线程安全的**待投递协程队列**，loop 就绪后统一下发，
  避免协程泄漏或“点了扫描没反应”。
- 断线回调 `_on_unexpected_disconnect` 只调度异步清理任务，不能在回调内直接
  `await`。
- 自动重连间隔为 2/3/5/8 秒，最多 4 次；用户主动断开或退出会取消重连。
- 关闭时先取消扫描、关闭客户端，再停止 loop 并 join QThread；超时也不会让
  Qt 对象悬空。数据层已先完成会话收尾。

状态机（`ConnectionState`）：

```text
IDLE ──connect──> CONNECTING ──成功──> CONNECTED
  ▲                    │                  │
  │                    └──失败──> DISCONNECTED
  │                                       │意外断开
  │                                   RECONNECTING ──成功──> CONNECTED
  │                                       └──重试耗尽──> DISCONNECTED
  └────────────用户断开 / 演示模式───────────────
```

演示模式是独立状态 `DEMO`，只由 `Simulator` 驱动；UI 和数据库通过 `source`
字段区分，归档不会把演示数据伪装成真实设备数据。

## 5. 会话与持久化

### 会话边界

- 第一条有效心率到达时创建 `sessions` 行；该样本同时写入 `samples`。
- 断开、停止演示、切换设备或退出时写入 `ended_at`。
- 应用上次异常退出（断电/崩溃）留下的未结束会话，在下次启动
  `finalize_orphan_sessions()` 时以最后一条样本时间收尾，并写入备注。

### Schema v1

```sql
sessions(
  id TEXT PRIMARY KEY, started_at TEXT, ended_at TEXT,
  device_name TEXT, device_address TEXT, source TEXT, note TEXT
)
samples(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT REFERENCES sessions(id) ON DELETE CASCADE,
  ts_utc TEXT, bpm INTEGER, rr_ms TEXT, contact INTEGER, energy_kj INTEGER
)
```

- 时间在磁盘上统一为 **UTC ISO8601**（毫秒精度，`Z` 结尾）；读取时转为本地 aware
  datetime。分钟分组使用 SQLite `localtime`，使图表刻度符合用户本地时区。
- `rr_ms` 使用 JSON 数组保存，以兼容一次通知多个 RR 间期；当前 UI 不展示 RR，
  但保留原始数据便于未来心率变异性（HRV）分析。
- WAL 模式让读写更稳，同时 `backup_to()` 使用 SQLite Online Backup API 生成
  一致性快照，不直接复制 `.db` 文件。

### 分钟聚合

实时和历史图表都查询 `minute_buckets()`：

```sql
SELECT strftime('%Y-%m-%dT%H:%M:00', ts_utc, 'localtime') AS minute_local,
       AVG(bpm), MIN(bpm), MAX(bpm), COUNT(*)
FROM samples
WHERE ts_utc >= ? AND ts_utc < ? [AND session_id = ?]
GROUP BY minute_local
```

图表的线是每分钟**平均心率**；半透明区域是该分钟的**最低到最高**。这样既满足
“按每分钟显示”，又不会丢掉瞬时峰值。原始秒级数据完整保留。

## 6. 界面结构

- 设计系统位于 `ui/theme.py`，颜色、字体、QSS 集中管理；没有散落的颜色字面量。
- `MainWindow` 负责四页导航、顶部状态、浮窗和托盘，不参与采集逻辑。
- 首屏与归档页放在 `QScrollArea` 中，兼容 1366×768 等较小屏幕；历史页也可滚动。
- `HeartRateChart` 为自绘控件，使用 QPainter 绘制网格、Catmull-Rom 平滑线、
  渐变面积、最低~最高带、悬浮提示。选择自绘而非图表库的原因见
  [ADR-0001](decisions/0001-python-pyside6.md)。
- 浮窗是 `Qt.Tool | FramelessWindowHint | WindowStaysOnTopHint` 的独立顶层窗口，
  不占用任务栏、关闭不停止采集；位置和尺寸持久化，并做离屏校验。背景是低不透明度
  灰色玻璃，每帧先清空透明画布再绘制，防止残影。
- 浮窗四边/四角有 8px 左右的缩放热区，按住拖动即可调整大小；内容按
  `min(width/244, height/128)` 等比缩放字号、心形、图标与间距。右下角绘制细线
  缩放提示，右键菜单可恢复默认尺寸。
- 关闭主窗口的默认行为是隐藏到托盘（可设置关闭即退出），这与“长时间记录”
  的主场景一致。

### 6.1 主题系统

`ui/theme.py` 维护深/浅两套 palette。模块级颜色名通过 `_apply_palette()` 动态
更新，使 `theme.SURFACE` 这类引用在自绘控件中也保持简洁。主题请求模式支持：

- `system`：`QStyleHints.colorScheme()` 检测 Windows 应用主题，Unknown 时回退到
  注册表 `AppsUseLightTheme`；每 4 秒轮询兜底；
- `light` / `dark`：用户手动固定。

主题变化采用“重建中央控件”的方式（`MainWindow._rebuild_ui_for_theme`），因为
大量控件在构造时缓存了内联颜色。重建前会断开控制器订阅，随后由新页面重新连接，
避免旧页面的 Python slot 在 C++ 控件已销毁后仍被触发；托盘与监控服务不重建。
快捷的日/月按钮和设置页的「跟随系统 / 浅色 / 深色」都会持久化到
`config.json` 的 `theme_mode`。Windows 标题栏通过
`DwmSetWindowAttribute(DWMWA_USE_IMMERSIVE_DARK_MODE)` 同步。

### 6.2 扫描结果分组

`DeviceDialog` 把 `DiscoveredDevice.has_heart_rate_service` 为真的设备放在
「心率设备」组，其余设备放入「其它蓝牙设备」组并默认隐藏。用户展开后仍可尝试
连接普通设备，因为存在“连接后才发现心率特征”的边缘设备；连接后仍会校验
0x2A37，避免误把普通设备当作心率源。

## 7. 归档格式与恢复

`ArchiveService.create_archive()`：

1. 用 SQLite Backup API 在临时目录生成一致性快照；
2. **从该快照**导出会话列表与全部样本 CSV，确保三份数据同源；
3. 写出 manifest（应用版本、schema 版本、行数、每个文件的 SHA-256）；
4. 压缩为 ZIP；失败时异常向上抛，原数据不受影响。

归档是“备份”，不是“同步”：程序不会自动恢复旧归档，也不会删除数据库。

## 8. 错误处理策略

| 场景 | 行为 |
| --- | --- |
| 蓝牙适配器未就绪 | 扫描页显示中文可操作提示；状态回到未连接 |
| 设备没有 0x2A37 | 连接失败并提示该设备可能未开启心率广播 |
| 单条数据格式错误 | 跳过该条，30 秒内最多一次警告；不中断会话 |
| 写入数据库失败 | 日志记录 + Toast 提示；实时显示继续，不崩溃 |
| 意外的 BLE 断线 | 结束当前会话 → 自动重连 → 成功后开始新会话 |
| 应用崩溃/断电 | 下次启动修复未结束会话；最多丢当前一条样本 |
| 归档/导出失败 | 保留原数据；显示错误，不产生半成品成功提示 |

所有关键失败都会写 `%LOCALAPPDATA%\HeartTrace\logs\hearttrace.log`。

## 9. 扩展点

- **新增数据源**：实现“每秒产生 HeartSample”的对象，并像 `Simulator` 一样连接到
  `MonitorController._on_sample`；会话与存储无需改动。
- **新增分析**：RR 原始数据已经保留，可直接查询 `samples.rr_ms`。
- **新增页面**：在 `ui/` 中实现 QWidget，接入 `MainWindow.stack` 和导航；
  页面只依赖 controller/database。
- **数据库迁移**：在 `Database._migrate()` 中根据 `PRAGMA user_version` 增量执行；
  不要修改已发布版本的 schema 而不升版本。
- **跨平台**：数据层和 bleak 线程已基本可移植；文件选择、托盘、启动脚本目前以
  Windows 为主。macOS 的 BLE 地址/权限与打包需另行验证。

## 10. 测试策略

- 纯领域单测覆盖协议 flags、截断数据、区间边界、分钟聚合。
- 临时 SQLite 覆盖会话生命周期、查询、孤儿修复、备份。
- 归档测试解压 ZIP 并重新计算每个文件的 SHA-256。
- 控制器测试使用 `enable_bluetooth=False`，以确定样本驱动 demo 会话。
- UI 冒烟测试使用 `QT_QPA_PLATFORM=offscreen`，验证四页导航、浮窗、主题实时切换、
  设备分组收展与无蓝牙扫描错误态。
- 用户实机截图已确认 Xiaomi Watch S4 A076 的发现与实时心率显示；开发构建机
  蓝牙适配器仍不可用，因此断线重连和发布包的真机回归需按发布清单继续确认。
