from dataclasses import asdict

from PySide6.QtCore import QEvent, QEasingCurve, QPropertyAnimation, QSettings, QSize, Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QAbstractSpinBox, QDoubleSpinBox, QFrame, QPushButton, QScrollArea, QSpinBox, QStyle, QToolButton,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

if __package__ == "Pages":
    from Modules.control.config import ControlSettings, ROOMS, load_settings, parse_hotkey
    from Modules.vision.config import inference_device
else:
    from ..Modules.control.config import ControlSettings, ROOMS, load_settings, parse_hotkey
    from ..Modules.vision.config import inference_device

from .widgets import (
    LanguageComboBox, PROJECT_ROOT, RevealSlot, Toggle, button, frame, heading, icon,
    icon_label, label, layout_for, sidebar,
)


SECTIONS = (
    ("基础设置", "settings"),
    ("工具设置", "grid"),
    ("按键设置", "settings"),
    ("自动化设置", "spark"),
    ("通知设置", "more"),
)
DEFAULTS = {
    "run_minimized": False,
    "hand_only": False,
    "notifications/mouse_automation": True,
}


class _StepButtons:
    def __init__(self):
        super().__init__()
        self.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.setMinimumHeight(32)
        self._up = QToolButton(self)
        self._down = QToolButton(self)
        for control, pixmap, action, name in (
            (self._up, QStyle.StandardPixmap.SP_ArrowUp, self.stepUp, "spinUp"),
            (self._down, QStyle.StandardPixmap.SP_ArrowDown, self.stepDown, "spinDown"),
        ):
            control.setObjectName(name)
            control.setIcon(self.style().standardIcon(pixmap))
            control.setIconSize(QSize(10, 8))
            control.setAutoRepeat(True)
            control.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            control.clicked.connect(action)
        self._up.setAccessibleName("增加数值")
        self._down.setAccessibleName("减少数值")
        self.valueChanged.connect(self._sync_buttons)

    def _sync_buttons(self):
        self._up.setEnabled(self.value() < self.maximum())
        self._down.setEnabled(self.value() > self.minimum())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        height = max(2, (self.height()-2)//2)
        self._up.setGeometry(self.width()-24, 1, 23, height)
        self._down.setGeometry(self.width()-24, height+1, 23, self.height()-height-2)

    def wheelEvent(self, event):
        event.ignore()


class _FloatSpin(_StepButtons, QDoubleSpinBox):
    pass


class _IntSpin(_StepButtons, QSpinBox):
    pass


class _ShortcutRecorder(QPushButton):
    keySequenceChanged = Signal(QKeySequence)
    recordingChanged = Signal(bool)
    invalidSequence = Signal(str)

    def __init__(self):
        super().__init__()
        self._sequence = QKeySequence()
        self._recording = False
        self._pending = None
        self._pending_key = None
        self.setFixedSize(220, 36)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIcon(icon("keyboard", "#a64b68", 18))
        self.setStyleSheet(
            "QPushButton { font-size: 10pt; font-weight: 600; color: #754153; "
            "background: rgba(255,246,247,180); border: 1px solid #e9c3cd; "
            "border-radius: 7px; min-height: 0; padding: 4px 8px; }"
            "QPushButton:hover { background: #ffe8ee; border-color: #dba3b5; }"
            "QPushButton:focus { border-color: #c65477; }"
            "QPushButton[recording=true] { color: #a32d54; background: #ffe1eb; border-color: #d95a7b; }"
        )
        self.clicked.connect(self._toggle_recording)
        self._refresh_text()

    def keySequence(self):
        return QKeySequence(self._sequence)

    def setKeySequence(self, sequence):
        sequence = QKeySequence(sequence)
        if sequence != self._sequence:
            self._sequence = sequence
            self.keySequenceChanged.emit(self.keySequence())
        self.cancelRecording()
        self._refresh_text()

    def isRecording(self):
        return self._recording

    def _toggle_recording(self):
        if self._recording:
            self.cancelRecording()
            return
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self._set_recording(True)

    def _set_recording(self, recording):
        if self._recording == recording:
            return
        self._recording = recording
        self._pending = None
        self._pending_key = None
        self.setProperty("recording", recording)
        self.style().unpolish(self)
        self.style().polish(self)
        self._refresh_text()
        self.recordingChanged.emit(recording)

    def cancelRecording(self):
        self._set_recording(False)

    def _refresh_text(self):
        if self._recording:
            self.setText(self._pending.toString() if self._pending is not None else "请按快捷键…")
        else:
            text = self._sequence.toString(QKeySequence.SequenceFormat.NativeText)
            self.setText(f"{text or '未设置'}  ·  修改")

    def event(self, event):
        if self._recording and event.type() == QEvent.Type.ShortcutOverride:
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        if not self._recording:
            super().keyPressEvent(event)
            return
        event.accept()
        if event.isAutoRepeat():
            return
        if event.key() == Qt.Key.Key_Escape:
            self.cancelRecording()
            return
        if event.key() in (Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Shift, Qt.Key.Key_Meta):
            return
        sequence = QKeySequence(event.keyCombination())
        try:
            parse_hotkey(sequence.toString(QKeySequence.SequenceFormat.PortableText))
        except ValueError as error:
            self._pending = None
            self._pending_key = None
            self._refresh_text()
            self.invalidSequence.emit(str(error))
            return
        self._pending = sequence
        self._pending_key = event.key()
        self._refresh_text()

    def keyReleaseEvent(self, event):
        if self._recording:
            event.accept()
            if not event.isAutoRepeat() and event.key() == self._pending_key:
                self.setKeySequence(self._pending)
            return
        super().keyReleaseEvent(event)

    def focusOutEvent(self, event):
        self.cancelRecording()
        super().focusOutEvent(event)

    def hideEvent(self, event):
        self.cancelRecording()
        super().hideEvent(event)


class SettingPage(QWidget):
    preferences_saved = Signal(bool, bool)
    shortcut_recording_changed = Signal(bool)

    def __init__(self, settings_path=None):
        super().__init__()
        self.reveal_slots = []
        self.control_settings_apply = None
        self._control_widgets = {}
        self._recording_active = False
        self._automation_options = []
        self._section_animation = None
        self._settings_path = settings_path or PROJECT_ROOT / "settings.ini"
        self._settings = QSettings(
            str(self._settings_path),
            QSettings.Format.IniFormat,
        )
        for key, default in DEFAULTS.items():
            if not self._settings.contains(key):
                self._settings.setValue(key, default)
        self._settings.sync()
        self._switches = {}
        panel = frame("panel")
        layout_for(self, QVBoxLayout).addWidget(panel)
        layout = layout_for(panel, QHBoxLayout, (14, 15, 18, 17), 20)
        sections, self._section_buttons = sidebar(SECTIONS)
        layout.addWidget(sections)

        body = QWidget()
        body_layout = layout_for(body, QVBoxLayout, spacing=10)
        self._forms = QStackedWidget()
        body_layout.addWidget(self._forms, 1)
        layout.addWidget(body, 1)
        self._forms.addWidget(self._basic_settings())
        self._forms.addWidget(self._tool_settings())
        self._forms.addWidget(self._key_settings())
        self._forms.addWidget(self._automation_settings())
        self._forms.addWidget(self._notification_settings())
        self._section_buttons.idClicked.connect(self._change_section)

        footer = QHBoxLayout()
        reset = button("恢复默认设置")
        reset.clicked.connect(self._reset)
        footer.addWidget(reset)
        self._feedback = label("", "muted")
        self._feedback.setWordWrap(True)
        self._device_combo.currentIndexChanged.connect(lambda: self._feedback.clear())
        footer.addWidget(self._feedback, 1)
        save = button("保存设置", "check", "primary", "#ffffff")
        save.setMinimumWidth(180)
        save.clicked.connect(self._save)
        footer.addWidget(save)
        body_layout.addLayout(footer)
        for key, switch in self._switches.items():
            switch.setChecked(self._settings.value(key, DEFAULTS[key], type=bool))
            switch.toggled.connect(lambda: self._feedback.setText(""))
        try:
            self._stored_control_settings = load_settings(self._settings_path)
            for key, value in asdict(self._stored_control_settings).items():
                if not self._settings.contains(f"control/{key}"):
                    self._settings.setValue(f"control/{key}", value)
            self._settings.sync()
            if self._settings.status() != QSettings.Status.NoError:
                raise OSError("无法补齐鼠标控制设置。")
        except (OSError, ValueError) as error:
            self._stored_control_settings = ControlSettings()
            self._feedback.setText(str(error))
        self._load_control_values(self._stored_control_settings)
        for control in self._control_widgets.values():
            for signal in ("valueChanged", "currentIndexChanged", "keySequenceChanged", "toggled"):
                if hasattr(control, signal):
                    getattr(control, signal).connect(lambda *args: self._feedback.clear())
                    break

    def preferences(self):
        return tuple(
            self._settings.value(key, DEFAULTS[key], type=bool)
            for key in ("run_minimized", "hand_only")
        )

    def mouse_notifications_enabled(self):
        return self._settings.value("notifications/mouse_automation", True, type=bool)

    def _notification_settings(self):
        section, rows = self._form("通知设置", "")
        self._add_toggle(
            rows,
            "notifications/mouse_automation",
            "鼠标自动化通知",
            "开启或关闭鼠标控制时显示系统通知",
            "more",
        )
        rows.addStretch()
        return section

    def _basic_settings(self):
        section, rows = self._form("基础设置", "")
        self._add_toggle(
            rows,
            "run_minimized",
            "运行后最小化",
            "启动工具并开始截图后最小化窗口",
            "minimize",
        )
        language = LanguageComboBox()
        language.setAccessibleName("界面语言")
        language.addItem("简体中文")
        rows.addWidget(self._row("语言设置", "界面显示语言", "more", language))
        self._device_combo = LanguageComboBox()
        for title, value in (("自动", "auto"), ("GPU (CUDA)", "cuda"), ("CPU", "cpu")):
            self._device_combo.addItem(title, value)
        self._device_combo.setMinimumWidth(158)
        self.saved_device = inference_device(self._settings_path)
        self._device_combo.setCurrentIndex(self._device_combo.findData(self.saved_device))
        rows.addWidget(self._row("识别设备", "自动优先使用 NVIDIA 显卡，不可用时使用 CPU", "settings",
                                 self._device_combo))
        self._device_status = label("", "muted")
        self._device_status.setWordWrap(True)
        rows.addWidget(self._device_status)
        rows.addStretch()
        return section

    def set_device_status(self, status):
        self._device_status.setText(status)

    def _tool_settings(self):
        section, layout = self._form("工具设置", "设置牌面识别范围")
        self._add_toggle(
            layout,
            "hand_only",
            "仅检测手牌",
            "牌河仅用于鸣牌，不影响切牌；自家手牌和副露须准确",
            "tile",
        )
        layout.addStretch()
        return section

    def _automation_settings(self):
        section, layout = self._form("自动化设置", "")
        auto = Toggle("自动开局")
        self._control_widgets["auto_start"] = auto
        layout.addWidget(self._row("自动开局", "按选择的场次进入对局", "spark", auto))
        auto.toggled.connect(self._update_automation_lock)
        room = LanguageComboBox()
        for value, title in ROOMS.items():
            room.addItem(title, value)
        players = LanguageComboBox()
        players.addItem("四人麻将", 4)
        players.addItem("三人麻将", 3)
        self._control_widgets.update(room=room, players=players)
        room.currentIndexChanged.connect(self._update_automation_lock)
        for title, subtitle, control in (("对局场次", "友人场将创建房间并等待玩家准备", room), ("对局人数", "段位场默认进入东风战", players)):
            slot = self._row(title, subtitle, "tile", control)
            self._automation_options.append(slot)
            layout.addWidget(slot)
        computers = Toggle("友人场自动添加电脑")
        self._control_widgets["friendly_add_computers"] = computers
        self._friendly_computers_slot = self._row(
            "友人场自动添加电脑", "逐个为空位添加电脑，满员且全部准备后开局", "tile", computers,
        )
        layout.addWidget(self._friendly_computers_slot)
        no_interval = Toggle("大厅取消操作间隔")
        self._control_widgets["lobby_no_interval"] = no_interval
        interval_slot = self._row(
            "大厅取消操作间隔", "大厅不等待两次操作间隔，鼠标移动仍按原参数执行", "spark", no_interval,
        )
        self._automation_options.append(interval_slot)
        layout.addWidget(interval_slot)
        layout.addWidget(self._section_title("鼠标运动"))
        self._time_range(layout, "移动时长", "move_min", "move_max", 0.05, 5)
        self._time_range(layout, "点击前等待", "reaction_min", "reaction_max", 0, 3)
        for key, title, low, high, step, suffix, integer in (
            ("curvature", "轨迹弯曲程度", 0, 80, 1, " %", True),
            ("jitter", "落点随机范围", 0, 15, 1, " 像素", True),
            ("click_hold", "鼠标按下时长", .02, .5, .01, " 秒", False),
            ("action_interval", "两次操作间隔", .2, 10, .1, " 秒", False),
            ("sample_hz", "轨迹平滑度", 30, 240, 10, " 点/秒", True),
        ):
            control = self._spin(low, high, step, suffix, integer)
            self._control_widgets[key] = control
            layout.addWidget(self._row(title, "", "settings", control))
        layout.addStretch()
        return section

    def _key_settings(self):
        section, layout = self._form("按键设置", "")
        for key, title, detail in (
            ("enable_key", "开启鼠标控制", "启动工具后生效，雀魂需在前台"),
            ("disable_key", "关闭鼠标控制", "全局生效，可中断正在进行的移动"),
        ):
            control = _ShortcutRecorder()
            control.recordingChanged.connect(self._shortcut_recording_changed)
            control.invalidSequence.connect(lambda message: self._feedback.setText(message))
            control.setAccessibleName(title)
            self._control_widgets[key] = control
            layout.addWidget(self._row(title, detail, "settings", control))
        hint = label("点击按键按钮后按下快捷键，Esc 取消，点击保存后生效。\n支持 F1～F11，或 Ctrl / Alt / Shift 与字母、数字组合。", "muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addStretch()
        return section

    def is_recording_shortcut(self):
        return any(
            self._control_widgets[key].isRecording()
            for key in ("enable_key", "disable_key")
        )

    def _shortcut_recording_changed(self, active):
        if active:
            for key in ("enable_key", "disable_key"):
                control = self._control_widgets[key]
                if control is not self.sender():
                    control.cancelRecording()
        recording = self.is_recording_shortcut()
        if recording != self._recording_active:
            self._recording_active = recording
            self.shortcut_recording_changed.emit(recording)

    def _spin(self, low, high, step, suffix, integer=False):
        control = _IntSpin() if integer else _FloatSpin()
        control.setRange(low, high)
        control.setSingleStep(step)
        control.setSuffix(suffix)
        control.setFixedWidth(108)
        if not integer:
            control.setDecimals(2)
        control.setStyleSheet(
            "QAbstractSpinBox { font-size: 10pt; background: rgba(255,246,247,180); border: 1px solid #e9c3cd; border-radius: 7px; padding: 4px 26px 4px 6px; }"
            "QAbstractSpinBox QLineEdit { font-size: 10pt; }"
            "QToolButton { font-size: 10pt; background: #ffedf1; border: none; border-left: 1px solid #e9c3cd; padding: 0; }"
            "QToolButton#spinUp { border-top-right-radius: 6px; }"
            "QToolButton#spinDown { border-top: 1px solid #efced5; border-bottom-right-radius: 6px; }"
            "QToolButton:hover { background: #f9ccd8; } QToolButton:pressed { background: #edb2c4; }"
            "QToolButton:disabled { background: #f4e7eb; }"
        )
        control._sync_buttons()
        return control

    def _time_range(self, layout, title, first, second, low, high):
        group = QWidget()
        row = layout_for(group, QHBoxLayout, spacing=3)
        for key in (first, second):
            control = self._spin(low, high, .05, " 秒")
            self._control_widgets[key] = control
            if key == second:
                row.addWidget(label("～", "muted"))
            row.addWidget(control)
        layout.addWidget(self._row(title, "", "settings", group))

    def _load_control_values(self, settings):
        for key, value in asdict(settings).items():
            control = self._control_widgets[key]
            if key in ("enable_key", "disable_key"):
                control.setKeySequence(QKeySequence(value))
            elif key in ("auto_start", "friendly_add_computers", "lobby_no_interval"):
                control.setChecked(value)
            elif key in ("room", "players"):
                control.setCurrentIndex(control.findData(value))
            else:
                control.setValue(round(value*100) if key == "curvature" else value)
        self._update_automation_lock()

    def control_preferences(self):
        values = {}
        for key, control in self._control_widgets.items():
            if key in ("enable_key", "disable_key"):
                values[key] = control.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
            elif key in ("auto_start", "friendly_add_computers", "lobby_no_interval"):
                values[key] = control.isChecked()
            elif key in ("room", "players"):
                values[key] = control.currentData()
            else:
                values[key] = control.value()/100 if key == "curvature" else control.value()
        return ControlSettings(**values).validate()

    def _update_automation_lock(self):
        enabled = self._control_widgets["auto_start"].isChecked()
        slots = [(slot, enabled) for slot in self._automation_options]
        slots.append((self._friendly_computers_slot, enabled and self._control_widgets["room"].currentData() == "friendly"))
        for slot, active in slots:
            card = slot._content
            card.setEnabled(active)
            card.setProperty("locked", not active)
            card.style().unpolish(card)
            card.style().polish(card)
            card.update()

    def _form(self, title, subtitle):
        form = QWidget()
        outer = layout_for(form, QVBoxLayout, spacing=8)
        title_widget = heading(title, "")
        title_widget.layout().itemAt(1).widget().hide()
        outer.addWidget(title_widget)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; } QScrollArea > QWidget > QWidget { background: transparent; }"
            "QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }"
            "QScrollBar::handle:vertical { background: #d7a3b2; min-height: 28px; border-radius: 4px; }"
            "QScrollBar::handle:vertical:hover { background: #c96f8d; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; background: transparent; border: none; }"
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }"
        )
        content = QWidget()
        layout = layout_for(content, QVBoxLayout, (0, 0, 6, 0), 8)
        captions = {"基础设置": "常规选项", "工具设置": "识别范围", "按键设置": "全局快捷键", "自动化设置": "开局选项", "通知设置": "系统通知"}
        layout.addWidget(self._section_title(captions[title]))
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)
        return form, layout

    def _section_title(self, text):
        widget = label(text, "cardTitle")
        widget.setStyleSheet("font-size: 15px; font-weight: 600; color: #754153;")
        return widget

    def _add_toggle(self, layout, key, title, subtitle, symbol):
        control = Toggle(title)
        self._switches[key] = control
        layout.addWidget(self._row(title, subtitle, symbol, control))

    def _row(self, title, subtitle, symbol, control):
        card = frame("card")
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        card.setMinimumHeight(58)
        row = layout_for(card, QHBoxLayout, (11, 4, 12, 4), 10)
        row.addWidget(icon_label(symbol, size=24))
        text = QVBoxLayout()
        text.setSpacing(0)
        text.addWidget(label(title, "cardTitle"))
        if subtitle:
            text.addWidget(label(subtitle, "muted"))
        row.addLayout(text, 1)
        row.addWidget(control)
        control.setAccessibleName(title)
        slot = RevealSlot(card)
        self.reveal_slots.append(slot)
        return slot

    def _change_section(self, index):
        self._feedback.clear()
        if index == self._forms.currentIndex():
            return
        self._animate_section_change(index)

    def _animate_section_change(self, index):
        if self._section_animation is not None:
            self._section_animation.stop()
            self._section_animation.deleteLater()
            self._section_animation = None

        effect = self._forms.graphicsEffect()
        if not isinstance(effect, QGraphicsOpacityEffect):
            effect = QGraphicsOpacityEffect(self._forms)
            self._forms.setGraphicsEffect(effect)
        effect.setOpacity(1.0)

        fade_out = QPropertyAnimation(effect, b"opacity", self)
        fade_out.setDuration(100)
        fade_out.setStartValue(1.0)
        fade_out.setEndValue(0.0)
        fade_out.setEasingCurve(QEasingCurve.Type.InCubic)
        fade_out.finished.connect(lambda: self._fade_in_section(index, effect))
        self._section_animation = fade_out
        fade_out.start()

    def _fade_in_section(self, index, effect):
        if self._section_animation is not None:
            self._section_animation.deleteLater()
        self._forms.setCurrentIndex(index)
        fade_in = QPropertyAnimation(effect, b"opacity", self)
        fade_in.setDuration(180)
        fade_in.setStartValue(0.0)
        fade_in.setEndValue(1.0)
        fade_in.setEasingCurve(QEasingCurve.Type.OutCubic)
        fade_in.finished.connect(self._finish_section_animation)
        self._section_animation = fade_in
        fade_in.start()

    def _finish_section_animation(self):
        animation = self.sender()
        if animation is not None:
            animation.deleteLater()
        self._section_animation = None
        self._forms.setGraphicsEffect(None)

    def _reset(self):
        self._device_combo.setCurrentIndex(self._device_combo.findData("auto"))
        for key, value in DEFAULTS.items():
            self._switches[key].setChecked(value)
        self._load_control_values(ControlSettings())
        self._feedback.setText("已恢复默认值，保存后生效")

    def _save(self):
        if self.is_recording_shortcut():
            self._feedback.setText("请先完成按键录入，或按 Esc 取消。")
            return
        previous = None
        try:
            settings = self.control_preferences()
            previous = self._stored_control_settings
            if self.control_settings_apply is not None:
                self.control_settings_apply(settings)
        except (OSError, ValueError) as error:
            self._feedback.setText(str(error))
            return
        for key, switch in self._switches.items():
            self._settings.setValue(key, switch.isChecked())
        self._settings.setValue("vision/device", self._device_combo.currentData())
        for key, value in asdict(settings).items():
            self._settings.setValue(f"control/{key}", value)
        self._settings.sync()
        if self._settings.status() != QSettings.Status.NoError:
            if self.control_settings_apply is not None and previous is not None:
                try:
                    self.control_settings_apply(previous)
                except (OSError, ValueError) as error:
                    self._feedback.setText(f"保存及快捷键回退失败：{error}")
                    return
            self._feedback.setText("设置保存失败")
            return
        self._feedback.setText("设置已保存，鼠标控制需重新开启")
        self._stored_control_settings = settings
        self.saved_device = self._device_combo.currentData()
        self.preferences_saved.emit(*self.preferences())
