import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

if __package__:
    from .Pages.config import (
        PROJECT_ROOT, announcement_read, set_announcement_read,
    )
    from .Pages.announcement_dialog import AnnouncementDialog
    from .Pages.main_page import MainWindow
    from .Pages.widgets import APP_NAME, VERSION, apply_tooltip_theme
else:
    from Pages.config import (
        PROJECT_ROOT, announcement_read, set_announcement_read,
    )
    from Pages.announcement_dialog import AnnouncementDialog
    from Pages.main_page import MainWindow
    from Pages.widgets import APP_NAME, VERSION, apply_tooltip_theme


def _show_announcement(window):
    try:
        read = announcement_read()
    except (OSError, ValueError) as error:
        QMessageBox.critical(window, "无法读取配置", str(error))
        window.close()
        return
    if read:
        return

    try:
        markdown = (PROJECT_ROOT / "ANNOUNCEMENT.md").read_text(encoding="utf-8")
    except OSError as error:
        QMessageBox.critical(window, "无法读取公告", str(error))
        window.close()
        return

    dialog = AnnouncementDialog(markdown, VERSION, window)
    if dialog.exec() != AnnouncementDialog.DialogCode.Accepted:
        return

    try:
        set_announcement_read(True)
    except (OSError, ValueError) as error:
        QMessageBox.critical(window, "无法保存阅读状态", str(error))
        window.close()


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--smoke-test":
        if __package__:
            from .smoke_test import run
        else:
            from smoke_test import run
        return run(sys.argv[2])
    app = QApplication(sys.argv)
    app.setApplicationDisplayName(APP_NAME)
    apply_tooltip_theme(app)
    window = MainWindow()
    window.show()
    QTimer.singleShot(0, lambda: _show_announcement(window))
    return app.exec()


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    sys.exit(main())
