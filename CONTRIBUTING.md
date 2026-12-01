# 参与开发

感谢你维护心迹。这是一个本地优先、医疗声明明确的桌面工具，请优先保证
**数据不丢、设备可控、界面可解释**。

## 开始之前

1. 阅读 [交接说明](docs/history/HANDOFF.md) 和 [架构说明](docs/ARCHITECTURE.md)；
2. 按 [开发指南](docs/DEVELOPMENT.md) 安装环境；
3. 当前 P0 是真实 BLE 手表验证；如果你有支持心率广播的手表，优先协助验证。

## 开发流程

```text
Issue/需求 → 设计（必要时写 ADR）→ 分支 → 实现 + 测试 → 本地质量门禁
→ PR（描述行为变化和测试证据）→ Review → 合并 → 更新日志
```

- 分支命名：`feat/xxx`、`fix/xxx`、`docs/xxx`。
- 提交信息使用 Conventional Commits 风格：
  `feat(ui): add session note editing`、`fix(storage): clamp negative duration`。
- 小步提交；不要把格式化、重构和功能混在同一个提交里。

## 必做检查

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check hearttrace tests scripts main.py
.\.venv\Scripts\ruff.exe format --check hearttrace tests scripts main.py
```

- 新增业务逻辑必须有单元测试；
- 触达 UI 的修改请在 `assets/screenshots/` 重新生成截图（如用户可见）；
- 修改数据库结构必须升 schema 版本并提供迁移/测试；
- 修改 BLE 相关代码必须在 PR 中说明真实设备验证结果，或明确标注未验证。

## 设计约束

- 不引入账号、云同步、遥测；任何联网行为都必须默认关闭并明确征得用户同意。
- 不把数据写到程序目录/源码目录；用户数据只能出现在 `%LOCALAPPDATA%\HeartTrace`
  或用户显式选择的路径。
- BLE 回调线程不得访问数据库或 Widget。
- 医疗免责声明不得删除或弱化。
- 新增依赖需评估 PyInstaller 兼容性、许可证和打包体积，并更新
  `requirements*.txt`。

## 数据与隐私

请勿在 Issue/PR/测试中提交真实用户数据库、设备 MAC 地址或归档 ZIP。
测试必须使用临时目录与合成数据。

## 许可证

提交贡献即表示同意按项目的 MIT License 发布。
