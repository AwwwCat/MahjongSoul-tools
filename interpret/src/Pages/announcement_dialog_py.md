# announcement_dialog.py

## 1. File Responsibility

首次使用公告模态窗口，要求用户滚动到末尾并勾选已阅读后才能继续。

## 2. Dependencies and Inputs

依赖 PySide6 对话框、文本框和事件类型。输入为 Markdown 文本、版本号和父窗口。

## 3. Execution and Processing Flow

1. 初始化模态窗口，欢迎标题使用 widgets.APP_NAME 和传入的版本号，Markdown 浏览器显示公告正文。
2. 监听滚动条值和范围，判断是否到达底部。
3. 到达底部后启用阅读确认框，勾选后启用确认按钮。
4. Escape 和关闭事件被忽略，用户只能通过确认按钮退出。
5. 主入口确认后保存已读状态。

## 4. Important Classes, Functions, and Variables

`_update_read_state()` 控制阅读条件；`_update_accept_state()` 控制按钮；`keyPressEvent()`/`closeEvent()` 防止绕过确认。

## 5. Call Relationships

`src/main.py` 创建并执行该对话框。

## 6. Notes and Constraints

窗口依赖内容可滚动；若内容未产生滚动条，初始检查会允许确认。窗口尺寸是最小可用布局而非固定分辨率。
