# 发布检查清单

每次发布前逐项勾选；当前版本 1.2.0 已完成 [x] 的自动化/演示验证项，
真实手表断线重连、多品牌与干净虚拟机项仍需在具备条件时复核。

## 1. 版本与仓库

- [ ] `VERSION`、`pyproject.toml` 动态版本、`packaging/version_info.txt` 一致
- [ ] `CHANGELOG.md` 新增版本条目（日期、变更、验证结果）
- [ ] `docs/history/DEVELOPMENT_LOG.md` 记录本次发布
- [ ] `git status` 无意外未跟踪文件（`.venv`/`dist`/`release` 已忽略）
- [ ] 打 tag：`git tag -a vX.Y.Z -m "HeartTrace vX.Y.Z"`
- [ ] LICENSE、README、docs 无过期声明

## 2. 质量门禁

- [x] `.\.venv\Scripts\python.exe -m pytest -q` 全绿（当前 54 项）
- [x] `.\.venv\Scripts\ruff.exe check hearttrace tests scripts main.py` 通过
- [x] `.\.venv\Scripts\ruff.exe format --check hearttrace tests scripts main.py` 通过
- [x] `python -m compileall hearttrace main.py` 无语法错误
- [x] 深浅主题在 1380×870 下截图检查
- [ ] 手动检查新增页面在 1366×768 和 1920×1080 下的布局
- [ ] 高 DPI 缩放 125% / 150% 下检查浮窗、图表与标题栏

## 3. 功能验证

### 演示模式（无硬件也可）

- [x] 启动 `--demo`，首屏显示心率与分钟曲线
- [x] 浮窗自动出现、数值和区域颜色更新；拖动后重启位置保留
- [x] 历史页出现演示记录、曲线、导出 CSV
- [x] 创建归档成功；可用 ZIP 工具打开；manifest SHA-256 可重新计算
- [x] 设置保存后重启生效
- [x] 关闭主窗留在托盘，托盘可恢复和退出
- [x] 头部太阳/月亮按钮即时切换主题；重启后保持所选模式
- [x] 设置页「跟随系统 / 浅色 / 深色」保存后立即切换；系统模式可响应主题变化
- [x] 最大心率步进器的「− / +」按钮在深浅主题下均清晰可见，边界按钮正确禁用
- [x] 扫描页心率设备置顶、其它蓝牙设备默认收起且可展开
- [x] 浮窗双主题透明样式、拖动、双击打开主界面、关闭不中断记录
- [x] 浮窗四边/四角缩放、内容随尺寸缩放、重启恢复尺寸、右键恢复默认大小

### 真实蓝牙（P0，发布前必须）

- [x] 用户实机截图确认 Xiaomi Watch S4 A076 能出现在心率分组，并驱动实时浮窗
- [ ] 成功连接、订阅并收到数据（由开发者独立复测并保留日志）
- [ ] 至少两台设备/两种品牌交叉验证
- [ ] 手表远离触发断线 → 自动重连；恢复后新会话可正常记录
- [ ] 手机占用手表连接时，给出可理解提示
- [ ] 蓝牙关闭/适配器异常时，提示中文可操作信息且不崩溃
- [ ] 连续记录 ≥ 30 分钟，内存/CPU 正常；图表刷新不影响 UI
- [ ] 关闭窗口到托盘后继续记录；托盘退出后数据库完整
- [ ] 直接断电/结束进程后重启，会话自动收尾

## 4. 数据与归档

- [ ] 历史筛选“今天/7 天/30 天/全部”结果正确
- [ ] 时间显示为本地时间；跨午夜会话分钟聚合正确
- [ ] CSV 用 Excel 打开中文无乱码，时间/心率/RR 合理
- [ ] 归档 ZIP 含 5 个文件，README 与 manifest 完整
- [ ] manifest 中每个文件的 size/SHA-256 与实际一致
- [ ] 按 README 恢复数据库，重启后数据可见
- [ ] 归档期间继续记录，不出现锁库或崩溃
- [ ] 空数据/无会话时，历史/归档页不崩溃

## 5. 构建

- [x] `scripts\build.ps1` 成功生成 `dist\HeartTrace\HeartTrace.exe`
- [x] 生成 `release\HeartTrace-vX.Y.Z-win64.zip`
- [x] 生成 `release\HeartTrace-Setup-vX.Y.Z-win64.exe`（Inno Setup 6，简体中文）
- [x] 生成 `release\HeartTrace-vX.Y.Z-source.zip`（源码、文档、测试、构建脚本）
- [x] 安装包 `/VERYSILENT` 安装、启动、卸载全流程通过；卸载后用户数据目录保留
- [x] `SHA256SUMS.txt` 同时记录便携 ZIP、安装 EXE 与源码归档
- [x] 打包版演示模式启动、会话记录、WM_CLOSE 退出与数据库收尾通过
- [x] 打包版通过 UI 自动化点击「扫描并连接」，winrt/bleak 后端加载并发起扫描；
      本机适配器不可用，错误路径正常（**不等于**真实设备连接成功）
- [ ] 干净 Windows 虚拟机（未安装 Python）解压运行成功
- [ ] 在干净用户配置下通过安装包安装、创建快捷方式、卸载
- [ ] 打包版真实 BLE 心率设备连接验证通过
- [ ] 打包版主题切换、扫描分组与透明浮窗检查通过
- [ ] 图标、exe 文件属性/版本资源正确
- [ ] 杀毒软件扫描无误报（或已说明签名状态）
- [ ] 安装包当前未签名，已在发布说明中提示 SmartScreen 风险
- [ ] ZIP 解压后目录结构完整：exe、docs、README、LICENSE、VERSION

## 6. 文档

- [ ] README 截图与实际界面一致
- [ ] 根目录 `交接手册.md` 与详细 HANDOFF 的版本/路径一致
- [ ] 用户指南路径/按钮名称与当前版本一致
- [ ] BLE 文档准确反映新固件/新设备兼容情况
- [ ] 交接说明的已知问题与待办更新
- [ ] 无将开发机绝对路径、个人数据或临时路径写入正式文档/截图

## 7. 发布产物

- [ ] 发布 ZIP 名称与版本一致
- [ ] 发布安装包名称、文件版本、产品版本与 `VERSION` 一致
- [ ] 源码归档包含 `交接手册.md`、docs、tests、packaging 与 scripts
- [ ] 在发布说明中写明：Windows 版本、Python/依赖版本、BLE 支持范围、
      已知问题、真实设备测试结论
- [ ] 保存一份归档格式样例与校验说明
- [ ] 记录 SHA-256（如对外分发）：
      `Get-FileHash release\HeartTrace-vX.Y.Z-win64.zip -Algorithm SHA256`
      `Get-FileHash release\HeartTrace-Setup-vX.Y.Z-win64.exe -Algorithm SHA256`
      `Get-FileHash release\HeartTrace-vX.Y.Z-source.zip -Algorithm SHA256`
