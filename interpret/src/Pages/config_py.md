# config.py

v0.2.0 路径适配：复用 runtime_paths 的项目根，源码模式读取项目目录，冻结程序读取 exe 旁的配置、模型和模板；不依赖当前工作目录或打包内部目录。

## 1. File Responsibility

为 GUI 和主入口读取根目录 `config.json`，并提供版本、公告状态和窗口标题的读取/原子写入函数。

## 2. Dependencies and Inputs

依赖 JSON、OS 替换和 Path。输入为 `application.version`、`announcement.read` 和 `window.title`。

## 3. Execution and Processing Flow

1. `load_config()` 读取 JSON；文件不存在返回空字典，格式错误抛出 `ValueError`。
2. 各访问函数读取并校验对应子对象，缺失时使用默认值。
3. `set_announcement_read()` 和 `set_window_title()` 修改字典。
4. `_write_config()` 先写临时文件，再 `os.replace()` 原子替换；失败时清理临时文件。

## 4. Important Classes, Functions, and Variables

`PROJECT_ROOT`/`CONFIG_PATH` 定位配置；`DEFAULT_VERSION` 是 `0.1.001` 版本回退，与 `config.json` 的当前版本和三位补丁号格式保持一致。写入函数避免半截 JSON。

## 5. Call Relationships

`src/main.py`、`window_picker.py` 和公告流程调用本模块。

## 6. Notes and Constraints

写入会保留其他 JSON 节点但会重新格式化文件。调用方应处理 `OSError`/`ValueError`。
