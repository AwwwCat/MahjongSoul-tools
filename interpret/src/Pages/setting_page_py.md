# setting_page.py

## v0.2.039 识别设备

基础设置用 LanguageComboBox 显示自动、GPU (CUDA)、CPU。初始化时通过 inference_device 读取设备，_reset 选中自动，_save 与其他选项一起写入 settings.ini 的 vision/device。只有成功保存后更新 saved_device 并发出原有 preferences_saved 信号。set_device_status 显示来自识别帧的实际运行设备。

## 1. File Responsibility

设置页管理基础、工具、按键、自动化、通知五个分区，持久化到软件根目录 settings.ini。保留主标题，分组小标题加粗加深，删除设置页立绘及其占位。表单使用全部右侧空间，粉色滚动条与功能页一致。

## 2. Dependencies and Inputs

依赖 PySide6 `QSettings`、属性动画、透明度效果和共享 widgets。输入是用户开关、分区点击、保存/恢复默认操作，以及配置文件现有值。

## 3. Execution and Processing Flow

1. 初始化 QSettings、侧栏和五个滚动表单。settings_path 可注入临时路径测试，默认软件根目录。
2. 加载原有布尔偏好与 ControlSettings，仅把 ini 缺少的 control 字段补为默认值，不覆盖现有值。损坏参数显示错误并用关闭状态下的默认表单，保存时仍可修复。场次仅铜、银、金、友人场。开局选项新增“友人场自动添加电脑”和“大厅取消操作间隔”，均默认关闭，保存/恢复默认/重启恢复沿用现有 control 分组流程。
3. `_row()` 用 `RevealSlot` 包装设置行并登记，同时显式启用 `WA_StyledBackground`，确保不同 Qt 渲染后端下卡片背景仍由主题样式绘制。
4. 切换分区时先给 `QStackedWidget` 添加透明效果，100ms 淡出后切换索引，再用 180ms 淡入；动画结束后移除图形效果，恢复正常子控件合成。
5. 快捷键使用 `_ShortcutRecorder` 按钮录入，浅粉背景、7px 圆角、10pt 字体与自动化数值框一致。点击后等待组合键，忽略修饰键单独按下和自动重复；复用 parse_hotkey 校验，非法按键保留旧值并提示。抬起主键时提交，Esc、失焦、隐藏或再次点击取消。录入中接管 ShortcutOverride，避免 Ctrl+数字被主窗口导航截走。只允许同时录入一个按钮，对外汇总 `shortcut_recording_changed`。保留 keySequence/setKeySequence/keySequenceChanged 接口，以复用原有加载与保存流程。
6. 保存前要求录入已完成，再校验快捷键、参数范围和上下限，调用 MainWindow 注入的 control_settings_apply，先确认系统热键可注册。注册失败不落盘。通过后一起写回布尔值和 control 分组，sync 失败尝试恢复原运行时设置。
7. 恢复默认只修改界面，点击保存后才持久化。
8. `_notification_settings` 复用表单、卡片和动画，提供“鼠标自动化通知”开关，默认开启；与其他布尔设置一起保存到 `settings.ini` 的 `[notifications] mouse_automation`。`mouse_notifications_enabled()` 只读取已保存值，切换未保存不生效。旧 ini 缺此键时自动补齐默认值，不迁移配置；恢复默认也需保存。

## 4. Important Classes, Functions, and Variables

DEFAULTS 包含 run_minimized、hand_only 和 notifications/mouse_automation；preferences() 仍返回前两值以兼容调用方，通知由独立 getter 读取。control_preferences() 收集两个热键、自动开局场次/人数、补电脑/大厅间隔开关和鼠标参数。曲率 UI 为百分比，存储时除以一百。自动开局关闭时将子卡片 disabled、locked，变暗且无法编辑。补电脑卡片还要求场次为友人场，切换场次立即更新锁定但保留勾选值。大厅间隔选项对所有自动开局场次可用，只取消两次大厅操作冷却，不修改鼠标移动参数。所有参数保存后生效。

_StepButtons 为整数/浮点数值框创建独立上下按钮，右侧上下排列，边界禁用、支持长按，避免原生步进区域样式叠加；滚轮交给表单。数值框、内部 QLineEdit 和按钮均指定 10pt，防止像素主题下 pointSize=-1 导致 Qt 按压缩放字体报警。_form 负责主标题、加粗分组和粉色细滚动条，_row 继续使用 RevealSlot。

## 5. Call Relationships

MainWindow 连接 preferences_saved 和 shortcut_recording_changed，并注入热键和控制参数的运行时应用回调。开始录入先停鼠标并释放系统热键，完成或取消后重新注册旧绑定；恢复失败的错误由主窗口写入反馈，用户可重新保存修复。修改参数清除保存反馈，恢复默认只改表单，保存时才生效。

## 6. Notes and Constraints

“仅检测手牌”控制自家牌优先的自动出牌模式：严格识别手牌、摸牌及自家副露，额外观察四家牌河，只供确认当前可鸣的弃牌。历史牌河错误和缺失不阻塞切牌、不进入剩余牌概率估算；当前来牌或自家牌不确定时不能碰。副标题明确说明此范围，状态仍注明仅按自家牌分析。保存后由主窗口重建管线生效，不在设置页直接执行鼠标动作。

语言目前仅简体中文。自动开局选项不等于模板已齐全，缺失资源由控制阶段明确等待。原淡出/淡入和页面进入动画保留。设置卡片继续保留样式背景属性。
