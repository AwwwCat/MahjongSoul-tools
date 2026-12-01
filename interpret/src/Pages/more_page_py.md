# more_page.py

## 1. File Responsibility

更多页 UI，展示版本、技术框架、使用说明、更新、反馈、许可证和作者入口。

## 2. Dependencies and Inputs

依赖 PySide6 消息框、桌面打开服务及共享 widgets。输入为项目版本、GitHub URL 和根目录 `LICENSE`。

## 3. Execution and Processing Flow

1. 初始化关于卡片、操作链接和插画。
2. 点击按钮调用帮助说明、许可证显示或外部 URL。
3. 许可证文件读取失败时回退到 GitHub LICENSE 页面。
4. 外部 URL 打开失败时显示警告。

## 4. Important Classes, Functions, and Variables

`MorePage._show_help()`、`_show_license()` 和 `_open()` 处理三类动作。`PROJECT_URL` 是仓库地址常量。

## 5. Call Relationships

`MainWindow` 将本页加入 `PageHost`。

## 6. Notes and Constraints

外部链接依赖系统默认浏览器。读取许可证失败不会崩溃，而是回退在线地址。
