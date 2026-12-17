# main_page.py

## v0.2.039 设备切换

初始化读取 SettingPage.saved_device。_apply_preferences 仅在检测范围或设备变化时重启已有采集。_start_capture_pipeline 用 partial 固定本次设备选择，在采集线程创建 MahjongVision。_on_capture_frame 从当前线程的原始识别结果提取三个模型的实际设备，显示在基础设置和主页状态栏提示里。手动选 GPU 后出现 CPU 回退会明确提示。停止采集后清空设备提示。

v0.2.0 功能接入：_analysis_config 在自动役满开启时传滑条配置，关闭时传不可变空偏好用于普通向听；捕获启动与运行中的更新共用此接口。功能开关和 strategy_changed 触发 _queue_analysis_update，完整新 AnalysisEngine 排入采集线程下一帧生效，不直接跨线程改状态或重载视觉模型。

v0.2.008 移除主页当前策略行及 set_strategy_info 调用；每帧 `_on_capture_frame` 只更新原状态栏耗时与鼠标、分析、控制状态悬停提示。

## 1. 文件职责

主窗口和导航框架，组织主页、功能、设置、更多页面，管理页面动画并启动截图分析线程。

## 2. 依赖与输入

依赖 PySide6 动画和图形控件、采集、视觉、分析、控制模块及所有页面。输入为设置页偏好、窗口目标和用户导航操作。系统窗口名、自绘标题栏和托盘提示统一使用 widgets.APP_NAME，切换鼠标状态时保留软件名。

## 3. 执行流程

1. `MainWindow.__init__()` 创建无边框窗口、标题栏、导航、四个页面和信号连接，并在加载 `THEME` 后调用 `apply_tooltip_theme()`，确保局部主窗口主题不会覆盖 `QToolTip` 样式。
2. `TitleBar` 处理窗口拖动、最小化和关闭。
3. `PageHost.show_page()` 可无动画切页或先退出再错峰进入，并恢复焦点。
4. 创建共享 ControlAdapter 与 GlobalHotkeys，默认关闭鼠标，注册 F10/F11 或已保存组合；关闭窗口时注销。连接设置页 shortcut_recording_changed：开始录入先停鼠标并暂停全局热键，完成或取消后恢复原绑定，注册冲突显示在设置页。录入中忽略残留的启停事件，按钮普通聚焦时仍允许正常快捷键操作。
5. HomePage 接收与 FunctionPage 相同的 FEATURES 元数据。功能页恢复 ini 后调用 `_connect_feature_controls`：主页总开关请求交给功能页公开 set_feature_enabled；功能页 feature_toggled 回传主页，启动时同步已保存状态且不发出重复操作。原功能页信号继续控制执行许可与分析器更新，齿轮沿用 `_open_feature` 定位对应功能分类并聚焦开关。这不会开启鼠标控制。目标变化先取消鼠标，再停止旧线程。启动管线注入共享控制器，并用 FunctionPage.yakuman_config() 的不可变快照创建 YakumanAdvisor / AnalysisEngine。自动开局使用独立设置。
6. 每帧把鼠标状态、开局/点击等待原因与分析状态放入主页悬停提示。capture_waiting 只更新等待加载提示，不调用会禁用鼠标的错误处理。保存控制参数停止鼠标并重新绑定热键；普通偏好仍控制最小化和识别区域。
7. 关闭、停止或管线异常先禁用鼠标，再等待线程；paintEvent 绘制背景与头部。
8. 初始化结束后 `_setup_mouse_notifications` 创建系统托盘图标和主线程 200ms 定时器，以当前鼠标状态为基线，启动时不弹“已关闭”。`_sync_mouse_notification` 只在实际状态改变时更新托盘提示，并按保存的通知偏好调用系统 `showMessage`；快捷键成功启停立即同步，重复按键不会重复弹窗，未启动采集时请求开启不虚报成功。定时器也观察工作线程异常停止、保存设置、换窗口、停止工具及录入快捷键引起的关闭。系统不支持托盘或消息时直接跳过通知，不影响控制。
9. 点击托盘图标恢复并激活主窗口。退出先停止通知定时器、隐藏托盘，再按原顺序关闭控制、热键和线程，避免退出时弹出关闭提示。

## 4. 重要类、函数与变量

TitleBar、PageHost 和 MainWindow 是主要类。_start_capture_pipeline 注入视觉、分析与控制。仅手牌设置开启时 _vision_regions 直接返回 state.REQUIRED 定义的十个牌区，同时 AnalysisEngine(hand_only=True) 只按自家牌切牌，牌河供控制器跟踪当前鸣牌来牌，不要求完整或全部识别正确；否则使用默认完整区域及完整校验。切换设置沿用重启管线逻辑，不保留旧范围建议。

`_tray` 在系统托盘不可用时为 None；`_notification_timer` 只在 GUI 线程读控制状态并使用托盘 API；`_notified_mouse_enabled` 无论通知开关是否启用都跟随状态，重新开启通知不重放旧状态。关闭通知仍保留托盘状态提示。

## 5. 调用关系

`src/main.py` 创建 `MainWindow`。主窗口调用 `CapturePipeline`、各页面和窗口选择模块。窗口图标固定读取 `resources/ui/icon.png`，文件缺失时回退到内置樱花图标。

## 6. 约束与边界

GUI 操作在主线程，截图与分析在线程中执行。停止管线会阻塞等待线程结束；动画对象通过 `KeepWhenStopped` 和 `deleteLater` 管理。

通知显示位置、时长和是否展示由系统控制，Windows 勿扰/专注助手可能隐藏通知；不抢焦点、不弹模态窗口。状态通知表示鼠标控制许可已开启或关闭，不代表某次打牌已执行或策略开关已启用。

## v0.2.023 Windows 最小化与还原

1. MainWindow 仍使用 Qt 的 FramelessWindowHint。showEvent 在 Windows 平台首次显示或主动重新显示时取得原生窗口句柄，调用 _enable_native_minimize。系统自动还原时跳过重复初始化，离屏测试和其他平台沿用 Qt 默认行为。
2. 通过标准库 ctypes 读取 GWL_STYLE。保留原有样式，加入 WS_CAPTION、WS_SYSMENU、WS_MINIMIZEBOX 并去掉 WS_MAXIMIZEBOX。样式已正确时直接返回。SetWindowPos 仅通知系统重新计算窗口框架，保留大小、位置、层级和焦点。刷新失败时尝试恢复原样式，系统调用异常时报告警告。
3. nativeEvent 对 WM_NCCALCSIZE 返回零，整个矩形都交给自绘界面，其他消息交回 Qt。Windows 11 首次显示时请求 DWM 使用系统圆角且不绘制彩色外框，保持与最小化还原后的外观一致。
4. 标题栏按钮与启动工具后的自动最小化共用 showMinimized，托盘恢复使用 showNormal。动画由 Windows 播放，尊重用户的系统动画设置。程序不修改系统设置。

## v0.2.004 启动与读牌观察

_toggle_capture_pipeline 在有效目标且尚未运行管线时，先调用 activate_window 恢复/激活雀魂，成功后启动采集，再按已保存偏好最小化工具箱。失败时恢复启动按钮并显示原因，不启动半成品管线。游戏未运行时原禁用规则保留。_vision_regions 在仅手牌模式下返回含自家三牌区、四家牌河、其他三家副露的十区元组；完整模式仍返回 None。为记录四家的出牌及吃碰杠，始终采集十个可见牌区；hand_only 仍单独传给分析引擎，只约束分析范围。
