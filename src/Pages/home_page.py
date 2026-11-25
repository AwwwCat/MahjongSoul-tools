from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox,
    QSizePolicy, QVBoxLayout, QWidget,
)

from .window_picker import (
    configured_window_title, find_window, is_window_open, save_window_title, visible_windows,
)
from .widgets import RevealSlot, VERSION, button, frame, heading, icon_label, label, layout_for


FEATURES = (
    ("decision", "自动决策", "智能推荐\n最佳出牌方案", "spark", "pink"),
    ("riichi", "自动追役满", "一键追求\n役满机会", "crown", "violet"),
    ("discards", "手摸切统计", "记录手牌数据\n分析切牌效率", "bars", "peach"),
    ("warning", "危牌提醒", "实时提示\n危险牌张", "shield", "lilac"),
)


class HomePage(QWidget):
    feature_requested = Signal(str)

    def __init__(self):
        super().__init__()
        self.reveal_slots = []
        self._selected_window = None
        self._window_title = configured_window_title()
        self._window_timer = QTimer(self)
        self._window_timer.timeout.connect(self._update_window_status)
        self._window_timer.start(3000)
        layout = layout_for(self, QHBoxLayout, spacing=14)

        artwork_space = QWidget()
        artwork_space.setMinimumWidth(295)
        artwork_space.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        layout.addWidget(artwork_space, 4)

        right = QWidget()
        column = layout_for(right, QVBoxLayout, spacing=12)
        panel = frame("panel")
        content = layout_for(panel, QVBoxLayout, (18, 20, 18, 18), 17)
        welcome = QWidget()
        welcome_row = layout_for(welcome, QHBoxLayout, spacing=12)
        welcome_row.addWidget(icon_label("sakura", "#ec7697", 40), 0, Qt.AlignmentFlag.AlignVCenter)
        welcome_row.addWidget(heading("欢迎使用雀魂小工具箱！", "愿今天的对局也能顺利～"), 1)
        content.addWidget(welcome)

        cards = QWidget()
        row = layout_for(cards, QHBoxLayout, spacing=9)
        for key, title, detail, symbol, tone in FEATURES:
            tile = button("")
            tile.setProperty("tone", tone)
            tile.setAccessibleName(title)
            tile.setToolTip(title)
            tile.setMinimumSize(130, 200)
            tile.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            tile.clicked.connect(lambda checked=False, feature=key: self.feature_requested.emit(feature))

            tile_layout = layout_for(tile, QVBoxLayout, (4, 14, 4, 14), 10)
            tile_layout.addStretch()
            graphic = icon_label(symbol, "#ffffff", 38)
            graphic.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            tile_layout.addWidget(graphic, 0, Qt.AlignmentFlag.AlignHCenter)
            for text, size, weight in ((title, 17, 700), (detail, 13, 500)):
                caption = QLabel(text)
                caption.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
                caption.setStyleSheet(f"color: #ffffff; font-size: {size}px; font-weight: {weight};")
                tile_layout.addWidget(caption)
            arrow = icon_label("arrow", "#ffffff", 17)
            arrow.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            tile_layout.addWidget(arrow, 0, Qt.AlignmentFlag.AlignHCenter)
            tile_layout.addStretch()
            slot = RevealSlot(tile)
            self.reveal_slots.append(slot)
            row.addWidget(slot, 1)
        content.addWidget(cards, 1)
        column.addWidget(panel, 1)
        column.addWidget(self._status_bar())
        layout.addWidget(right, 7)
        QTimer.singleShot(0, self._update_window_status)

    def _status_bar(self):
        container = QWidget()
        layout = layout_for(container, QHBoxLayout, (125, 0, 0, 0))
        panel = frame("card")
        panel.setFixedHeight(57)
        row = layout_for(panel, QHBoxLayout, (15, 0, 15, 0), 11)
        self._status_dot = QWidget()
        self._status_dot.setFixedSize(11, 11)
        row.addWidget(self._status_dot, 0, Qt.AlignmentFlag.AlignVCenter)
        self._status_label = label("雀魂未运行", "statusValue")
        row.addWidget(self._status_label)
        row.addWidget(label(f"v{VERSION}", "muted"))
        row.addStretch()
        self._window_button = button("选择窗口", "grid")
        self._window_button.clicked.connect(self._choose_window)
        row.addWidget(self._window_button)
        row.addWidget(icon_label("sakura", "#eb7694", 26))
        self._set_window_status(False)
        layout.addWidget(panel, 1)
        return container

    def _choose_window(self):
        try:
            excluded_handles = {int(self.window().winId())}
            windows = visible_windows(excluded_handles)
        except OSError as error:
            QMessageBox.warning(self, "无法选择窗口", str(error))
            return

        if not windows:
            QMessageBox.information(self, "选择窗口", "当前没有可选择的桌面窗口。")
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("选择雀魂窗口")
        dialog.setMinimumSize(430, 350)
        layout = layout_for(dialog, QVBoxLayout, (14, 14, 14, 12), 10)
        windows_list = QListWidget()
        windows_list.setAccessibleName("可选窗口")
        for handle, title in windows:
            item = QListWidgetItem(title)
            item.setData(Qt.ItemDataRole.UserRole, (handle, title))
            windows_list.addItem(item)
        windows_list.setCurrentRow(0)
        windows_list.itemDoubleClicked.connect(dialog.accept)
        layout.addWidget(windows_list, 1)

        controls = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        controls.button(QDialogButtonBox.StandardButton.Ok).setText("选择")
        controls.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        controls.accepted.connect(dialog.accept)
        controls.rejected.connect(dialog.reject)
        layout.addWidget(controls)
        if dialog.exec() != QDialog.DialogCode.Accepted or windows_list.currentItem() is None:
            return

        handle, title = windows_list.currentItem().data(Qt.ItemDataRole.UserRole)
        try:
            save_window_title(title)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "无法保存窗口设置", str(error))
            return

        self._window_title = title
        self._selected_window = (handle, title)
        self._window_button.setText("重新选择")
        self._window_button.setToolTip(title)
        self._update_window_status()

    def _update_window_status(self):
        try:
            excluded_handles = {int(self.window().winId())}
            if self._selected_window is not None and is_window_open(*self._selected_window):
                self._set_window_status(True)
                return

            self._selected_window = find_window(self._window_title, excluded_handles)
        except OSError:
            self._selected_window = None

        if self._selected_window is None:
            self._window_button.setText("选择窗口")
            self._window_button.setToolTip("")
            self._set_window_status(False)
            return

        self._window_button.setText("重新选择")
        self._window_button.setToolTip(self._selected_window[1])
        self._set_window_status(True)

    def _set_window_status(self, available):
        status = "雀魂运行中" if available else "雀魂未运行"
        color = "#78a981" if available else "#cb8490"
        self._status_label.setText(status)
        self._status_dot.setStyleSheet(f"background: {color}; border-radius: 5px;")
