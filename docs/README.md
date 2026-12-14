# 文档索引

| 文档 | 读者 | 说明 |
| --- | --- | --- |
| [交接手册](../交接手册.md) | 接手者/交付者 | **入口**：交付物、构建、归档、数据位置、已知限制 |
| [USER_GUIDE.md](USER_GUIDE.md) | 使用者 | 安装、手表设置、浮窗、历史、归档、恢复、FAQ |
| [BLE_PROTOCOL.md](BLE_PROTOCOL.md) | 使用者/开发者 | 0x180D/0x2A37 协议、flags 示例、排错 |
| [ARCHITECTURE.md](ARCHITECTURE.md) | 开发者 | 分层、线程模型、双主题、扫描分组、schema、扩展点 |
| [DEVELOPMENT.md](DEVELOPMENT.md) | 开发者 | 环境、测试、主题、数据库迁移、BLE 调试、打包 |
| [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md) | 维护者 | 发版逐项核对 |
| [history/HANDOFF.md](history/HANDOFF.md) | 接手者 | **先读**：当前完成度、P0 待办、坑 |
| [history/DEVELOPMENT_LOG.md](history/DEVELOPMENT_LOG.md) | 参与者 | 变更/决策/验证时间线 |
| [decisions/](decisions/) | 开发者 | 技术决策记录（ADR） |

## 30 秒理解项目

1. `hearttrace/ble_worker.py` 在后台线程接收手表心率；
2. `monitor.py` 把样本交给 `storage.py` 自动保存，并通知 UI；
3. `ui/live_page.py` 显示实时数字，`ui/chart.py` 画每分钟曲线；
4. `ui/floating.py` 是低不透明度置顶浮窗；
5. `ui/theme.py` 提供深/浅/跟随系统主题，主题切换会重建中央界面；
6. `ui/dialogs.py` 将扫描结果分成心率设备与可收起的普通蓝牙设备；
7. `archive.py` 生成可长期保存的 ZIP；
8. 所有路径/配置在 `paths.py`、`config.py`；
9. 测试：`.\.venv\Scripts\python.exe -m pytest -q`（当前 54 项）。

## 当前重要提醒

用户实机截图已确认 Xiaomi Watch S4 A076 可发现并显示实时心率；构建机的蓝牙
适配器仍返回“设备未就绪”。接手后按 [HANDOFF](history/HANDOFF.md) 的 P0 清单
补做断线重连、多品牌和打包版真机回归。
