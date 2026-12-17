# main.py

v0.2.0 启动时识别 --smoke-test 输出JSON，转入离线运行包检查，不进入公告与正常采集；普通启动不变。可执行入口先调用 multiprocessing.freeze_support，避免冻结程序的多进程初始化递归启动界面。

## 1. File Responsibility

应用启动入口。负责创建 Qt 应用、主窗口和首次使用公告，并根据脚本导入方式选择相对或绝对 Pages 导入路径。

## 2. Dependencies and Inputs

依赖 PySide6 的 `QApplication`、`QTimer`、`QMessageBox`，以及 `Pages.config`、`AnnouncementDialog`、`MainWindow` 和版本常量。输入为命令行 `sys.argv`、`config.json` 公告状态和根目录 `ANNOUNCEMENT.md`。

## 3. Execution and Processing Flow

1. `main()` 创建 `QApplication`，用 widgets.APP_NAME 设置 Qt 应用显示名，调用 `apply_tooltip_theme()` 设置全局浅色工具提示，再创建 `MainWindow` 并显示窗口。
2. 通过 `QTimer.singleShot(0)` 在事件循环启动后读取公告状态。
3. 未读过公告时读取 Markdown、打开模态公告窗口；用户确认后写入已读状态。
4. 配置或公告读取失败时显示错误并关闭窗口。
5. 进入 Qt 事件循环，窗口关闭后退出。

## 4. Important Classes, Functions, and Variables

`_show_announcement()` 负责一次性公告流程和错误回滚；`main()` 负责应用生命周期和工具提示主题初始化。`__package__` 用于兼容 `python src/main.py` 与包方式启动。

## 5. Call Relationships

`src/main.py` 调用 `Pages.main_page.MainWindow` 和 `Pages.announcement_dialog.AnnouncementDialog`；不直接被业务模块调用。

## 6. Notes and Constraints

公告对话框是应用模态的，首次展示前主窗口仍可能短暂可见。配置读写失败会关闭应用，避免在未知状态下继续运行。
