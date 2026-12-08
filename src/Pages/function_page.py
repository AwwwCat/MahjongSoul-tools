from dataclasses import replace
import math
from types import MappingProxyType

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QMessageBox,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

if __package__ == "Pages":
    from Modules.analysis.yakuman import YAKUMAN_NAMES, load_yakuman_config
else:
    from ..Modules.analysis.yakuman import YAKUMAN_NAMES, load_yakuman_config

from .widgets import (
    PROJECT_ROOT,
    RevealSlot,
    Toggle,
    button,
    frame,
    heading,
    icon_label,
    label,
    layout_for,
    sidebar,
)


CATEGORIES = (
    ("基本功能", "sakura"),
    ("自动决策", "spark"),
    ("自动役满", "crown"),
    ("牌库计算", "tile"),
    ("危牌提醒", "shield"),
    ("更多功能", "more"),
)

FEATURES = (
    (
        "decision", 1, "自动决策", "根据局势提供出牌建议",
        "sakura", "#d95a7b",
    ),
    (
        "riichi", 2, "自动役满", "提示并追踪可能的役满机会",
        "crown", "#c27642",
    ),
    (
        "calculator", 3, "牌库计算", "计算剩余牌张与出现概率",
        "grid", "#d95a7b",
    ),
    (
        "warning", 4, "危牌提醒", "提示可能放铳的危险牌张",
        "shield", "#d95a7b",
    ),
)

MORE_ITEMS = (
    (
        "discards", 5, "手摸切统计", "统计手牌切牌次数与效率",
        "bars", "#c27642",
    ),
    (
        "extensions", 5, "其它扩展功能", "查看扩展工具入口",
        "settings", "#9466ad",
    ),
)


class _NoWheelSlider(QSlider):
    """Keep wheel input available for the surrounding settings scroller."""

    def wheelEvent(self, event):
        event.ignore()

    def sizeHint(self):
        hint = super().sizeHint()
        hint.setWidth(360)
        return hint


class FunctionPage(QWidget):
    feature_toggled = Signal(str, bool)
    strategy_changed = Signal(object)

    def __init__(self, settings_path=None):
        super().__init__()
        self._settings = QSettings(
            str(settings_path if settings_path is not None else PROJECT_ROOT / "settings.ini"),
            QSettings.Format.IniFormat,
        )
        self.reveal_slots = []
        self._feature_enabled = {feature[0]: False for feature in FEATURES}
        self._feature_controls = {}
        self._master_toggles = {}
        self._local_toggles = {}
        self._more_actions = {}
        self._yakuman_sliders = {}
        self._yakuman_value_labels = {}
        self._yakuman_subtitle_labels = {}
        self._feature_option_slots = {
            feature[0]: [] for feature in FEATURES
        }
        self._items = {index: [] for index in range(len(CATEGORIES))}
        self._syncing = False
        self._yakuman_config = load_yakuman_config()

        panel = frame("panel")
        layout_for(self, QVBoxLayout).addWidget(panel)
        layout = layout_for(panel, QHBoxLayout, (14, 15, 18, 17), 20)
        categories, self._category_buttons = sidebar(CATEGORIES)
        self._category_buttons.idClicked.connect(self._show_category)
        layout.addWidget(categories)

        body = QWidget()
        content = layout_for(body, QVBoxLayout, (0, 2, 0, 0), 17)
        self._heading = heading(CATEGORIES[0][0], "管理功能总开关")
        self._title = self._heading.layout().itemAt(0).widget()
        content.addWidget(self._heading)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; } "
            "QScrollArea > QWidget > QWidget { background: transparent; } "
            "QScrollBar:vertical { background: transparent; width: 8px; margin: 0; } "
            "QScrollBar::handle:vertical { background: #d7a3b2; min-height: 28px; "
            "border-radius: 4px; } "
            "QScrollBar::handle:vertical:hover { background: #c96f8d; } "
            "QScrollBar::handle:vertical:disabled { background: transparent; } "
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { "
            "height: 0; background: transparent; border: none; } "
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { "
            "background: transparent; } "
            "QScrollBar:horizontal { background: transparent; height: 8px; margin: 0; } "
            "QScrollBar::handle:horizontal { background: #d7a3b2; min-width: 28px; "
            "border-radius: 4px; } "
            "QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { "
            "width: 0; background: transparent; border: none; }"
        )
        scroll.viewport().setAutoFillBackground(False)
        scroll.viewport().setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        scroll.viewport().setStyleSheet("background: transparent;")
        grid = QWidget()
        grid.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        grid.setStyleSheet("background: transparent;")
        self._grid = layout_for(grid, QGridLayout, (2, 2, 14, 4), spacing=9)
        self._grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._grid.setColumnStretch(0, 1)
        self._grid.setColumnStretch(1, 1)
        scroll.setWidget(grid)
        self._scroll = scroll
        scrollbar = scroll.verticalScrollBar()
        scrollbar.setEnabled(False)
        scrollbar.rangeChanged.connect(lambda low, high: scrollbar.setEnabled(high > low))
        content.addWidget(scroll, 1)
        self._feedback = label("", "muted")
        self._feedback.setWordWrap(True)
        self._feedback.hide()
        content.addWidget(self._feedback)
        layout.addWidget(body, 1)

        self._build_pages()
        self._restore_preferences()
        for target_id, slider in self._yakuman_sliders.items():
            slider.valueChanged.connect(
                lambda value, target=target_id: self._save_preference(
                    f"functions/yakuman/{target}", value,
                )
            )
        self._show_category(0)

    def _restore_preferences(self):
        invalid = []
        for key in self._feature_enabled:
            path = f"functions/enabled/{key}"
            raw = self._settings.value(path, False)
            if isinstance(raw, bool):
                enabled = raw
            elif isinstance(raw, str) and raw.lower() in ("true", "false"):
                enabled = raw.lower() == "true"
            else:
                enabled = False
                invalid.append(key)
            self._feature_enabled[key] = enabled
            for toggle in self._feature_controls[key]:
                toggle.blockSignals(True)
                toggle.setChecked(enabled)
                toggle.blockSignals(False)
            self._apply_feature_lock(key)
            if not self._settings.contains(path):
                self._settings.setValue(path, enabled)

        for target_id, slider in self._yakuman_sliders.items():
            path = f"functions/yakuman/{target_id}"
            default = slider.value()
            raw = self._settings.value(path, default)
            try:
                value = float(raw)
                if isinstance(raw, bool) or not math.isfinite(value) or not value.is_integer() or not 0 <= value <= 100:
                    raise ValueError("追求率必须为 0 到 100 的整数。")
            except (TypeError, ValueError, OverflowError):
                value = default
                invalid.append(target_id)
            slider.setValue(int(value))
            if not self._settings.contains(path):
                self._settings.setValue(path, int(value))

        self._settings.sync()
        if self._settings.status() != QSettings.Status.NoError:
            self._show_save_error("功能配置无法读取或写入，请检查 settings.ini 的格式和权限。")
        elif invalid:
            self._show_save_error(f"功能配置无效，已使用默认值：{', '.join(invalid)}")

    def _show_save_error(self, message):
        self._feedback.setText(message)
        self._feedback.show()

    def _save_preference(self, path, value):
        self._settings.setValue(path, value)
        self._settings.sync()
        if self._settings.status() != QSettings.Status.NoError:
            self._show_save_error("功能配置保存失败，当前修改可能无法在重启后恢复，请检查 settings.ini 的权限。")
        else:
            self._feedback.hide()
            if path.startswith("functions/yakuman/"):
                self.strategy_changed.emit(self.yakuman_config())

    def _build_pages(self):
        for key, category, title, detail, icon, color in FEATURES:
            slot, toggle = self._make_switch_card(
                f"{title}总开关",
                f"{detail}；此处控制该功能的总开关",
                icon,
                color,
                wide=True,
            )
            self._master_toggles[key] = toggle
            self._register_feature_control(key, toggle)
            toggle.toggled.connect(
                lambda checked, feature_key=key: self._set_feature_enabled(
                    feature_key,
                    checked,
                )
            )
            self._items[0].append(slot)

            local_slot, local_toggle = self._make_switch_card(
                title,
                f"开启或关闭{title}",
                icon,
                color,
                wide=False,
            )
            self._local_toggles[key] = local_toggle
            self._register_feature_control(key, local_toggle)
            local_toggle.toggled.connect(
                lambda checked, feature_key=key: self._set_feature_enabled(
                    feature_key,
                    checked,
                )
            )
            self._items[category].append(local_slot)
            if key == "riichi":
                for target_id, name in YAKUMAN_NAMES.items():
                    slider_slot = self._make_yakuman_slider(target_id, name)
                    self._items[category].append(slider_slot)
                    self._feature_option_slots[key].append(slider_slot)

        for key, category, title, detail, icon, color in MORE_ITEMS:
            slot, action = self._make_action_card(title, detail, icon, color)
            self._more_actions[key] = action
            self._items[category].append(slot)

    def _make_switch_card(self, title, detail, icon_name, color, wide):
        slot, row, glyph = self._card_base(title, detail, icon_name, color, wide)
        slot._content.setToolTip("")
        toggle = Toggle(f"{title}开关")
        row.addWidget(toggle, 0, Qt.AlignmentFlag.AlignVCenter)
        return slot, toggle

    def _make_action_card(self, title, detail, icon_name, color):
        slot, row, glyph = self._card_base(
            title,
            detail,
            icon_name,
            color,
            wide=False,
        )
        action = button("", "arrow")
        action.setFixedSize(32, 32)
        action.setAccessibleName(f"查看{title}")
        action.setToolTip(f"查看{title}")
        action.clicked.connect(
            lambda: QMessageBox.information(
                self,
                title,
                f"{detail}。此入口等待功能接入。",
            )
        )
        row.addWidget(action, 0, Qt.AlignmentFlag.AlignVCenter)
        return slot, action

    def _card_base(self, title, detail, icon_name, color, wide):
        card = frame("card")
        if wide:
            card.setMinimumHeight(110)
            card.setMaximumHeight(110)
            icon_size = 34
            margins = (14, 10, 13, 10)
            spacing = 12
            text_spacing = 5
        else:
            card.setMinimumHeight(68)
            card.setMaximumHeight(76)
            icon_size = 26
            margins = (11, 6, 12, 6)
            spacing = 10
            text_spacing = 2
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        card.setToolTip(detail)
        row = layout_for(card, QHBoxLayout, margins, spacing)
        glyph = icon_label(icon_name, color, icon_size)
        row.addWidget(glyph)
        text = QVBoxLayout()
        text.setSpacing(text_spacing)
        text.addWidget(label(title, "cardTitle"))
        description = label(detail, "muted")
        description.setWordWrap(True)
        description.setMinimumWidth(0)
        description.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        text.addWidget(description)
        row.addLayout(text, 1)
        return RevealSlot(card), row, glyph

    def _register_feature_control(self, key, toggle):
        self._feature_controls.setdefault(key, []).append(toggle)

    def _make_yakuman_slider(self, target_id, name):
        card = frame("card")
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        card.setMinimumHeight(68)
        card.setMaximumHeight(76)
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        row = layout_for(card, QHBoxLayout, (11, 6, 12, 6), 10)
        icon = icon_label("crown", "#c27642", 26)
        icon.setObjectName("yakumanRowIcon")
        row.addWidget(icon)
        text = QWidget()
        text.setFixedWidth(170)
        text_layout = layout_for(text, QVBoxLayout, spacing=0)
        text_layout.addWidget(label(name, "cardTitle"))
        subtitle = label(f"{name}追求率", "muted")
        text_layout.addWidget(subtitle)
        self._yakuman_subtitle_labels[target_id] = subtitle
        row.addWidget(text)
        row.addStretch(1)

        slider = _NoWheelSlider(Qt.Orientation.Horizontal)
        slider.setRange(0, 100)
        slider.setSingleStep(1)
        slider.setPageStep(5)
        slider.setMinimumWidth(160)
        slider.setMaximumWidth(360)
        slider.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        slider.setValue(round(self._yakuman_config.preference(target_id)))
        slider.setAccessibleName(f"{name}追求率")
        slider.setStyleSheet(
            "QSlider::groove:horizontal { height: 6px; background: #ead9dc; "
            "border-radius: 3px; } "
            "QSlider::sub-page:horizontal { background: #d95a7b; "
            "border-radius: 3px; } "
            "QSlider::handle:horizontal { width: 16px; margin: -5px 0; "
            "background: #fff8f8; border: 1px solid #d95a7b; "
            "border-radius: 8px; } "
            "QSlider::groove:horizontal:disabled { background: #b7a4aa; } "
            "QSlider::sub-page:horizontal:disabled { background: #8c737b; } "
            "QSlider::handle:horizontal:disabled { background: #d7cdd0; "
            "border-color: #8c737b; }"
        )
        row.addWidget(slider)

        value_label = label(f"{slider.value()}%", "statusValue")
        value_label.setFixedWidth(50)
        value_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        row.addWidget(value_label)
        slider.valueChanged.connect(
            lambda value, output=value_label: output.setText(f"{value}%")
        )

        self._yakuman_sliders[target_id] = slider
        self._yakuman_value_labels[target_id] = value_label
        return RevealSlot(card)

    def _set_feature_enabled(self, key, enabled):
        if self._syncing:
            return
        self._syncing = True
        try:
            self._feature_enabled[key] = bool(enabled)
            for toggle in self._feature_controls[key]:
                if toggle.isChecked() != bool(enabled):
                    toggle.blockSignals(True)
                    toggle.setChecked(bool(enabled))
                    toggle.blockSignals(False)
        finally:
            self._syncing = False
        self._apply_feature_lock(key)
        self._save_preference(f"functions/enabled/{key}", bool(enabled))
        self.feature_toggled.emit(key, bool(enabled))

    def _apply_feature_lock(self, key):
        enabled = self._feature_enabled[key]
        locked = not enabled
        for slot in self._feature_option_slots[key]:
            card = slot._content
            card.setEnabled(enabled)
            card.setProperty("locked", locked)
            card.style().unpolish(card)
            card.style().polish(card)
            card.update()
            for child in card.findChildren(QWidget):
                child.style().unpolish(child)
                child.style().polish(child)
                child.update()
        if key == "riichi":
            for slider in self._yakuman_sliders.values():
                slider.setEnabled(enabled)
            for target_id, subtitle in self._yakuman_subtitle_labels.items():
                name = YAKUMAN_NAMES[target_id]
                subtitle.setText(
                    f"{name}追求率" if enabled else "未开启 · 已锁定"
                )

    def _show_category(self, index):
        self._title.setText(CATEGORIES[index][0])
        self._heading.layout().itemAt(1).widget().setText(
            {
                0: "管理自动决策、自动役满、牌库计算和危牌提醒的总开关",
                5: "查看统计与扩展工具",
            }.get(index, "设置本功能的开关")
        )
        wide = index == 0
        self._grid.setColumnStretch(1, 1 if wide else 0)
        self.reveal_slots.clear()
        for category, slots in self._items.items():
            for slot in slots:
                self._grid.removeWidget(slot)
                if category != index:
                    slot.hide()
        for slot in self._items[index]:
            if wide:
                row, column = divmod(len(self.reveal_slots), 2)
            else:
                row, column = len(self.reveal_slots), 0
            self._grid.addWidget(slot, row, column)
            slot.show()
            self.reveal_slots.append(slot)

    def feature_enabled(self, key):
        return self._feature_enabled[key]

    def yakuman_preferences(self):
        return {
            target_id: slider.value()
            for target_id, slider in self._yakuman_sliders.items()
        }

    def yakuman_config(self):
        return replace(
            self._yakuman_config,
            preferences_percent=MappingProxyType(self.yakuman_preferences()),
        )

    def select_feature(self, key):
        if key in self._local_toggles:
            index = next(item[1] for item in FEATURES if item[0] == key)
            self._category_buttons.button(index).setChecked(True)
            self._show_category(index)
            return self._local_toggles[key]
        if key in self._more_actions:
            self._category_buttons.button(5).setChecked(True)
            self._show_category(5)
            return self._more_actions[key]
        raise KeyError(key)
