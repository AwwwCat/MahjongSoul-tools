# config.py

v0.2.0 路径适配：复用 runtime_paths 的项目根，源码模式读取项目目录，冻结程序读取 exe 旁的配置、模型和模板；不依赖当前工作目录或打包内部目录。

## 职责与输入

定义不可变 `ControlSettings`，读取/保存根目录 settings.ini 中 control 分组。依赖 dataclasses、math、QSettings 和 runtime_paths，无独立配置迁移。

## 执行流程

1. `parse_hotkey()` 把功能键或修饰键组合转换成 Win32 修饰位、虚拟键码；拒绝空值、重复修饰和 F12。
2. `ControlSettings.validate()` 检查按键不重复、合法场次/人数、数值有限且在范围内、整数参数类型，以及最小时间不超过最大时间。`friendly_add_computers`（友人房自动补电脑）和 `lobby_no_interval`（大厅取消操作间隔）必须为布尔值，默认均为 False。
3. `load_settings()` 按默认字段类型读取 ini，缺失字段用默认值；损坏数据或读取失败明确报错。
4. `save_settings()` 校验后写回 control 分组，sync 失败报错，保留其他分组。

## 调用与边界

设置页使用相同数据模型，MainWindow 将其交给鼠标控制器和热键管理器。`control/friendly_add_computers` 与 `control/lobby_no_interval` 和其他字段一起保存，旧 ini 缺少两项时保持关闭，不迁移或覆盖其他分组。鼠标开启状态不属于持久化字段，默认关闭。UI 时间为秒、曲率显示百分比但保存为 0～0.8。ROOMS 提供稳定英文标识和中文名称。
