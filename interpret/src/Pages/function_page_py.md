# function_page.py

v0.2.0 新增 strategy_changed(object)。役满滑条成功写入 settings.ini 后发出完整不可变配置快照，让正在采集的正式管线更新；保存失败仍显示错误，不发出成功更新。已有 feature_toggled 继续管理鼠标决策开关。

## 1. 文件职责

功能页 UI，提供五个目录：自动决策、自动役满、牌库计算、危牌提醒和更多功能。v0.2.008 将基本功能的四个总开关移到主页并移除空目录；各功能目录仍保留本功能开关，自动役满目录提供各役满追求率滑条。负责功能配置持久化与启用状态管理，通过信号让主页同步显示。更多功能展示统计和扩展入口。

## 2. 依赖与输入

依赖 PySide6 布局、滚动区、滑动条、消息框、信号、QSettings 和共享 widgets，按脚本/包入口选择对应的 analysis.yakuman 导入路径，读取役满名称和配置。输入为 CATEGORIES、FEATURES、MORE_ITEMS 的静态定义，以及软件根目录 settings.ini；测试可通过 settings_path 注入临时路径。

## 3. 执行流程

1. 初始化五个侧边目录和四个功能的共享状态。FEATURES、MORE_ITEMS 的目录编号与 CATEGORIES 对应，FEATURES 同时由主窗口注入主页，避免两套不同的功能列表。
2. `_build_pages()` 为每个功能创建对应目录的本功能开关，并为更多功能创建统计、扩展入口。
3. `_restore_preferences()` 在控件创建后加载四个功能开关和全部役满追求率；仅补写缺少的键，恢复时阻断开关信号，避免误触发业务或重复保存。非法开关回退关闭，非法追求率回退 JSON 默认值，页面显示错误。随后连接滑条自动保存信号。主页或本页开关变化统一调用公开 `set_feature_enabled()`，校验功能键、同步本页控件、更新锁定、写入 ini 并发出 `feature_toggled`；相同状态直接返回，_syncing 防止重入。主窗口订阅信号同步主页并更新业务配置。
4. 功能关闭时，后续选项卡片被禁用并添加 `locked=true` 深色锁定样式；自动役满滑条本身也直接设为禁用，使滑槽使用灰色样式，小字改为“未开启 · 已锁定”。解除锁定时会重新 polish 卡片内全部子控件，清除标签颜色缓存，确保滑条标题与顶部开关标题颜色一致。开关和滑条不再设置冗余原生 tooltip，避免 Windows 深色提示框覆盖界面。
5. 自动役满目录创建 13 个滑动条，初值读取 YakumanConfig；每行保持 68-76px 高、26px 图标、170px 文本列与右侧百分比。滑条首选/最大宽 360px、最小 160px，窄窗口可收缩。弹性留白使右侧组对齐。_NoWheelSlider 忽略滚轮，保留拖动与键盘调整。
6. 透明滚动区固定保留 8px 竖向滚动条槽，切换长短页面时可用宽度不跳变。没有滚动范围时禁用滚动条并隐藏滑块，轨道保持透明。网格边距为左/上 2px、右 14px、下 4px，卡片与滚动条分开，保留完整圆角边框。横向滚动条隐藏。
7. 全部目录保持单列紧凑卡片，删除仅旧基本功能使用的 wide 布局分支。说明文字可换行并忽略横向最小尺寸，防止撑出可视区。
8. `_show_category()` 隐藏旧目录并重新排列当前目录槽位。
9. `select_feature()` 根据主页功能键切换对应目录，返回本功能开关或更多功能操作按钮。

## 4. 重要类、函数与变量

`_NoWheelSlider` 保留普通 QSlider 的拖动和键盘操作，但拒绝滚轮修改数值。FunctionPage 持有 _scroll、_feature_enabled、_feature_controls、_feature_option_slots、_local_toggles、_more_actions 和役满滑条映射；总开关控件已归主页。set_feature_enabled 是跨页修改状态的公开入口；feature_enabled 提供当前状态，feature_toggled 供主窗口订阅。_apply_feature_lock 统一控制锁定、可编辑性和滑条小字。_make_yakuman_slider 创建设置行，yakuman_preferences 返回预览值。开关与滑条保留 accessible name，不启用冗余 tooltip，齿轮等按钮沿用全局浅色提示。

## 5. 调用关系

`MainWindow` 创建本页，并通过 `_open_feature()` 调用 `select_feature()`。开始采集时调用 `yakuman_config()`，将已恢复或编辑的追求率与 JSON 中的其他分析参数合并为不可变配置快照，供分析线程使用。

## 6. 约束与边界

未接入功能的按钮只显示说明，不执行真实业务。功能开关仍写入 settings.ini 的 functions/enabled/<功能键>，追求率写入 functions/yakuman/<目标ID>，每次修改立即 sync，无须在设置页点保存，不迁移或清空原配置。默认开关全部关闭，追求率优先读取 ini，缺少时使用 JSON 默认值。无效值回退并提示，写入失败在功能页显示错误。与设置页只更新各自键，不清除其他分组。主页总开关与本页开关通过主窗口双向同步，导航不改变开关。滚轮只滚动页面；功能关闭锁定后续设置但保留数值。运行中保存的追求率发出新不可变配置，供管线下一帧更新分析器。恢复或切换功能开关不会自动开启鼠标控制。
