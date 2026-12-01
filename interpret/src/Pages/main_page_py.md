# main_page.py

## 1. File Responsibility

主窗口和导航框架，组织主页、功能、设置、更多页面，管理页面动画并启动截图分析线程。

## 2. Dependencies and Inputs

依赖 PySide6 动画/图形控件、采集/视觉/分析/控制模块及所有页面。输入为设置页偏好、窗口目标和用户导航操作。

## 3. Execution and Processing Flow

1. `MainWindow.__init__()` 创建无边框窗口、标题栏、导航、四个页面和信号连接，并在加载 `THEME` 后调用 `apply_tooltip_theme()`，确保局部主窗口主题不会覆盖 `QToolTip` 样式。
2. `TitleBar` 处理窗口拖动、最小化和关闭。
3. `PageHost.show_page()` 可无动画切页或先退出再错峰进入，并恢复焦点。
4. 窗口目标变化时停止旧线程；启动开关创建 `CapturePipeline` 并连接帧、错误和结束信号。
5. 设置变化时更新是否最小化和识别区域；关闭窗口时停止并等待采集线程。
6. `paintEvent()` 绘制背景与头部装饰。

## 4. Important Classes, Functions, and Variables

`TitleBar`、`PageHost` 和 `MainWindow` 是主要类。`_start_capture_pipeline()` 注入视觉、分析和控制依赖；`_vision_regions()` 决定手牌-only 模式。

## 5. Call Relationships

`src/main.py` 创建 `MainWindow`。主窗口调用 `CapturePipeline`、各页面和窗口选择模块。

## 6. Notes and Constraints

GUI 操作在主线程，截图与分析在线程中执行。停止管线会阻塞等待线程结束；动画对象通过 `KeepWhenStopped` 和 `deleteLater` 管理。
