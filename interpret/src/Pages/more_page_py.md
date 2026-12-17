# more_page.py

## 1. File Responsibility

更多页 UI，展示居中的应用图标、标题、简介和当前版本，以及使用说明、更新、反馈、许可证和作者入口。

## 2. Dependencies and Inputs

依赖 PySide6 消息框、桌面打开服务、`QPixmap` 及共享 widgets。输入为项目版本、`resources/ui/icon.png`、GitHub URL 和根目录 `LICENSE`。

## 3. Execution and Processing Flow

1. 初始化关于卡片、居中品牌区、操作链接和插画。品牌区依次显示 112px 应用图标、由 widgets.APP_NAME 提供的软件名、简介，以及带信息图标的居中当前版本。
2. 应用图标读取 `resources/ui/icon.png`，文件缺失时使用内置樱花图案；不再显示“界面框架 / PySide6”。
3. 点击按钮调用帮助说明、许可证显示或外部 URL。
4. 许可证文件读取失败时回退到 GitHub LICENSE 页面。
5. 外部 URL 打开失败时显示警告。

## 4. Important Classes, Functions, and Variables

`MorePage._show_help()`、`_show_license()` 和 `_open()` 处理三类动作。品牌区使用垂直布局和居中对齐；版本行使用水平布局，将 20px 信息图标与版本文字作为整体居中。`PROJECT_URL` 是仓库地址常量。

## 5. Call Relationships

`MainWindow` 将本页加入 `PageHost`。

## 6. Notes and Constraints

外部链接依赖系统默认浏览器。读取许可证失败不会崩溃，而是回退在线地址。
