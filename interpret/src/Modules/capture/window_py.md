# window.py

## 1. File Responsibility

使用 Windows `PrintWindow` 与 GDI API 截取指定窗口客户区，并返回带时间和尺寸信息的 NumPy 图像。

## 2. Dependencies and Inputs

依赖 `ctypes`、Win32 结构、NumPy、时间和 datetime。输入为目标 HWND；仅支持 Windows。

## 3. Execution and Processing Flow

1. 初始化时加载 `user32`/`gdi32` 并声明函数签名。
2. `capture()` 检查窗口存在、可见、非最小化并读取客户区大小。
3. 创建兼容 DC 和位图，调用 `PrintWindow`。
4. 用 `GetDIBits` 读取 BGRA 像素并转换为连续 BGR NumPy 数组。
5. 黑色空画面抛出 `CapturePending`（CaptureError 子类），供正式管线等待切场恢复；窗口无效、不可见、最小化或 API 失败仍抛出 CaptureError。
6. `finally` 中恢复旧位图并释放 DC/位图资源。

## 4. Important Classes, Functions, and Variables

`CapturedFrame` 保存句柄、标题、UTC 时间、耗时和像素。`_BitmapInfo*` 与 `_RgbQuad` 映射 Win32 内存结构。`_configure_apis()` 防止 64 位指针被错误截断。

## 5. Call Relationships

`CapturePipeline` 实例化并反复调用 `WindowCapture.capture()`；采集包入口公开 `CaptureError` 和 `CapturedFrame`。

## 6. Notes and Constraints

窗口最小化或 GPU 独占画面可能导致截图失败。资源释放位于 `finally`，但 Windows API 错误仍需向上抛出。
