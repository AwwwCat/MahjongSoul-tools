# config.py

v0.2.0 路径适配：复用 runtime_paths 的项目根，源码模式读取项目目录，冻结程序读取 exe 旁的配置、模型和模板；不依赖当前工作目录或打包内部目录。

## 1. 职责

为 GUI 和主入口读取软件名称、版本、公告状态，并单独保存用户选中的游戏窗口名。

## 2. 依赖与输入

使用标准库 json、os、pathlib、tempfile、logging 和 Qt 的 QSettings。软件信息和公告读取根目录 config.json。窗口名保存在同目录 settings.ini 的 [window] 分组，键为 title。

## 3. 执行流程

1. `load_config()` 读取 JSON；文件不存在返回空字典，格式错误抛出 `ValueError`。
2. app_name 从 application.name 读取显示名，去除首尾空格，缺少、空白或类型错误时使用“雀魂小工具箱”。app_version 和 announcement_read 分别读取 application.version 和 announcement.read。
3. `set_announcement_read()` 调用 _write_config 更新公告状态，保留其他字段。缺少的分组会自动创建，类型错误时拒绝写入。
4. `_write_config()` 按两空格缩进序列化为 UTF-8 标准 JSON，写入配置同目录的唯一临时文件，关闭后通过 `os.replace()` 原子替换。写入失败时清理临时文件。

5. window_title 优先读取 settings.ini 中的 window/title。键缺失时尝试沿用旧 JSON 的 window.title，缺少有效值时用“雀魂麻將”。首次写入失败会记录警告，仍返回本次可用的名称。旧 JSON 保持原样。
6. 手动选择调用 set_window_title，拒绝空白或非字符串，保留实际标题中的空格。通过 QSettings 保存并同步，写入失败抛出 OSError。

## 4. 关键变量

`PROJECT_ROOT`/`CONFIG_PATH` 定位配置；`application.version` 缺失或无效时回退到 `DEFAULT_VERSION`（0.2.0）。写入函数避免半截 JSON。

## 5. 调用关系

`src/main.py`、`window_picker.py` 和公告流程调用本模块。

## 6. 边界与异常

配置使用标准 JSON，不接受注释。字符串内的双斜杠和引号按 JSON 处理。解析失败时拒绝覆盖文件，调用方应处理 `OSError` 和 `ValueError`。
