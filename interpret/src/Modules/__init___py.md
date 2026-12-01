# __init__.py

## 1. File Responsibility

`src/Modules` 包初始化文件，标记采集、视觉、分析与控制模块的共同命名空间。

## 2. Dependencies and Inputs

文件没有导入、函数或配置输入。

## 3. Execution and Processing Flow

Python 导入 `Modules` 包时执行空模块初始化，然后允许导入各子模块。

## 4. Important Classes, Functions, and Variables

无公开类、函数或变量。

## 5. Call Relationships

业务入口通过 `Modules.capture`、`Modules.vision`、`Modules.analysis` 和 `Modules.control` 使用子包。

## 6. Notes and Constraints

保持为空可避免导入 `Modules` 时提前加载 GUI、OpenCV或模型依赖。
