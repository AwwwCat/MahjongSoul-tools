# setting_page.py

## 1. File Responsibility

设置页 UI，管理最小化启动和仅识别手牌两个偏好，并持久化到 `settings.ini`。设置行使用 `RevealSlot` 参与主窗口的错峰进入动画，分区切换使用淡出、切换、淡入过渡。

## 2. Dependencies and Inputs

依赖 PySide6 `QSettings`、属性动画、透明度效果和共享 widgets。输入是用户开关、分区点击、保存/恢复默认操作，以及配置文件现有值。

## 3. Execution and Processing Flow

1. 初始化 QSettings、侧栏、`reveal_slots` 和三个设置分区。
2. 为缺失配置写入默认值，并把开关绑定到当前值。
3. `_row()` 用 `RevealSlot` 包装设置行并登记，同时显式启用 `WA_StyledBackground`，确保不同 Qt 渲染后端下卡片背景仍由主题样式绘制。
4. 切换分区时先给 `QStackedWidget` 添加透明效果，100ms 淡出后切换索引，再用 180ms 淡入；动画结束后移除图形效果，恢复正常子控件合成。
5. 保存时写回所有布尔值并要求 QSettings 同步成功，然后发出 `preferences_saved`。
6. 恢复默认只修改界面，点击保存后才持久化。

## 4. Important Classes, Functions, and Variables

`DEFAULTS` 定义 `run_minimized` 与 `hand_only`。`preferences()` 按固定顺序返回两值，`_save()` 负责持久化和信号。`_animate_section_change()`、`_fade_in_section()` 和 `_finish_section_animation()` 管理分区过渡及动画对象生命周期。

## 5. Call Relationships

`MainWindow` 连接 `preferences_saved` 到 `_apply_preferences()`。

## 6. Notes and Constraints

QSettings 文件路径固定在项目根目录；语言下拉框目前只有界面展示，未改变应用翻译。连续点击分区按钮时会停止旧动画并从完整透明度重新开始，避免多个透明度动画同时修改同一效果。设置卡片必须保留样式背景属性，否则在部分平台的主题合成中会只显示文字和控件。
