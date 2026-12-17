# window_picker.py

## 1. File Responsibility

通过 Win32 API 枚举和查找雀魂窗口，并维护配置中的窗口标题。

## 2. Dependencies and Inputs

依赖 ctypes、Windows API 和 `Pages.config`。输入是配置标题、排除句柄和用户选择的新标题。

## 3. Execution and Processing Flow

1. `configured_window_title()` 调用 Pages.config.window_title 读取 settings.ini 的 window/title，缺失时兼容旧版 JSON，读取失败时使用“雀魂麻將”。save_window_title 仅写入同一 INI 键，独立于软件显示名。
2. `_user32()` 加载并声明窗口 API。
3. `visible_windows()` 通过 `EnumWindows` 回调收集有标题的可见窗口。
4. `is_window_open()` 验证句柄、可见性和标题一致。
5. `find_window()` 按标题片段返回首个匹配窗口。

## 4. Important Classes, Functions, and Variables

`DEFAULT_WINDOW_TITLE` 是回退值。`_window_title()` 读取 Unicode 标题；`excluded_handles` 防止选择工具自身窗口。

## 5. Call Relationships

`HomePage` 使用选择、保存和状态轮询函数。

## 6. Notes and Constraints

仅支持 Windows。窗口标题变化会被视为不再匹配，用户需要重新选择；枚举错误会向上抛出 `OSError`。

## v0.2.004 激活已运行窗口

activate_window(handle) 校验目标存在且可见，最小化时使用 SW_RESTORE 恢复，再调用 SetForegroundWindow；系统拒绝且实际前台仍不是目标时明确报 OSError。正常窗口不改尺寸、不启动新进程、不修改保存标题。MainWindow 只在点击启动工具时调用，不在后台定时抢焦点。
