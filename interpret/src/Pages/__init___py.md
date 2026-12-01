# __init__.py

## 1. File Responsibility

`Pages` 包初始化文件，标记 PySide6 界面模块命名空间。

## 2. Dependencies and Inputs

无导入或输入。

## 3. Execution and Processing Flow

导入包时执行空初始化，再由主入口或页面模块导入具体窗口。

## 4. Important Classes, Functions, and Variables

无公开对象。

## 5. Call Relationships

`src/main.py` 和各页面通过 `Pages.*` 路径导入。

## 6. Notes and Constraints

保持空文件可避免提前触发所有 GUI 页面构建。
