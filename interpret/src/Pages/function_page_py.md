# function_page.py

## 1. File Responsibility

功能页 UI，提供六个目录：基本功能、自动决策、自动役满、牌库计算、危牌提醒和更多功能。基本功能展示四个总开关，前四个功能目录的第一项展示对应的本功能开关；两个开关共享并同步同一状态。自动役满目录在本功能开关下提供各役满的追求率滑动条。更多功能展示统计和扩展入口。

## 2. Dependencies and Inputs

依赖 PySide6 布局、滚动区、滑动条、消息框、信号和共享 widgets，并读取 `Modules.analysis.yakuman` 的役满名称与当前配置。输入是 `CATEGORIES`、`FEATURES` 与 `MORE_ITEMS` 静态定义：功能键、目录索引、标题、描述、图标和颜色。

## 3. Execution and Processing Flow

1. 初始化六个侧边目录和四个功能的共享状态。
2. `_build_pages()` 为每个功能创建基本功能中的总开关和对应目录中的本功能开关，并为更多功能创建统计、扩展入口。
3. 任一开关变化时，`_set_feature_enabled()` 同步另一开关、更新状态并发出 `feature_toggled`；`_apply_feature_lock()` 随即启用或禁用该目录第一项之后的全部选项。
4. 功能关闭时，后续选项卡片被禁用并添加 `locked=true` 深色锁定样式；自动役满滑条本身也直接设为禁用，使滑槽使用灰色样式，小字改为“未开启 · 已锁定”。解除锁定时会重新 polish 卡片内全部子控件，清除标签颜色缓存，确保滑条标题与顶部开关标题颜色一致。开关和滑条不再设置冗余原生 tooltip，避免 Windows 深色提示框覆盖界面。
5. 自动役满目录在本功能开关后创建 13 个役满滑动条，初始值读取 `YakumanConfig`；每行与顶部本功能开关统一为 68-76px 高、26px 图标和 11/6/12/6 边距，并依次显示皇冠图案、170px 文本列、弹性留白、360px 滑槽和百分比。弹性留白把“滑槽 + 百分比”推到卡片右侧并保持各行对齐。`_NoWheelSlider` 忽略滚轮事件，使滚轮继续用于滚动设置内容，只允许拖动或键盘调节。
6. 功能内容放入透明背景的垂直滚动区，避免役满设置行超出窗口；滚动条使用 8px 透明轨道、圆角玫红滑块、悬停加深和无箭头按钮的常见现代样式，横向滚动条隐藏。役满追求率滑动条也使用玫红主题样式。
7. 基本功能使用 110px 高、两列宽大卡片；功能目录和更多功能使用 68-76px 高、单列紧凑长条。
8. `_show_category()` 隐藏旧目录并重新排列当前目录槽位。
9. `select_feature()` 根据主页功能键切换对应目录，返回本功能开关或更多功能操作按钮。

## 4. Important Classes, Functions, and Variables

`_NoWheelSlider` 保留普通 `QSlider` 的拖动和键盘操作，但拒绝滚轮修改数值。`FunctionPage` 持有 `_scroll`、`_feature_enabled`、`_feature_controls`、`_feature_option_slots`、`_master_toggles`、`_local_toggles`、`_more_actions` 和役满滑动条映射。开关与滑条只保留 accessible name，不启用原生 tooltip；其他需要提示的按钮仍使用全局浅色 QToolTip。`_set_feature_enabled()` 使用 `_syncing` 防止两个开关互相递归触发；`_apply_feature_lock()` 统一控制锁定状态、可编辑性和滑条小字。`_make_yakuman_slider()` 创建单个役满设置行，`yakuman_preferences()` 返回当前预览值。`feature_enabled()` 提供当前状态，`feature_toggled` 信号供主窗口或其他模块订阅。

## 5. Call Relationships

`MainWindow` 创建本页，并通过 `_open_feature()` 调用 `select_feature()`。

## 6. Notes and Constraints

未接入功能的按钮只显示说明，不执行真实业务。功能开关和役满追求率当前只在页面生命周期内保存，尚未写回 `settings.ini` 或 `config.json`。基本功能总开关与功能目录第一项始终同步，不能出现互相矛盾的状态。鼠标滚轮经过役满滑动条时只滚动页面，不会误改追求率。功能关闭时后续设置不可编辑，重新开启后才恢复。
