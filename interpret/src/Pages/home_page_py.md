# home_page.py

## 1. File Responsibility

主页 UI，展示功能入口、雀魂窗口选择、采集状态和启动/停止按钮。

## 2. Dependencies and Inputs

依赖 PySide6 控件、窗口选择函数和共享 widgets。输入包括配置的窗口标题、用户选择结果、采集耗时与识别错误。

## 3. Execution and Processing Flow

1. 初始化主页布局、功能卡片和状态栏，并每三秒刷新窗口状态。
2. 用户选择窗口时枚举可见窗口、过滤标题，保存选择并发出 `window_target_changed`。
3. 状态定时器检查窗口是否仍存在，更新按钮可用性和成功/失败颜色状态。
4. 启动按钮发出 `capture_requested`；采集线程回调更新耗时或错误提示。
5. 页面切换和设置控制插画层显隐。

## 4. Important Classes, Functions, and Variables

`FEATURES` 定义四个功能卡片。`_choose_window()`、`_update_window_status()` 和 `_toggle_capture()` 处理主要交互；`set_capture_running()`/`set_capture_info()` 接收主窗口状态。

## 5. Call Relationships

`MainWindow` 连接本页的功能、窗口目标和采集信号，并调用状态更新方法。

## 6. Notes and Constraints

窗口轮询三秒一次，可能在游戏关闭后短暂显示旧状态。分析推荐目前通过管线更新对象提供，主页只展示采集耗时提示。
