# ADR-0003：独立 QThread 运行 asyncio BLE 事件循环

- 状态：已采纳
- 日期：2026-12-01
- 影响版本：1.0.0

## 背景

bleak 是 asyncio 库，而 PySide6 有自己的主事件循环。如果直接在 UI 线程
`asyncio.run()` 扫描/连接，会出现最长 7–15 秒的冻结；断线重连的 sleep 也会卡死界面。

## 候选方案

1. **qasync 合并 Qt 与 asyncio 事件循环**
   - 可行，但多一个依赖；Qt 与 asyncio 的异常/退出顺序更隐蔽，
     对“关闭时确保取消 BLE 任务”不够直观。
2. **每次操作临时起线程 + asyncio.run**
   - 状态（client、重连任务）难以在多次扫描/连接间共享，容易泄漏。
3. **一个长期存活的 QThread 内运行独立 asyncio loop**（采纳）
   - 所有 BLE 状态收敛在该线程，UI 通过 Qt signal 接收；
   - 线程生命周期与窗口一致，退出显式停止 loop；
   - 对开发者而言边界清晰。

## 决策

`BleWorker(QThread)` 在 `run()` 中创建 loop，UI 动作通过
`run_coroutine_threadsafe` 投递；loop 尚未就绪时进入线程安全队列，启动后统一投递。
只有 BLE 线程操作 `BleakClient`，只有主线程操作 Qt Widget 和 SQLite。

断线回调中不直接 await，而是 `loop.create_task()` 调度清理；重连在 BLE 线程内
按 2/3/5/8 秒退避，用户断开/应用退出可取消。

## 后果

- UI 保持响应；蓝牙错误通过信号进入统一错误处理。
- 关闭流程必须严格：请求断开 → 关闭客户端 → 停止 loop → join QThread。
  当前`stop_worker()` 设置超时并吞掉退出期异常，避免 Qt 对象悬空。
- 线程间不共享可变的 asyncio 对象；这是未来修改时要保持的规则。
- 调试 BLE 时需注意日志线程名（`Dummy-1` 是 QThread 的系统名），不要误以为
  是主线程异常。
