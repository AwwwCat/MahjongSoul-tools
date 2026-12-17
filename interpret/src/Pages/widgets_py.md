# widgets.py

## 1. File Responsibility

提供全应用共享的主题常量、基础控件工厂、自绘图标、开关、下拉框、揭示动画槽和插画控件。

## 2. Dependencies and Inputs

依赖 PySide6 绘图控件、OpenCV 和 Pages.config。加载模块时通过 app_name 和 app_version 读取 APP_NAME 与 VERSION，供各页面和启动入口共用。修改配置后重启生效。其他输入包括文本、角色样式、图标名称、颜色、尺寸和资源路径。

## 3. Execution and Processing Flow

1. 定义主题色、资源目录和绘制辅助函数。
2. `label()`、`frame()`、`button()`、`heading()`、`sidebar()` 创建统一控件。`role="card"` 的容器显式启用样式背景并自带浅色填充、圆角和边框，避免只依赖父窗口主题时出现透明卡片；动态属性 `locked=true` 会切换为深色锁定背景并降低文字颜色。
3. `icon()` 用 QPainter 路径绘制内置图标。
4. `PanelFrame` 绘制玻璃面板；`Toggle` 自绘开关；`LanguageComboBox` 动画绘制箭头。
5. `RevealSlot` 通过 offset 属性驱动内容滑入；`Artwork` 跟随目标区域显示插画。

## 4. Important Classes, Functions, and Variables

`THEME`、`TOOLTIP_THEME`、`ART_DIR`、`PROJECT_ROOT`、`VERSION` 是共享常量。`TOOLTIP_THEME` 同时合并进 `THEME`，避免主窗口局部样式覆盖工具提示规则。`apply_tooltip_theme()` 设置应用级 QSS 和 `QToolTip` 调色板，防止 Windows 系统深色工具提示显示成纯黑小框。`Toggle` 保留可访问名称但不再使用冗余 tooltip。`sakura()`、`waves()`、`icon()` 是自绘基础；`Artwork.follow_area()` 管理插画布局和事件过滤。

## 5. Call Relationships

所有 Pages 模块使用这些控件；`MainWindow` 使用主题、图标和绘制辅助函数。

## 6. Notes and Constraints

控件使用 Qt 属性动画，必须保持主线程运行。资源缺失时应使用内置绘制或空图回退，不能阻塞界面初始化。工具提示是独立顶层窗口，不能只依赖 MainWindow 的局部样式表。
