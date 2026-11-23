from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QMessageBox, QVBoxLayout, QWidget

from .widgets import RevealSlot, Toggle, button, frame, heading, icon_label, label, layout_for, sidebar


CATEGORIES = (
    ("全部功能", "sakura"),
    ("对局辅助", "assist"),
    ("数据统计", "bars"),
    ("安全辅助", "shield"),
    ("扩展工具", "grid"),
)

# Key, category, title, description, icon, accent, and whether the card has a switch.
TOOLS = (
    ("decision", 1, "自动决策", "根据局势提供出牌建议", "spark", "#d95a7b", True),
    ("riichi", 1, "自动追役满", "提示可能的役满机会", "crown", "#c27642", True),
    ("discards", 2, "手摸切统计", "统计手牌切牌次数与效率", "bars", "#c27642", False),
    ("warning", 3, "危牌提醒", "提示可能的危险牌张", "shield", "#d95a7b", True),
    ("calculator", 4, "牌库计算", "计算剩余牌张与概率", "tile", "#d95a7b", False),
    ("extensions", 4, "其它扩展功能", "查看扩展工具入口", "settings", "#9466ad", False),
)


class FunctionPage(QWidget):
    def __init__(self):
        super().__init__()
        self._cards = {}
        self.reveal_slots = []
        panel = frame("panel")
        layout_for(self, QVBoxLayout).addWidget(panel)
        layout = layout_for(panel, QHBoxLayout, (14, 15, 18, 17), 20)
        categories, self._category_buttons = sidebar(CATEGORIES)
        self._category_buttons.idClicked.connect(self._show_category)
        layout.addWidget(categories)

        body = QWidget()
        content = layout_for(body, QVBoxLayout, (0, 2, 0, 0), 17)
        self._heading = heading(CATEGORIES[0][0], "选择你需要的工具")
        self._title = self._heading.layout().itemAt(0).widget()
        content.addWidget(self._heading)
        grid = QWidget()
        self._grid = layout_for(grid, QGridLayout, spacing=11)
        self._grid.setColumnStretch(0, 1)
        self._grid.setColumnStretch(1, 1)
        content.addWidget(grid)
        content.addStretch()
        layout.addWidget(body, 1)

        for key, category, title, detail, symbol, color, switchable in TOOLS:
            card, action = self._make_card(title, detail, symbol, color, switchable)
            self._cards[key] = (category, RevealSlot(card), action)
        self._show_category(0)

    def _make_card(self, title, detail, symbol, color, switchable):
        card = frame("card")
        card.setMinimumHeight(110)
        row = layout_for(card, QHBoxLayout, (14, 10, 13, 10), 12)
        glyph = {"spark": "sakura", "tile": "grid"}.get(symbol, symbol)
        row.addWidget(icon_label(glyph, color, 34))
        text = QVBoxLayout()
        text.setSpacing(5)
        text.addWidget(label(title, "cardTitle"))
        text.addWidget(label(detail, "muted"))
        row.addLayout(text, 1)
        if switchable:
            actions = QVBoxLayout()
            actions.setSpacing(5)
            status = label("未选择", "muted")
            status.setAlignment(Qt.AlignmentFlag.AlignCenter)
            action = Toggle(f"{title}（界面预览）")
            action.toggled.connect(lambda selected: status.setText("已选择" if selected else "未选择"))
            actions.addWidget(status)
            actions.addWidget(action, 0, Qt.AlignmentFlag.AlignHCenter)
            row.addLayout(actions)
        else:
            action = button("", "arrow")
            action.setFixedSize(36, 36)
            action.setAccessibleName(f"查看{title}")
            action.setToolTip(f"查看{title}")
            action.clicked.connect(lambda: QMessageBox.information(self, title, f"{detail}。此入口等待功能接入。"))
            row.addWidget(action)
        return card, action

    def _show_category(self, index):
        self._title.setText(CATEGORIES[index][0])
        self.reveal_slots.clear()
        for category, slot, _ in self._cards.values():
            self._grid.removeWidget(slot)
            if index and category != index:
                slot.hide()
                continue
            row, column = divmod(len(self.reveal_slots), 2)
            self._grid.addWidget(slot, row, column)
            slot.show()
            self.reveal_slots.append(slot)

    def select_feature(self, key):
        self._category_buttons.button(0).setChecked(True)
        self._show_category(0)
        return self._cards[key][2]
