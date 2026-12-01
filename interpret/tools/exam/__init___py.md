# __init__.py

## 1. File Responsibility

本文件把 `tools/exam` 标记为 Python 包，用于放置独立实验和命令行工具。

## 2. Dependencies and Inputs

文件没有导入项、输入参数或运行时配置。

## 3. Execution and Processing Flow

导入 `tools.exam` 包时，Python 执行本文件的模块文档字符串，随后完成包初始化。没有额外函数调用。

## 4. Important Classes, Functions, and Variables

本文件不定义类、函数或变量。

## 5. Call Relationships

包内脚本可由绝对路径直接运行；测试或其他 Python 代码也可以按 `tools.exam` 包路径导入其中的模块。

## 6. Notes and Constraints

实验程序不依赖此文件中的业务逻辑，入口仍是各脚本的 `main()`。
