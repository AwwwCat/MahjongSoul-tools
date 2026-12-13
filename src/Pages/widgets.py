from math import cos, pi, sin

from PySide6.QtCore import (
    QEvent, QEasingCurve, Property, QPoint, QPointF, QRect, QRectF, QSize, Qt, QPropertyAnimation,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QIcon,
    QLinearGradient,
    QMovie,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QComboBox,
    QFrame,
    QLabel,
    QPushButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from .config import PROJECT_ROOT, app_name, app_version

ART_DIR = PROJECT_ROOT / "resources" / "ui"
APP_NAME = app_name()
VERSION = app_version()
INK = "#572536"
ROSE = "#ad4d68"

THEME = """
QWidget { color: #572536; font-family: "Microsoft YaHei UI", "Microsoft YaHei", sans-serif; font-size: 14px; }
QLabel { background: transparent; }
QLabel[role="heading"] { font-size: 28px; font-weight: 700; color: #701c36; }
QLabel[role="subheading"] { font-size: 15px; color: #865465; }
QLabel[role="cardTitle"] { font-size: 17px; font-weight: 700; }
QLabel[role="muted"] { color: #865465; font-size: 13px; }
QLabel[role="statusValue"] { font-weight: 700; }
QLabel[role="titlebar"] { color: #fff5f6; font-size: 20px; font-weight: 700; }
QLabel[role="version"] { color: #f6d4dd; font-size: 13px; }
QFrame[role="panel"] {
    background: rgba(255, 244, 245, 90);
    border: 1px solid #fff7f7; border-radius: 24px;
}
QFrame[role="card"] {
    background: rgba(255, 252, 252, 209);
    border: 1px solid #efced5; border-radius: 16px;
}
QFrame[role="sidebar"] {
    background: rgba(255, 240, 241, 192);
    border: 1px solid #f4d6da; border-radius: 17px;
}
QFrame[role="nav"] {
    background: rgba(86, 28, 48, 95);
    border: 1px solid rgba(255, 228, 234, 76); border-radius: 19px;
}
QPushButton {
    background: #fff6f7; border: 1px solid #e9c3cd; border-radius: 11px;
    min-height: 34px; padding: 3px 14px; font-weight: 600;
}
QPushButton:hover { background: #ffe8ec; border-color: #e9a4b4; }
QPushButton:pressed { background: #ffdae3; }
QPushButton:focus { border: 1px solid #c65477; }
QPushButton[role="primary"] {
    color: white; border-color: #fff0f3;
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #e26382,stop:1 #c73763);
}
QPushButton[role="primary"]:hover { background: #cc416b; }
QPushButton[role="primary"]:pressed { background: #b93057; }
QPushButton[role="nav"] {
    background: transparent; color: #fbe8ec; min-height: 0; padding: 0 12px;
    border: 1px solid transparent; border-radius: 14px; font-size: 17px;
}
QPushButton[role="nav"]:hover { background: rgba(255, 231, 236, 45); }
QPushButton[role="nav"]:checked {
    color: #a31b40; border: 1px solid #fff0f2;
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #ffd0da,stop:0.62 #ffe2e8,stop:1 #fff3f3);
}
QPushButton[role="nav"]:focus { border-color: #ffb7ce; }
QPushButton[role="window"], QPushButton[role="close"] {
    background: transparent; border: 1px solid transparent; border-radius: 8px; padding: 0; min-height: 0;
}
QPushButton[role="window"]:hover { background: rgba(255, 234, 239, 49); }
QPushButton[role="close"]:hover { background: #b33b5c; }
QPushButton[role="window"]:focus, QPushButton[role="close"]:focus {
    border-color: transparent; background: transparent;
}
QPushButton[role="section"] {
    text-align: left; padding-left: 13px; background: transparent; border: 1px solid transparent;
    color: #754153; min-height: 0; font-size: 15px;
}
QPushButton[role="section"]:hover { background: #ffe7eb; }
QPushButton[role="section"]:checked { background: #ffc6d2; color: #9d1b3c; border-color: #fff1f3; }
QPushButton[role="section"]:focus { border-color: #d46a88; }
QPushButton[role="link"] { text-align: left; padding-left: 13px; }
QComboBox {
    min-height: 30px; min-width: 100px; padding: 0 25px 0 6px;
    background: transparent; border: none; font-size: 10pt;
}
QComboBox:hover { background: rgba(255, 232, 236, 170); }
QComboBox:focus { background: rgba(255, 232, 236, 190); }
QComboBox::drop-down {
    width: 23px; border: none; background: transparent; subcontrol-origin: padding;
    subcontrol-position: top right;
}
QComboBox QAbstractItemView {
    background: #fff7f7; selection-background-color: #fbc4d1; color: #572536; font-size: 10pt;
}
"""

TOOLTIP_THEME = """
QToolTip {
    background-color: #fff7f8;
    color: #572536;
    border: 1px solid #e3a8b6;
    border-radius: 6px;
    padding: 5px 8px;
    font-size: 13px;
}
"""


def apply_tooltip_theme(app):
    """Apply one global light theme to native Qt tooltip windows."""
    if app is not None:
        app.setStyleSheet(TOOLTIP_THEME)
    palette = QToolTip.palette()
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#fff7f8"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#572536"))
    QToolTip.setPalette(palette)
    font = QFont("Microsoft YaHei UI", 10)
    QToolTip.setFont(font)


THEME += TOOLTIP_THEME

for tone, colors in {
    "pink": ("#f8a1b0", "#dc5277", "#c53360"),
    "violet": ("#ceafd9", "#9466ad", "#85559f"),
    "peach": ("#ffd1a7", "#d98456", "#c37345"),
    "lilac": ("#d7b8e1", "#a777bc", "#9261ab"),
}.items():
    light, dark, hover = colors
    THEME += f"""
    QPushButton[tone="{tone}"] {{
        padding: 0; border: 2px solid #fff0f2; border-radius: 18px;
        background: qlineargradient(x1:0,y1:0,x2:0.3,y2:1,stop:0 {light},stop:0.42 {dark},stop:1 {hover});
    }}
    QPushButton[tone="{tone}"]:hover {{ border-color: #ffffff; background: {dark}; }}
    QPushButton[tone="{tone}"]:pressed {{ background: {hover}; }}
    QPushButton[tone="{tone}"]:focus {{ border-color: #7a2b54; }}
    """


def label(text, role=""):
    widget = QLabel(text)
    widget.setProperty("role", role)
    return widget


def frame(role):
    widget = PanelFrame() if role == "panel" else QFrame()
    widget.setProperty("role", role)
    if role == "card":
        widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        widget.setObjectName("cardSurface")
        widget.setStyleSheet(
            "QFrame#cardSurface { background-color: rgba(255, 252, 252, 225); "
            "border: 1px solid #efced5; border-radius: 16px; } "
            "QFrame#cardSurface[locked=\"true\"] { "
            "background-color: rgba(104, 80, 89, 72); border-color: #c6aab2; } "
            "QFrame#cardSurface[locked=\"true\"] QLabel { color: #806b72; }"
        )
    return widget


class PanelFrame(QFrame):
    def __init__(self):
        super().__init__()
        self._background = QPixmap(str(ART_DIR / "panel-background.png"))
        self._scaled_background = QPixmap()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def resizeEvent(self, event):
        if not self._background.isNull():
            self._scaled_background = self._background.scaled(
                event.size(),
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
        super().resizeEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._scaled_background.isNull():
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        inset = 1.0
        rect = QRectF(self.rect()).adjusted(inset, inset, -inset, -inset)
        path = QPainterPath()
        path.addRoundedRect(rect, 23, 23)
        painter.setClipPath(path)
        source = QRectF(0, 0, rect.width(), rect.height())
        source.moveCenter(QPointF(
            self._scaled_background.width() / 2,
            self._scaled_background.height() / 2,
        ))
        painter.setOpacity(0.82)
        painter.drawPixmap(rect, self._scaled_background, source)
        painter.setOpacity(1.0)
        painter.setClipping(False)
        painter.setPen(QPen(QColor("#fff7f7"), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)


def layout_for(widget, layout_type, margins=(0, 0, 0, 0), spacing=0):
    layout = layout_type(widget)
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    return layout


def heading(title, subtitle):
    widget = QWidget()
    layout = layout_for(widget, QVBoxLayout, spacing=4)
    layout.addWidget(label(title, "heading"))
    layout.addWidget(label(subtitle, "subheading"))
    return widget


def sakura(painter, x, y, radius, color, center):
    painter.save()
    painter.translate(x, y)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color))
    for petal in range(5):
        painter.save()
        painter.rotate(petal * 72)
        painter.drawEllipse(QRectF(-radius * .34, -radius, radius * .68, radius * .79))
        painter.restore()
    painter.setBrush(QColor(center))
    painter.drawEllipse(QPointF(0, 0), radius * .23, radius * .23)
    painter.restore()


def waves(painter, width, bottom, color, radius=51):
    painter.save()
    painter.setPen(QPen(QColor(color), 1.35))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for row in range(3):
        y = bottom - row * radius * .46
        for x in range(-radius + (row % 2) * radius, int(width) + radius, radius * 2):
            for scale in (.45, .71, 1):
                r = radius * scale
                painter.drawArc(QRectF(x - r, y - r, 2 * r, 2 * r), 0, 180 * 16)
    painter.restore()


def icon(name, color=ROSE, size=24):
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / 24, size / 24)
    painter.setPen(QPen(QColor(color), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                        Qt.PenJoinStyle.RoundJoin))

    def line(*points):
        path = QPainterPath(QPointF(*points[0]))
        for point in points[1:]:
            path.lineTo(QPointF(*point))
        painter.drawPath(path)

    def box(x, y, w, h, radius=1.5):
        painter.drawRoundedRect(QRectF(x, y, w, h), radius, radius)

    def circle(x, y, r):
        painter.drawEllipse(QPointF(x, y), r, r)

    if name == "home":
        line((3, 11), (12, 3), (21, 11))
        line((5.5, 9), (5.5, 21), (10, 21), (10, 15), (14, 15), (14, 21), (18.5, 21), (18.5, 9))
    elif name in {"grid", "keyboard"}:
        if name == "keyboard":
            box(2.5, 5, 19, 14, 3)
        for x in (6, 14) if name == "grid" else (6, 11, 16):
            for y in (6, 14) if name == "grid" else (9, 13):
                box(x - 1.6, y - 1.6, 6 if name == "grid" else 2, 6 if name == "grid" else 2, 1)
    elif name == "settings":
        circle(12, 12, 6)
        circle(12, 12, 2.1)
        for step in range(8):
            a = step * pi / 4
            line((12 + 6 * cos(a), 12 + 6 * sin(a)), (12 + 9 * cos(a), 12 + 9 * sin(a)))
    elif name in {"more", "info"}:
        circle(12, 12, 9)
        if name == "more":
            for x in (8, 12, 16):
                circle(x, 12, .45)
        else:
            line((12, 11), (12, 16))
            circle(12, 8, .45)
    elif name in {"minimize", "close", "arrow", "check"}:
        if name == "minimize":
            line((5, 12), (19, 12))
        elif name == "close":
            line((6, 6), (18, 18))
            line((18, 6), (6, 18))
        elif name == "arrow":
            line((9, 6), (15, 12), (9, 18))
        else:
            line((5, 12), (10, 17), (19, 7))
    elif name == "bars":
        for x, height in ((4, 7), (10, 12), (16, 17)):
            box(x, 21 - height, 3.5, height, 1)
    elif name == "crown":
        line((3, 7), (8, 12), (12, 5), (16, 12), (21, 7), (19, 18), (5, 18), (3, 7))
        line((6, 21), (18, 21))
    elif name == "shield":
        line((12, 3), (20, 6), (19, 15), (16, 19), (12, 22), (8, 19), (5, 15), (4, 6), (12, 3))
        line((12, 8), (12, 13))
        circle(12, 16, .5)
    elif name == "sakura":
        sakura(painter, 12, 12, 10, color, "#fff4f5")
    elif name in {"spark", "assist"}:
        line((3, 11), (9, 9), (11, 3), (13, 9), (19, 11), (13, 13), (11, 19), (9, 13), (3, 11))
        line((18, 18), (22, 18))
        line((20, 16), (20, 20))
    elif name in {"book", "file"}:
        if name == "book":
            line((12, 7), (8, 5), (3, 5), (3, 18), (8, 18), (12, 20),
                 (16, 18), (21, 18), (21, 5), (16, 5), (12, 7), (12, 20))
        else:
            box(5, 3, 14, 18, 2)
            line((8, 9), (16, 9))
            line((8, 13), (16, 13))
            line((8, 17), (13, 17))
    elif name in {"mail", "folder"}:
        box(3, 6, 18, 13, 2)
        if name == "mail":
            line((4, 8), (12, 14), (20, 8))
        else:
            line((4, 6), (4, 4), (10, 4), (12, 6))
    elif name == "user":
        circle(12, 7.5, 3.5)
        painter.drawArc(QRectF(4, 13, 16, 15), 0, 180 * 16)
    else:
        box(6, 3, 12, 18, 3)
        circle(12, 9, 1)
        circle(12, 15, 1)
    painter.end()
    return QIcon(pixmap)


def icon_label(name, color=ROSE, size=24):
    widget = QLabel()
    widget.setFixedSize(size, size)
    widget.setPixmap(icon(name, color, size).pixmap(QSize(size, size), 2))
    return widget


def button(text, name=None, role="", color=ROSE):
    widget = QPushButton(text)
    widget.setProperty("role", role)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if name:
        widget.setIcon(icon(name, color))
        widget.setIconSize(QSize(21, 21))
    return widget


def sidebar(entries):
    widget = frame("sidebar")
    widget.setFixedWidth(204)
    layout = layout_for(widget, QVBoxLayout, (12, 13, 12, 13), 7)
    group = QButtonGroup(widget)
    for index, (title, name) in enumerate(entries):
        item = button(title, name, "section")
        item.setFixedHeight(49)
        item.setCheckable(True)
        group.addButton(item, index)
        layout.addWidget(item)
    group.button(0).setChecked(True)
    layout.addStretch()
    return widget, group


class Toggle(QAbstractButton):
    def __init__(self, name):
        super().__init__()
        self.setCheckable(True)
        self.setAccessibleName(name)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(58, 29)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        painter.setPen(QPen(QColor("#96284d" if self.hasFocus() else "#fff9fa"), 1.4))
        painter.setBrush(QColor("#d94770" if self.isChecked() else "#cba9b4"))
        painter.drawRoundedRect(track, 12.5, 12.5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(QPointF(43 if self.isChecked() else 15, 14.5), 9.3, 9.3)


class LanguageComboBox(QComboBox):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._arrow_offset = 0.0
        self._arrow_animation = QPropertyAnimation(self, b"arrowOffset", self)
        self._arrow_animation.setDuration(180)
        self._arrow_animation.setEasingCurve(QEasingCurve.Type.OutCubic)

    def showPopup(self):
        super().showPopup()
        self._animate_arrow()

    def hidePopup(self):
        super().hidePopup()
        self._animate_arrow()

    def _animate_arrow(self):
        self._arrow_animation.stop()
        self._arrow_animation.setStartValue(self._arrow_offset)
        self._arrow_animation.setKeyValueAt(0.55, self._arrow_offset + 2)
        self._arrow_animation.setEndValue(0.0)
        self._arrow_animation.start()

    @Property(float)
    def arrowOffset(self):
        return self._arrow_offset

    @arrowOffset.setter
    def arrowOffset(self, value):
        self._arrow_offset = value
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        text_rect = QRect(self.rect()).adjusted(6, 0, -25, 0)
        text = QFontMetrics(self.font()).elidedText(
            self.currentText(), Qt.TextElideMode.ElideRight, text_rect.width()
        )
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)

        center_x = self.width() - 13
        center_y = self.height() // 2 + round(self._arrow_offset)
        painter.setPen(QPen(QColor(ROSE), 1.8, Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawLine(QPoint(center_x - 4, center_y - 1), QPoint(center_x, center_y + 3))
        painter.drawLine(QPoint(center_x, center_y + 3), QPoint(center_x + 4, center_y - 1))


class RevealSlot(QWidget):
    """Keep a card's layout space during its short entrance animation."""

    def __init__(self, content):
        super().__init__()
        self._content = content
        self._offset = 0
        self.setSizePolicy(content.sizePolicy())
        content.setParent(self)

    def sizeHint(self):
        return self._content.sizeHint()

    def minimumSizeHint(self):
        return self._content.minimumSizeHint().expandedTo(self._content.minimumSize())

    def resizeEvent(self, event):
        self._content.resize(event.size())
        super().resizeEvent(event)

    @Property(int)
    def offset(self):
        return self._offset

    @offset.setter
    def offset(self, value):
        self._offset = value
        self._content.move(0, value)


class Artwork(QWidget):
    """Load optional replacement art from resources/ui, with a painted fallback."""

    def __init__(
        self,
        filename,
        placeholder,
        *alternatives,
        zoom=1.0,
        align_top=False,
        align_left=False,
        fit_width_ratio=None,
        fit_height_ratio=None,
        offset_x=0,
        offset_y=0,
    ):
        super().__init__()
        self._label = placeholder
        self._image = QPixmap()
        self._movie = None
        self._zoom = zoom
        self._align_top = align_top
        self._align_left = align_left
        self._fit_width_ratio = fit_width_ratio
        self._fit_height_ratio = fit_height_ratio
        self._offset_x = offset_x
        self._offset_y = offset_y
        self._tracked_panel = None
        self._tracked_area = None
        if placeholder is not None:
            self.setAccessibleName(placeholder)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        for filename in (filename, *alternatives):
            path = ART_DIR / filename
            if not path.is_file():
                continue
            if path.suffix.lower() == ".gif":
                movie = QMovie(str(path))
                if movie.isValid():
                    self._movie = movie
                    movie.setParent(self)
                    movie.frameChanged.connect(self.update)
                    break
            elif self._image.load(str(path)):
                break

    def follow_area(self, panel, area, offset_x=0, offset_y=0):
        self._tracked_panel = panel
        self._tracked_area = area
        self._tracked_offset = QPointF(offset_x, offset_y)
        self.setParent(panel)
        panel.installEventFilter(self)
        area.installEventFilter(self)
        self._sync_area()

    def eventFilter(self, watched, event):
        if watched in (self._tracked_panel, self._tracked_area) and event.type() in (
            QEvent.Type.Resize,
            QEvent.Type.Move,
        ):
            self._sync_area()
        return super().eventFilter(watched, event)

    def _sync_area(self):
        panel = self._tracked_panel
        area = self._tracked_area
        if panel is None or area is None:
            return

        self.setGeometry(panel.rect())
        origin = area.mapTo(panel, QPoint())
        self._fit_width_ratio = area.width() / max(1, panel.width())
        self._fit_height_ratio = area.height() / max(1, panel.height())
        self._offset_x = float(origin.x())
        self._offset_y = float(origin.y())
        if not self._align_left:
            self._offset_x += (area.width() - panel.width()) / 2
        if not self._align_top:
            self._offset_y += (area.height() - panel.height()) / 2
        self._offset_x += self._tracked_offset.x()
        self._offset_y += self._tracked_offset.y()
        self.update()

    def showEvent(self, event):
        if self._movie:
            if self._movie.state() == QMovie.MovieState.NotRunning:
                self._movie.start()
            else:
                self._movie.setPaused(False)
        super().showEvent(event)

    def hideEvent(self, event):
        if self._movie:
            self._movie.setPaused(True)
        super().hideEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        art = self._movie.currentPixmap() if self._movie else self._image
        rect = QRectF(self.rect())
        if not art.isNull():
            fit_size = rect.size()
            if self._fit_width_ratio is not None:
                fit_size.setWidth(round(rect.width() * self._fit_width_ratio))
            if self._fit_height_ratio is not None:
                fit_size.setHeight(round(rect.height() * self._fit_height_ratio))
            size = art.deviceIndependentSize().scaled(fit_size, Qt.AspectRatioMode.KeepAspectRatio)
            size *= self._zoom
            target = QRectF(QPointF(), size)
            if self._align_top:
                target.moveTop(rect.top())
                if not self._align_left:
                    target.moveCenter(QPointF(rect.center().x(), target.center().y()))
            elif self._align_left:
                target.moveLeft(rect.left())
            else:
                target.moveCenter(rect.center())
            target.translate(self._offset_x, self._offset_y)
            painter.drawPixmap(target, art, QRectF(art.rect()))
            return

        if self._label is None:
            return

        rect.adjust(1, 1, -1, -1)
        outline = QPainterPath()
        outline.addRoundedRect(rect, 24, 24)
        painter.setClipPath(outline)
        fill = QLinearGradient(rect.topLeft(), rect.bottomRight())
        fill.setColorAt(0, QColor("#fff3f0"))
        fill.setColorAt(1, QColor("#f2bbc9"))
        painter.fillRect(rect, fill)
        center = rect.center()
        radius = min(rect.width(), rect.height()) * .34
        painter.setPen(QPen(QColor("#efb2c2"), 1.4))
        painter.setBrush(QColor(255, 247, 246, 127))
        painter.drawEllipse(center, radius, radius)
        painter.drawEllipse(center, radius + 7, radius + 7)
        waves(painter, rect.width(), rect.bottom() + 20, "#edabbc", 45)
        for x, y, size in ((.16, .23, 22), (.22, .15, 10), (.76, .23, 13), (.84, .65, 20), (.69, .72, 10)):
            sakura(painter, rect.width() * x, rect.height() * y, size, "#f3a5b9", "#fff2ed")
        sakura(painter, center.x(), center.y() - 20, 22, "#d9829b", "#fff2ed")
        painter.setPen(QColor("#895169"))
        painter.drawText(rect.translated(0, 20), Qt.AlignmentFlag.AlignCenter, self._label)
        painter.setClipping(False)
        painter.setPen(QPen(QColor("#fff9f6"), 1.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(outline)
