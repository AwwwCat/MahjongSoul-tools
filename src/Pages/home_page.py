from PySide6.QtCore import QSize, QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QListWidget, QListWidgetItem, QMessageBox, QToolButton,
    QSizePolicy, QVBoxLayout, QWidget,
)

from .window_picker import (
    configured_window_title, find_window, is_window_open, save_window_title, visible_windows,
)
from .widgets import APP_NAME, Artwork, RevealSlot, Toggle, button, frame, heading, icon, icon_label, label, layout_for


class HomePage(QWidget):
    feature_requested = Signal(str)
    feature_toggled = Signal(str, bool)
    window_target_changed = Signal(object)
    capture_requested = Signal(bool)

    def __init__(self, features):
        super().__init__()
        self.reveal_slots = []
        self._feature_toggles = {}
        self._feature_settings_buttons = {}
        self._selected_window = None
        self._published_window_target = None
        self._capture_running = False
        self._artwork_enabled = True
        self._artwork_page_active = True
        self._artwork = None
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
        welcome_row.addWidget(heading(f"欢迎使用{APP_NAME}！", "愿今天的对局也能顺利～"), 1)
        content.addWidget(welcome)

        cards = QWidget()
        cards.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        stack = layout_for(cards, QVBoxLayout, spacing=10)
        for key, category, title, detail, symbol, color in features:
            slot = self._feature_card(key, title, detail, symbol, color)
            self.reveal_slots.append(slot)
            stack.addWidget(slot)
        content.addWidget(cards)
        content.addStretch()
        column.addWidget(panel, 1)
        column.addWidget(self._status_bar())
        layout.addWidget(right, 7)
        QTimer.singleShot(0, self._update_window_status)

    def _feature_card(self, key, title, detail, symbol, color):
        card = frame("card")
        card.setFixedHeight(76)
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        row = layout_for(card, QHBoxLayout, (14, 10, 14, 10), 10)
        row.addWidget(icon_label(symbol, color, 26))
        text = QVBoxLayout()
        text.setSpacing(3)
        title_row = QHBoxLayout()
        title_row.setSpacing(6)
        title_row.addWidget(label(title, "cardTitle"))
        settings = QToolButton()
        settings.setIcon(icon("settings"))
        settings.setIconSize(QSize(18, 18))
        settings.setFixedSize(24, 24)
        settings.setAutoRaise(True)
        settings.setCursor(Qt.CursorShape.PointingHandCursor)
        settings.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        settings.setStyleSheet(
            "QToolButton, QToolButton:hover, QToolButton:pressed, QToolButton:focus { "
            "border: none; background: transparent; padding: 0; }"
        )
        settings.setAccessibleName(f"打开{title}设置")
        settings.setToolTip(f"打开{title}设置")
        settings.clicked.connect(lambda checked=False: self.feature_requested.emit(key))
        self._feature_settings_buttons[key] = settings
        title_row.addWidget(settings)
        title_row.addStretch()
        text.addLayout(title_row)
        description = label(detail, "muted")
        description.setWordWrap(True)
        description.setMinimumWidth(0)
        description.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        text.addWidget(description)
        row.addLayout(text, 1)
        toggle = Toggle(f"{title}总开关")
        toggle.toggled.connect(lambda enabled: self.feature_toggled.emit(key, enabled))
        self._feature_toggles[key] = toggle
        row.addWidget(toggle)
        return RevealSlot(card)

    def set_feature_enabled(self, key, enabled):
        toggle = self._feature_toggles[key]
        blocked = toggle.blockSignals(True)
        try:
            toggle.setChecked(bool(enabled))
        finally:
            toggle.blockSignals(blocked)

    def attach_artwork_layer(self, parent):
        self._artwork = Artwork(
            "ichihime.gif", None, "homepage_ichihime.png",
            zoom=1.55, align_top=True, align_left=True, fit_width_ratio=0.44,
            offset_x=-160, offset_y=140,
        )
        self._artwork.setParent(parent)
        self._artwork.setAccessibleName("一姬立绘")
        self.resize_artwork_layer(parent.size())
        self._update_artwork_visibility()

    def resize_artwork_layer(self, size):
        if self._artwork is not None:
            self._artwork.setGeometry(0, 0, size.width(), size.height())

    def set_artwork_enabled(self, enabled):
        self._artwork_enabled = bool(enabled)
        self._update_artwork_visibility()

    def set_page_active(self, page_index):
        self._artwork_page_active = page_index == 0
        self._update_artwork_visibility()

    def _update_artwork_visibility(self):
        if self._artwork is not None:
            self._artwork.setVisible(self._artwork_enabled and self._artwork_page_active)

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
        row.addStretch()
        self._window_button = button("选择窗口", "grid")
        self._window_button.clicked.connect(self._choose_window)
        row.addWidget(self._window_button)
        self._capture_button = button("启动工具", "spark", "primary", "#ffffff")
        self._capture_button.setEnabled(False)
        self._capture_button.setToolTip("检测到雀魂窗口后可启动")
        self._capture_button.clicked.connect(self._toggle_capture)
        row.addWidget(self._capture_button)
        row.addWidget(icon_label("sakura", "#eb7694", 26))
        self._set_window_status(False)
        layout.addWidget(panel, 1)
        return container

    def _choose_window(self):
        try:
            excluded_handles = {int(self.window().winId())}
            windows = [
                (handle, title)
                for handle, title in visible_windows(excluded_handles)
                if self._window_title.casefold() in title.casefold()
            ]
        except OSError as error:
            QMessageBox.warning(self, "无法选择窗口", str(error))
            return

        if not windows:
            QMessageBox.information(self, "选择窗口", "当前没有检测到雀魂窗口。")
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
        self._update_window_status()

    def _update_window_status(self):
        try:
            excluded_handles = {int(self.window().winId())}
            if self._selected_window is None or not is_window_open(*self._selected_window):
                self._selected_window = find_window(self._window_title, excluded_handles)
        except OSError:
            self._selected_window = None

        if self._selected_window is None:
            self._window_button.setText("选择窗口")
            self._window_button.setToolTip("")
            self._set_window_status(False)
        else:
            self._window_button.setText("重新选择")
            self._window_button.setToolTip(self._selected_window[1])
            self._set_window_status(True, self._selected_window[1])

        self._capture_button.setEnabled(self._selected_window is not None)
        self._capture_button.setText("停止工具" if self._capture_running else "启动工具")
        self._capture_button.setToolTip(
            "停止截图和识别" if self._capture_running else "启动截图和识别"
        )

        if self._selected_window != self._published_window_target:
            self._published_window_target = self._selected_window
            self.window_target_changed.emit(self._selected_window)

    def _toggle_capture(self):
        if self._selected_window is None and not self._capture_running:
            return
        self.capture_requested.emit(not self._capture_running)

    def set_capture_running(self, running):
        self._capture_running = bool(running)
        self._capture_button.setText("停止工具" if running else "启动工具")
        self._capture_button.setToolTip(
            "停止截图和识别" if running else "启动截图和识别"
        )
        self._capture_button.setEnabled(self._selected_window is not None)

    def set_capture_info(self, capture_ms, vision_ms, analysis_status=""):
        self._status_label.setToolTip(
            f"截图 {capture_ms:.1f} ms，视觉识别 {vision_ms:.1f} ms"
            + (f"\n{analysis_status}" if analysis_status else "")
        )

    def set_capture_error(self, message):
        self._status_label.setToolTip(f"截图或处理失败：{message}")

    def _set_window_status(self, available, window_title=None):
        status = f"雀魂已运行（{window_title}）" if available else "雀魂未运行"
        color = "#78a981" if available else "#cb8490"
        self._status_label.setText(status)
        self._status_label.setToolTip(window_title or "")
        self._status_dot.setStyleSheet(f"background: {color}; border-radius: 5px;")
