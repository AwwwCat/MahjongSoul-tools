# config.py

v0.2.0 路径适配：复用 runtime_paths 的项目根，源码模式读取项目目录，冻结程序读取 exe 旁的配置、模型和模板；不依赖当前工作目录或打包内部目录。

## 1. File Responsibility

读取根目录 `config.json` 的 `capture.interval_ms`，为采集线程提供安全的时间间隔。

## 2. Dependencies and Inputs

依赖 JSON 标准库和项目根路径；输入字段必须是非布尔整数且不小于 20 毫秒。

## 3. Execution and Processing Flow

1. 尝试读取并解析 JSON。
2. 文件错误、解析错误或字段无效时返回默认 200 毫秒。
3. 字段合法时返回配置间隔。

## 4. Important Classes, Functions, and Variables

`DEFAULT_INTERVAL_MS` 提供回退值；`capture_interval_ms()` 是唯一公开函数。

## 5. Call Relationships

`Pages.main_page` 在创建 `CapturePipeline` 前调用本函数。

## 6. Notes and Constraints

本函数对配置错误采取回退而不抛出，避免采集线程因单个数值错误无法启动。

使用标准库 json 解析 UTF-8 配置。文件缺失、编码或语法错误、截图间隔无效时均使用默认的 200 毫秒。
