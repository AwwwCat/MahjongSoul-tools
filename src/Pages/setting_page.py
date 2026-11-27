from pathlib import Path

from PySide6.QtCore import QSettings, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from .widgets import (
    Artwork, LanguageComboBox, Toggle, button, frame, heading, icon_label, label, layout_for, sidebar,
)


SECTIONS = (
    ("基础设置", "settings"),
    ("外观设置", "sakura"),
    ("热键设置", "keyboard"),
    ("高级设置", "grid"),
)
DEFAULTS = {
    "start_with_system": False,
    "start_minimized": False,
    "close_to_tray": False,
    "animations": True,
    "home_artwork": True,
}


class SettingPage(QWidget):
    preferences_saved = Signal(bool, bool)

    def __init__(self):
        super().__init__()
        self._settings = QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                                   "AwwwCat", "MahjongSoul-tools")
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
        appearance, appearance_layout = self._form("外观设置", "调整切页和主页立绘的显示")
        self._add_toggle(appearance_layout, "animations", "页面切换动画", "切页时使用淡入淡出和水平滑动", "spark")
        self._add_toggle(appearance_layout, "home_artwork", "显示主页立绘", "在主页左侧显示一姬立绘", "sakura")
        appearance_layout.addStretch()
        self._forms.addWidget(appearance)
        hotkeys, hotkey_layout = self._form("热键设置", "在窗口内切换页面")
        for key, title in enumerate(("主页", "功能", "设置", "更多"), 1):
            hotkey_layout.addWidget(self._row(title, "", "keyboard", label(f"Ctrl + {key}", "statusValue")))
        hotkey_layout.addStretch()
        self._forms.addWidget(hotkeys)
        advanced, advanced_layout = self._form("高级设置", "查看本地配置")
        advanced_layout.addWidget(self._config_row())
        advanced_layout.addStretch()
        self._forms.addWidget(advanced)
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
        layout.addWidget(body, 1)
        for key, switch in self._switches.items():
            switch.setChecked(self._settings.value(key, DEFAULTS[key], type=bool))
            switch.toggled.connect(lambda: self._feedback.setText(""))

    def appearance_preferences(self):
        return tuple(self._settings.value(key, DEFAULTS[key], type=bool) for key in ("animations", "home_artwork"))

    def _basic_settings(self):
        section = QWidget()
        layout = layout_for(section, QVBoxLayout, spacing=14)
        layout.addWidget(heading("基础设置", "配置工具箱的启动和界面偏好"))
        form = QWidget()
        rows = layout_for(form, QVBoxLayout, spacing=6)
        self._add_toggle(rows, "start_with_system", "开机启动", "预留系统启动偏好", "spark")
        self._add_toggle(rows, "start_minimized", "启动后最小化", "预留启动状态偏好", "minimize")
        self._add_toggle(rows, "close_to_tray", "关闭时最小化到托盘", "预留托盘行为偏好", "tile")
        language = LanguageComboBox()
        language.setAccessibleName("界面语言")
        language.addItem("简体中文")
        rows.addWidget(self._row("语言设置", "界面显示语言", "more", language))
        rows.addWidget(self._config_row())
        rows.addStretch()
        layout.addWidget(form, 1)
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
        return card

    def _config_row(self):
        action = button("", "folder")
        action.setFixedSize(40, 35)
        action.setAccessibleName("打开配置文件夹")
        action.setToolTip("打开配置文件夹")
        action.clicked.connect(self._open_config)
        return self._row("配置文件", "打开本地配置目录", "file", action)

    def _open_config(self):
        directory = Path(self._settings.fileName()).parent
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError:
            self._feedback.setText("无法创建配置目录")
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(directory))):
            self._feedback.setText("无法打开配置目录")

    def _change_section(self, index):
        self._forms.setCurrentIndex(index)
        self._feedback.clear()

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
        self.preferences_saved.emit(*self.appearance_preferences())
