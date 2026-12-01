from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QSettings, Qt, Signal
from PySide6.QtWidgets import (
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .widgets import (
    Artwork, LanguageComboBox, PROJECT_ROOT, RevealSlot, Toggle, button, frame, heading,
    icon_label, label, layout_for, sidebar,
)


SECTIONS = (
    ("基础设置", "settings"),
    ("工具设置", "grid"),
    ("自动化设置", "spark"),
)
DEFAULTS = {
    "run_minimized": False,
    "hand_only": False,
}


class SettingPage(QWidget):
    preferences_saved = Signal(bool, bool)

    def __init__(self):
        super().__init__()
        self.reveal_slots = []
        self._section_animation = None
        self._settings = QSettings(
            str(PROJECT_ROOT / "settings.ini"),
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
        workspace = QWidget()
        workspace_layout = layout_for(workspace, QHBoxLayout, spacing=8)
        self._forms = QStackedWidget()
        workspace_layout.addWidget(self._forms, 3)
        self._artwork_space = QWidget()
        self._artwork_space.setMinimumWidth(210)
        workspace_layout.addWidget(self._artwork_space, 2)
        body_layout.addWidget(workspace, 1)
        layout.addWidget(body, 1)
        self._artwork = Artwork(
            "settingspage_ichihime.png",
            "设置页一姬立绘占位",
            zoom=1.18,
        )
        self._artwork.follow_area(panel, self._artwork_space, offset_y=20)
        self._artwork.raise_()
        sections.raise_()
        body.raise_()
        self._forms.addWidget(self._basic_settings())
        self._forms.addWidget(self._tool_settings())
        self._forms.addWidget(self._automation_settings())
        self._section_buttons.idClicked.connect(self._change_section)

        footer = QHBoxLayout()
        reset = button("恢复默认设置")
        reset.clicked.connect(self._reset)
        footer.addWidget(reset)
        self._feedback = label("", "muted")
        footer.addWidget(self._feedback, 1)
        save = button("保存设置", "check", "primary", "#ffffff")
        save.setMinimumWidth(180)
        save.clicked.connect(self._save)
        footer.addWidget(save)
        body_layout.addLayout(footer)
        for key, switch in self._switches.items():
            switch.setChecked(self._settings.value(key, DEFAULTS[key], type=bool))
            switch.toggled.connect(lambda: self._feedback.setText(""))

    def preferences(self):
        return tuple(
            self._settings.value(key, DEFAULTS[key], type=bool)
            for key in ("run_minimized", "hand_only")
        )

    def _basic_settings(self):
        section = QWidget()
        layout = layout_for(section, QVBoxLayout, spacing=14)
        layout.addWidget(heading("基础设置", "配置工具箱启动行为"))
        form = QWidget()
        rows = layout_for(form, QVBoxLayout, spacing=6)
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
        rows.addStretch()
        layout.addWidget(form, 1)
        return section

    def _tool_settings(self):
        section, layout = self._form("工具设置", "设置牌面识别范围")
        self._add_toggle(
            layout,
            "hand_only",
            "仅检测手牌",
            "开启时只识别自己的手牌；关闭时识别全部可见牌区",
            "tile",
        )
        layout.addStretch()
        return section

    def _automation_settings(self):
        section, layout = self._form("自动化设置", "自动化选项将在相关功能接入后提供")
        layout.addStretch()
        return section

    def _form(self, title, subtitle):
        form = QWidget()
        layout = layout_for(form, QVBoxLayout, spacing=10)
        layout.addWidget(heading(title, subtitle))
        return form, layout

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
        for key, value in DEFAULTS.items():
            self._switches[key].setChecked(value)
        self._feedback.setText("已恢复默认值，保存后生效")

    def _save(self):
        for key, switch in self._switches.items():
            self._settings.setValue(key, switch.isChecked())
        self._settings.sync()
        if self._settings.status() != QSettings.Status.NoError:
            self._feedback.setText("设置保存失败")
            return
        self._feedback.setText("设置已保存")
        self.preferences_saved.emit(*self.preferences())
