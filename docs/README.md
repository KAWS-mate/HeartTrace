# 文档索引

| 文档 | 读者 | 说明 |
| --- | --- | --- |
| [USER_GUIDE.md](USER_GUIDE.md) | 使用者 | 安装、手表设置、浮窗、历史、归档、恢复、FAQ |
| [BLE_PROTOCOL.md](BLE_PROTOCOL.md) | 使用者/开发者 | 0x180D/0x2A37 协议、flags 示例、排错 |
| [ARCHITECTURE.md](ARCHITECTURE.md) | 开发者 | 分层、线程模型、schema、错误处理、扩展点 |
| [DEVELOPMENT.md](DEVELOPMENT.md) | 开发者 | 环境、测试、数据库迁移、BLE 调试、打包 |
| [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md) | 维护者 | 发版逐项核对 |
| [history/HANDOFF.md](history/HANDOFF.md) | 接手者 | **先读**：当前完成度、P0 待办、坑 |
| [history/DEVELOPMENT_LOG.md](history/DEVELOPMENT_LOG.md) | 参与者 | 变更/决策/验证时间线 |
| [decisions/](decisions/) | 开发者 | 技术决策记录（ADR） |

## 30 秒理解项目

1. `hearttrace/ble_worker.py` 在后台线程接收手表心率；
2. `monitor.py` 把样本交给 `storage.py` 自动保存，并通知 UI；
3. `ui/live_page.py` 显示实时数字，`ui/chart.py` 画每分钟曲线；
4. `ui/floating.py` 是置顶浮窗；
5. `archive.py` 生成可长期保存的 ZIP；
6. 所有路径/配置在 `paths.py`、`config.py`；
7. 测试：`.\.venv\Scripts\python.exe -m pytest -q`。

## 当前重要提醒

构建此版本的机器上蓝牙适配器返回“设备未就绪”，**真实手表连接尚未验证**。
接手后第一件事是按 HANDOFF 的 P0 清单在有手表的环境复核。
