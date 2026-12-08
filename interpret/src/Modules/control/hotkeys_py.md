# hotkeys.py

## 职责与依赖

通过 Win32 RegisterHotKey 和 Qt 原生事件过滤器实现后台也生效的启停快捷键。依赖 ctypes、PySide6，必须在有 QApplication 的 GUI 线程创建，不需要键盘钩子库。

## 执行流程

1. GlobalHotkeys 绑定 Win32 参数类型并安装持久持有的 _Filter。
2. configure 校验两键，注销旧绑定，使用 MOD_NOREPEAT 注册新绑定。部分失败时注销已注册部分并恢复旧绑定，错误交给设置页显示。
3. _Filter 处理 windows_generic_MSG/windows_dispatcher_MSG 中 WM_HOTKEY；仅在有注册绑定、未暂停且未关闭时分发，固定两 ID 分别发出 activated(True/False)，防止录入期间残留事件触发操作。
4. MainWindow 收到关闭动作立即取消鼠标；开启动作要求已启动采集，并排除正在编辑快捷键的场景。
5. `set_suspended(True)` 保留绑定配置并注销两键，让 Qt 按键录入收到原本被 RegisterHotKey 截走的 F10/F11。恢复时重新注册；失败则清除活跃绑定并退出暂停状态，抛出错误供 UI 提示，后续 configure 可以用新组合修复。暂停期间 configure 只更新待恢复绑定。
6. close 注销两个 ID 并移除过滤器，标记 `_closed`，此后暂停状态变化不再重新注册，避免关闭窗口时控件 hideEvent 恢复热键；软件退出不残留热键。

## 约束

系统占用的快捷键不能强行覆盖。热键事件由 GUI 事件循环分发；停止工具、换目标、退出时会先取消动作再等待线程，避免等待期间无法中断已有动作。测试可注入假 Win32 API，实际系统注册和释放也已进行只注册不发送键盘输入的验证。
