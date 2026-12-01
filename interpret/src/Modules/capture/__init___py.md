# __init__.py

## 1. File Responsibility

采集模块公开入口，集中导出窗口截图、采集管线、结果数据类和采集间隔配置函数。

## 2. Dependencies and Inputs

从 `.config`、`.pipeline`、`.window` 导入公开对象，不直接接收运行时参数。

## 3. Execution and Processing Flow

导入采集包时执行三个相对导入并建立 `__all__`；上层可根据公开列表导入采集能力。

## 4. Important Classes, Functions, and Variables

公开 `CapturePipeline`、`PipelineUpdate`、`WindowCapture`、`CapturedFrame`、`CaptureError` 和 `capture_interval_ms`。

## 5. Call Relationships

`Pages.main_page` 通过本文件使用采集管线；`pipeline.py` 内部调用视觉、分析和控制模块。

## 6. Notes and Constraints

导入本文件会间接导入 PySide6 和 Windows 截图代码，因此非 GUI 工具应只导入具体子模块。
