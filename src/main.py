import sys

from PySide6.QtWidgets import QApplication

if __package__:
    from .Pages.main_page import MainWindow
else:
    from Pages.main_page import MainWindow


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
