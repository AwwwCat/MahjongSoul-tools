from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QCloseEvent, QKeyEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QTextBrowser,
    QVBoxLayout,
)

from .widgets import APP_NAME


class AnnouncementDialog(QDialog):
    def __init__(self, markdown, version, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"首次使用说明 · v{version}")
        self.setMinimumSize(620, 560)
        self.resize(760, 680)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        title = QLabel(f"欢迎使用{APP_NAME}  v{version}")
        title.setStyleSheet("font-size: 20px; font-weight: 700;")
        layout.addWidget(title)

        self._document = QTextBrowser()
        self._document.setOpenExternalLinks(True)
        self._document.setMarkdown(markdown)
        scrollbar = self._document.verticalScrollBar()
        scrollbar.valueChanged.connect(self._update_read_state)
        scrollbar.rangeChanged.connect(self._update_read_state)
        layout.addWidget(self._document, 1)

        self._read_check = QCheckBox("我已完整阅读以上内容")
        self._read_check.setEnabled(False)
        self._read_check.toggled.connect(self._update_accept_state)
        layout.addWidget(self._read_check)

        self._buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        self._buttons.button(QDialogButtonBox.StandardButton.Ok).setText("确认并继续")
        self._buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        self._buttons.accepted.connect(self.accept)
        layout.addWidget(self._buttons)
        QTimer.singleShot(0, self._update_read_state)

    def _update_read_state(self, _value=None):
        scrollbar = self._document.verticalScrollBar()
        fully_scrolled = scrollbar.value() >= scrollbar.maximum()
        self._read_check.setEnabled(fully_scrolled)
        if not fully_scrolled:
            self._read_check.setChecked(False)
        self._update_accept_state()

    def _update_accept_state(self, _checked=False):
        self._buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(
            self._read_check.isEnabled() and self._read_check.isChecked()
        )

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key.Key_Escape:
            event.ignore()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event: QCloseEvent):
        event.ignore()
