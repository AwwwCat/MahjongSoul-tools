from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QMessageBox, QVBoxLayout, QWidget

from .widgets import (
    APP_NAME,
    ART_DIR,
    Artwork,
    PROJECT_ROOT,
    RevealSlot,
    VERSION,
    button,
    frame,
    icon,
    icon_label,
    label,
    layout_for,
)


PROJECT_URL = "https://github.com/AwwwCat/MahjongSoul-tools"


class MorePage(QWidget):
    def __init__(self):
        super().__init__()
        self.reveal_slots = []
        panel = frame("panel")
        layout_for(self, QVBoxLayout).addWidget(panel)
        layout = layout_for(panel, QHBoxLayout, (16, 17, 17, 17), 15)
        self._artwork_space = QWidget()
        self._artwork_space.setMinimumWidth(280)
        layout.addWidget(self._artwork_space, 4)

        about = frame("card")
        content = layout_for(about, QVBoxLayout, (24, 24, 24, 20), 18)
        hero = QWidget()
        hero_layout = layout_for(hero, QVBoxLayout, spacing=7)
        app_icon = label("")
        app_icon.setFixedSize(160, 160)
        app_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_path = ART_DIR / "icon.png"
        if icon_path.is_file():
            app_icon.setPixmap(
                QPixmap(str(icon_path)).scaled(
                    160,
                    160,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        else:
            app_icon.setPixmap(
                icon("sakura", "#ec7697", 96).pixmap(96, 96, 2)
            )
        hero_layout.addWidget(
            app_icon,
            0,
            Qt.AlignmentFlag.AlignHCenter,
        )
        app_title = label(APP_NAME, "heading")
        app_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hero_layout.addWidget(app_title)
        tagline = label("为雀魂玩家准备的轻量工具箱", "subheading")
        tagline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hero_layout.addWidget(tagline)
        version_row = QWidget()
        version_layout = layout_for(version_row, QHBoxLayout, spacing=7)
        version_layout.addStretch(1)
        version_layout.addWidget(icon_label("info", size=20))
        version_label = label(f"当前版本 v{VERSION}", "statusValue")
        version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        version_layout.addWidget(version_label)
        version_layout.addStretch(1)
        hero_layout.addWidget(version_row)
        content.addWidget(hero)

        links = QWidget()
        grid = layout_for(links, QGridLayout, spacing=9)
        actions = (
            ("使用教程", "book", self._show_help),
            ("更新日志", "file", lambda: self._open(QUrl(f"{PROJECT_URL}/releases"))),
            ("问题反馈", "mail", lambda: self._open(QUrl(f"{PROJECT_URL}/issues"))),
            ("开源协议", "shield", self._show_license),
            ("关于作者", "user", lambda: self._open(QUrl("https://github.com/AwwwCat"))),
        )
        for index, (caption, name, callback) in enumerate(actions):
            action = button(caption, name, "link")
            action.setMinimumHeight(53)
            action.setAccessibleName(caption)
            action.clicked.connect(callback)
            slot = RevealSlot(action)
            self.reveal_slots.append(slot)
            grid.addWidget(slot, index // 3, index % 3)
        for column in range(3):
            grid.setColumnStretch(column, 1)
        content.addWidget(links)
        content.addStretch()
        layout.addWidget(about, 6)
        self._artwork = Artwork(
            "morepage_ichihime.png",
            "更多页一姬立绘占位",
            zoom=1.35,
            align_top=True,
            align_left=True,
        )
        self._artwork.follow_area(panel, self._artwork_space, offset_x=-70, offset_y=10)
        self._artwork.raise_()
        about.raise_()

    def _show_help(self):
        QMessageBox.information(self, "使用教程", "点击顶部导航浏览四个页面，也可以用 Ctrl+1 至 Ctrl+4 切换。\n\n"
                                "主页卡片可直接定位到功能页的对应入口。")

    def _show_license(self):
        try:
            license_text = (PROJECT_ROOT / "LICENSE").read_text(encoding="utf-8")
        except OSError:
            self._open(QUrl(f"{PROJECT_URL}/blob/main/LICENSE"))
            return
        dialog = QMessageBox(self)
        dialog.setWindowTitle("开源协议")
        dialog.setText("本项目使用 MIT License。")
        dialog.setDetailedText(license_text)
        dialog.exec()

    def _open(self, url):
        if not QDesktopServices.openUrl(url):
            QMessageBox.warning(self, "无法打开链接", url.toString())
