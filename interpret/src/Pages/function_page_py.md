# function_page.py

v0.2.0 新增 strategy_changed(object)。役满滑条成功写入 settings.ini 后发出完整不可变配置快照，让正在采集的正式管线更新；保存失败仍显示错误，不发出成功更新。已有 feature_toggled 继续管理鼠标决策开关。

## 1. File Responsibility

功能页 UI，提供六个目录：基本功能、自动决策、自动役满、牌库计算、危牌提醒和更多功能。基本功能展示四个总开关，前四个功能目录的第一项展示对应的本功能开关；两个开关共享并同步同一状态。自动役满目录在本功能开关下提供各役满的追求率滑动条。更多功能展示统计和扩展入口。

## 2. Dependencies and Inputs

依赖 PySide6 布局、滚动区、滑动条、消息框、信号、QSettings 和共享 widgets，按脚本/包入口选择对应的 analysis.yakuman 导入路径，读取役满名称和配置。输入为 CATEGORIES、FEATURES、MORE_ITEMS 的静态定义，以及软件根目录 settings.ini；测试可通过 settings_path 注入临时路径。

## 3. Execution and Processing Flow

1. 初始化六个侧边目录和四个功能的共享状态。
2. `_build_pages()` 为每个功能创建基本功能中的总开关和对应目录中的本功能开关，并为更多功能创建统计、扩展入口。
3. `_restore_preferences()` 在控件创建后加载四个功能开关和全部役满追求率；仅补写缺少的键，恢复时阻断开关信号，避免误触发业务或重复保存。非法开关回退关闭，非法追求率回退 JSON 默认值，页面显示错误。随后连接滑条自动保存信号。任一开关变化时，`_set_feature_enabled()` 同步另一开关、更新状态、立即写入 ini 并发出 `feature_toggled`；`_apply_feature_lock()` 随即启用或禁用该目录第一项之后的全部选项。
4. 功能关闭时，后续选项卡片被禁用并添加 `locked=true` 深色锁定样式；自动役满滑条本身也直接设为禁用，使滑槽使用灰色样式，小字改为“未开启 · 已锁定”。解除锁定时会重新 polish 卡片内全部子控件，清除标签颜色缓存，确保滑条标题与顶部开关标题颜色一致。开关和滑条不再设置冗余原生 tooltip，避免 Windows 深色提示框覆盖界面。
5. 自动役满目录创建 13 个滑动条，初值读取 YakumanConfig；每行保持 68-76px 高、26px 图标、170px 文本列与右侧百分比。滑条首选/最大宽 360px、最小 160px，窄窗口可收缩。弹性留白使右侧组对齐。_NoWheelSlider 忽略滚轮，保留拖动与键盘调整。
6. 透明滚动区固定保留 8px 竖向滚动条槽，切换长短页面时可用宽度不跳变。没有滚动范围时禁用滚动条并隐藏滑块，轨道保持透明。网格边距为左/上 2px、右 14px、下 4px，卡片与滚动条分开，保留完整圆角边框。横向滚动条隐藏。
7. 基本功能保持两列 110px 卡片，说明文字允许换行并忽略其横向最小尺寸，防止长说明把网格撑出可视区。其他目录保持单列紧凑卡片。
8. `_show_category()` 隐藏旧目录并重新排列当前目录槽位。
9. `select_feature()` 根据主页功能键切换对应目录，返回本功能开关或更多功能操作按钮。

## 4. Important Classes, Functions, and Variables

`_NoWheelSlider` 保留普通 `QSlider` 的拖动和键盘操作，但拒绝滚轮修改数值。`FunctionPage` 持有 `_scroll`、`_feature_enabled`、`_feature_controls`、`_feature_option_slots`、`_master_toggles`、`_local_toggles`、`_more_actions` 和役满滑动条映射。开关与滑条只保留 accessible name，不启用原生 tooltip；其他需要提示的按钮仍使用全局浅色 QToolTip。`_set_feature_enabled()` 使用 `_syncing` 防止两个开关互相递归触发；`_apply_feature_lock()` 统一控制锁定状态、可编辑性和滑条小字。`_make_yakuman_slider()` 创建单个役满设置行，`yakuman_preferences()` 返回当前预览值。`feature_enabled()` 提供当前状态，`feature_toggled` 信号供主窗口或其他模块订阅。

## 5. Call Relationships

`MainWindow` 创建本页，并通过 `_open_feature()` 调用 `select_feature()`。开始采集时调用 `yakuman_config()`，将已恢复或编辑的追求率与 JSON 中的其他分析参数合并为不可变配置快照，供分析线程使用。

## 6. Notes and Constraints

未接入功能的按钮只显示说明，不执行真实业务。功能开关写入 settings.ini 的 `functions/enabled/<功能键>`，追求率写入 `functions/yakuman/<目标ID>`，每次修改立即 sync，无须在设置页点保存。默认开关全部关闭，追求率优先读取 ini，缺少时采用 config.json 的 analysis.yakuman 默认值。追求率必须为 0-100 的整数；无效值回退并提示，写入失败也在页内提示，不静默宣称保存成功。与设置页只更新各自键，不清除其他分组。基本功能总开关与功能目录第一项始终同步，不能出现互相矛盾的状态。鼠标滚轮经过役满滑动条时只滚动页面，不会误改追求率。功能关闭时后续设置不可编辑，数值仍保留。已运行的分析线程使用启动时快照，追求率修改后下次启动采集生效。恢复功能开关不会自动启用鼠标控制。
