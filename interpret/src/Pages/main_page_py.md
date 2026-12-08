# main_page.py

v0.2.0 功能接入：_analysis_config 在自动役满开启时传滑条配置，关闭时传不可变空偏好用于普通向听；捕获启动与运行中的更新共用此接口。功能开关和 strategy_changed 触发 _queue_analysis_update，完整新 AnalysisEngine 排入采集线程下一帧生效，不直接跨线程改状态或重载视觉模型。

每帧 `_on_capture_frame` 同步调用主页 set_strategy_info，将 recommendation 的主目标与原因直接显示；无建议时传控制/分析状态，结算和停止清理显示，普通等待保留最近目标。原状态栏耗时提示继续保留。

## 1. 文件职责

主窗口和导航框架，组织主页、功能、设置、更多页面，管理页面动画并启动截图分析线程。

## 2. 依赖与输入

依赖 PySide6 动画/图形控件、采集/视觉/分析/控制模块及所有页面。输入为设置页偏好、窗口目标和用户导航操作。

## 3. 执行流程

1. `MainWindow.__init__()` 创建无边框窗口、标题栏、导航、四个页面和信号连接，并在加载 `THEME` 后调用 `apply_tooltip_theme()`，确保局部主窗口主题不会覆盖 `QToolTip` 样式。
2. `TitleBar` 处理窗口拖动、最小化和关闭。
3. `PageHost.show_page()` 可无动画切页或先退出再错峰进入，并恢复焦点。
4. 创建共享 ControlAdapter 与 GlobalHotkeys，默认关闭鼠标，注册 F10/F11 或已保存组合；关闭窗口时注销。连接设置页 shortcut_recording_changed：开始录入先停鼠标并暂停全局热键，完成或取消后恢复原绑定，注册冲突显示在设置页。录入中忽略残留的启停事件，按钮普通聚焦时仍允许正常快捷键操作。
5. 目标变化先取消鼠标，再停止旧线程。启动管线注入共享控制器，并用 FunctionPage.yakuman_config() 的不可变快照创建 YakumanAdvisor / AnalysisEngine，使 ini 中保存的追求率参与本次分析。功能页自动决策/自动役满开关连接控制执行许可，连接后立即同步恢复的状态；这不会开启鼠标控制。自动开局使用独立设置。
6. 每帧把鼠标状态、开局/点击等待原因与分析状态放入主页悬停提示。capture_waiting 只更新等待加载提示，不调用会禁用鼠标的错误处理。保存控制参数停止鼠标并重新绑定热键；普通偏好仍控制最小化和识别区域。
7. 关闭、停止或管线异常先禁用鼠标，再等待线程；paintEvent 绘制背景与头部。
8. 初始化结束后 `_setup_mouse_notifications` 创建系统托盘图标和主线程 200ms 定时器，以当前鼠标状态为基线，启动时不弹“已关闭”。`_sync_mouse_notification` 只在实际状态改变时更新托盘提示，并按保存的通知偏好调用系统 `showMessage`；快捷键成功启停立即同步，重复按键不会重复弹窗，未启动采集时请求开启不虚报成功。定时器也观察工作线程异常停止、保存设置、换窗口、停止工具及录入快捷键引起的关闭。系统不支持托盘或消息时直接跳过通知，不影响控制。
9. 点击托盘图标恢复并激活主窗口。退出先停止通知定时器、隐藏托盘，再按原顺序关闭控制、热键和线程，避免退出时弹出关闭提示。

## 4. 重要类、函数与变量

TitleBar、PageHost 和 MainWindow 是主要类。_start_capture_pipeline 注入视觉、分析与控制。仅手牌设置开启时 _vision_regions 返回 hand/draw/meld_self 及四家 river 区域，同时 AnalysisEngine(hand_only=True) 只按自家牌切牌，牌河供控制器跟踪当前鸣牌来牌，不要求完整或全部识别正确；否则使用默认完整区域及完整校验。切换设置沿用重启管线逻辑，不保留旧范围建议。

`_tray` 在系统托盘不可用时为 None；`_notification_timer` 只在 GUI 线程读控制状态并使用托盘 API；`_notified_mouse_enabled` 无论通知开关是否启用都跟随状态，重新开启通知不重放旧状态。关闭通知仍保留托盘状态提示。

## 5. 调用关系

`src/main.py` 创建 `MainWindow`。主窗口调用 `CapturePipeline`、各页面和窗口选择模块。窗口图标固定读取 `resources/ui/icon.png`，文件缺失时回退到内置樱花图标。

## 6. 约束与边界

GUI 操作在主线程，截图与分析在线程中执行。停止管线会阻塞等待线程结束；动画对象通过 `KeepWhenStopped` 和 `deleteLater` 管理。

通知显示位置、时长和是否展示由系统控制，Windows 勿扰/专注助手可能隐藏通知；不抢焦点、不弹模态窗口。状态通知表示鼠标控制许可已开启或关闭，不代表某次打牌已执行或策略开关已启用。
