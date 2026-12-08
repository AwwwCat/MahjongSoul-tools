# test_page_animations.py

## 1. File Responsibility

本文件回归测试设置页动画和全局工具提示主题：验证设置行注册到 `reveal_slots`、分区切换动画，以及 `QToolTip` 使用浅色背景和深色文字。

## 2. Dependencies and Inputs

依赖标准库 `unittest`、`os`、`sys`、`pathlib` 以及 `mjst` 环境中的 PySide6。测试启动前设置 `QT_QPA_PLATFORM=offscreen`，避免创建可见窗口。

## 3. Execution and Processing Flow

1. 导入可用时加载 `QApplication`、`QTest` 和 `SettingPage`；缺少 PySide6 时跳过。
2. 创建并显示设置页，确认至少有两个 `RevealSlot`。
3. 调用 `_change_section(1)`，确认动画对象立即创建。
4. 等待淡出阶段结束，确认当前分区已经切换。
5. 等待淡入完成，确认动画引用释放，并确认 `QStackedWidget` 的图形效果已被移除，避免持续影响卡片背景绘制。
6. 关闭页面并处理 Qt 事件。
7. 调用 `apply_tooltip_theme()`，验证应用样式和主窗口 `THEME` 都包含 QToolTip 规则，且调色板背景不再使用系统黑色。

## 4. Important Classes, Functions, and Variables

`PYSIDE_AVAILABLE` 控制条件跳过；`SettingPageAnimationTest` 负责离屏动画验证。`QTest.qWait()` 驱动 Qt 事件循环但不进入应用主循环。

## 5. Call Relationships

测试直接调用 `SettingPage._change_section()` 和读取其动画状态；不启动主窗口、截图线程或游戏窗口。

## 6. Notes and Constraints

测试在无 PySide6 的 Python 环境中会跳过。离屏平台不会验证实际显示器的观感，但能验证动画对象、时序状态和最终透明度。
