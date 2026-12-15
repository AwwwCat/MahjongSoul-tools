import ctypes
import sys
import warnings
from ctypes import wintypes
from dataclasses import replace
from functools import partial
from types import MappingProxyType

from PySide6.QtCore import (
    QAbstractAnimation, QEasingCurve, QParallelAnimationGroup, QPoint, QPointF, QPropertyAnimation,
    QRectF, QSequentialAnimationGroup, QSize, Qt, QTimer, Signal,
)
from PySide6.QtGui import QColor, QIcon, QKeySequence, QLinearGradient, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

if __package__ == "Pages":
    from Modules.analysis import AnalysisEngine
    from Modules.analysis.yakuman import YakumanAdvisor
    from Modules.capture import CapturePipeline, capture_interval_ms
    from Modules.control import ControlAdapter
    from Modules.control.hotkeys import GlobalHotkeys
    from Modules.state import REQUIRED
    from Modules.vision import MahjongVision
else:
    from ..Modules.analysis import AnalysisEngine
    from ..Modules.analysis.yakuman import YakumanAdvisor
    from ..Modules.capture import CapturePipeline, capture_interval_ms
    from ..Modules.control import ControlAdapter
    from ..Modules.control.hotkeys import GlobalHotkeys
    from ..Modules.state import REQUIRED
    from ..Modules.vision import MahjongVision
from .function_page import FEATURES, FunctionPage
from .home_page import HomePage
from .more_page import MorePage
from .setting_page import SettingPage
from .window_picker import activate_window
from .widgets import (
    APP_NAME,
    ART_DIR,
    THEME,
    VERSION,
    apply_tooltip_theme,
    button,
    frame,
    icon,
    label,
    layout_for,
    sakura,
    waves,
)


def _device_status(info, preference):
    names = {"cuda": "GPU", "cpu": "CPU"}
    classifier = info.get("classifier", {}).get("device")
    locations = info.get("locator_devices", {})
    devices = (classifier, locations.get("river"), locations.get("meld"))
    details = "  ·  ".join(
        f"{title} {names.get(device, fallback)}"
        for title, device, fallback in zip(("单牌", "牌河", "副露"), devices, ("模板", "轮廓", "轮廓"))
    )
    if preference == "cuda" and "cpu" in devices:
        details += "（部分或全部模型已回退到 CPU）"
    return details


class TitleBar(QWidget):
    def __init__(self, window, logo):
        super().__init__(window)
        self._drag_offset = None
        self.setFixedHeight(55)
        row = layout_for(self, QHBoxLayout, (1, 0, 1, 0), 9)
        logo_label = label("")
        logo_label.setPixmap(logo.pixmap(QSize(40, 40), 2))
        row.addWidget(logo_label)
        row.addWidget(label(APP_NAME, "titlebar"))
        row.addWidget(label(f"v{VERSION}", "version"))
        row.addStretch()
        for item in (row.itemAt(i).widget() for i in range(3)):
            item.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        for name, caption, action in (
            ("minimize", "最小化", window.showMinimized),
            ("close", "关闭", window.close),
        ):
            control = button("", name, "close" if name == "close" else "window", "#fff2f5")
            control.setFixedSize(42, 34)
            control.setToolTip(caption)
            control.setAccessibleName(caption)
            control.clicked.connect(action)
            row.addWidget(control)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            window = self.window()
            handle = window.windowHandle()
            if handle is None or not handle.startSystemMove():
                self._drag_offset = event.globalPosition().toPoint() - window.pos()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.window().move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = None
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


def animate(target, property_name, start, end, duration, curve):
    animation = QPropertyAnimation(target, property_name)
    animation.setDuration(duration)
    animation.setStartValue(start)
    animation.setEndValue(end)
    animation.setEasingCurve(curve)
    return animation


class PageHost(QWidget):
    """Run a short exit followed by a slower, staggered entrance, as in PCL."""

    page_changed = Signal(int)

    def __init__(self, pages):
        super().__init__()
        self._pages = pages
        self._current = 0
        self._requested = 0
        self._animation = None
        self._focus_target = None
        for index, page in enumerate(pages):
            page.setParent(self)
            page.setVisible(index == 0)

    def resizeEvent(self, event):
        for page in self._pages:
            page.resize(event.size())
        super().resizeEvent(event)

    def show_page(self, index, animated, focus_target=None):
        self._requested = index
        if focus_target is not None:
            self._focus_target = focus_target
        if not animated:
            if self._animation:
                self._animation.stop()
                self._clear_animation()
            self._show_requested()
            self._focus_page()
        elif self._animation is None:
            if self._current == index:
                self._focus_page()
            else:
                self._exit()

    def _slide(self, page, start, end, duration, curve):
        effect = QGraphicsOpacityEffect(page)
        effect.setOpacity(1 if start.isNull() else 0)
        page.setGraphicsEffect(effect)
        page.move(start)
        group = QParallelAnimationGroup()
        group.addAnimation(animate(page, b"pos", start, end, duration, curve))
        visible = start.isNull()
        group.addAnimation(animate(effect, b"opacity", float(visible), float(not visible),
                                   duration if visible else 155, curve))
        return group

    def _play(self, animation, finished):
        self._animation = animation
        animation.setParent(self)
        animation.finished.connect(finished)
        animation.start(QAbstractAnimation.DeletionPolicy.KeepWhenStopped)

    def _exit(self):
        page = self._pages[self._current]
        direction = 1 if self._requested > self._current else -1
        page.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        animation = self._slide(page, QPoint(), QPoint(-24 * direction, 0), 160, QEasingCurve.Type.InCubic)
        self._play(animation, self._enter)

    def _enter(self):
        previous = self._current
        self._pages[previous].hide()
        self._clear_animation()
        page = self._show_requested()
        direction = 1 if self._current >= previous else -1
        page.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        animation = self._slide(page, QPoint(58 * direction, 0), QPoint(), 420, QEasingCurve.Type.OutCubic)
        slots = [slot for slot in getattr(page, "reveal_slots", ()) if slot.isVisibleTo(page)]
        for position, slot in enumerate(slots):
            slot.offset = 18
            reveal = QSequentialAnimationGroup()
            reveal.addPause(position * 30)
            reveal.addAnimation(animate(slot, b"offset", 18, 0, 280, QEasingCurve.Type.OutCubic))
            animation.addAnimation(reveal)
        self._play(animation, self._finish)

    def _show_requested(self):
        self._pages[self._current].hide()
        self._current = self._requested
        page = self._pages[self._current]
        page.setGeometry(self.rect())
        page.show()
        self.page_changed.emit(self._current)
        return page

    def _clear_animation(self):
        self._animation.deleteLater()
        self._animation = None
        page = self._pages[self._current]
        page.setGraphicsEffect(None)
        page.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        page.move(0, 0)
        for animated_page in self._pages:
            for slot in getattr(animated_page, "reveal_slots", ()):
                slot.offset = 0

    def _finish(self):
        self._clear_animation()
        if self._current != self._requested:
            self._exit()
        else:
            self._focus_page()

    def _focus_page(self):
        if self._focus_target is not None:
            self._focus_target.setFocus(Qt.FocusReason.OtherFocusReason)
            self._focus_target = None


_WM_NCCALCSIZE = 0x0083
_GWL_STYLE = -16
_WS_CAPTION = 0x00C00000
_WS_SYSMENU = 0x00080000
_WS_MINIMIZEBOX = 0x00020000
_WS_MAXIMIZEBOX = 0x00010000
_DWMWA_WINDOW_CORNER_PREFERENCE = 33
_DWMWA_BORDER_COLOR = 34
_DWMWCP_ROUND = 2
_DWMWA_COLOR_NONE = 0xFFFFFFFE


def _enable_native_minimize(hwnd):
    """Keep Windows' caption animation while Qt paints the entire window."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetWindowLongW.argtypes = (wintypes.HWND, ctypes.c_int)
    user32.SetWindowLongW.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.LONG)
    user32.SetWindowPos.argtypes = (wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wintypes.UINT)
    style = user32.GetWindowLongW(hwnd, _GWL_STYLE)
    if not style:
        raise ctypes.WinError(ctypes.get_last_error())
    desired = (style | _WS_CAPTION | _WS_SYSMENU | _WS_MINIMIZEBOX) & ~_WS_MAXIMIZEBOX
    if style == desired:
        return
    if not user32.SetWindowLongW(hwnd, _GWL_STYLE, desired):
        raise ctypes.WinError(ctypes.get_last_error())

    # FRAMECHANGED | NOMOVE | NOSIZE | NOZORDER | NOACTIVATE
    flags = 0x0020 | 0x0002 | 0x0001 | 0x0004 | 0x0010
    if not user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, flags):
        error = ctypes.WinError(ctypes.get_last_error())
        user32.SetWindowLongW(hwnd, _GWL_STYLE, style)
        raise error

    if sys.getwindowsversion().build >= 22000:
        dwm = ctypes.WinDLL("dwmapi")
        dwm.DwmSetWindowAttribute.argtypes = (wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD)
        # Keep the same system corners on first show and restore, without a colored outline.
        for attribute, value in ((_DWMWA_WINDOW_CORNER_PREFERENCE, _DWMWCP_ROUND),
                                 (_DWMWA_BORDER_COLOR, _DWMWA_COLOR_NONE)):
            option = wintypes.DWORD(value)
            status = dwm.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(option), ctypes.sizeof(option))
            if status < 0:
                warnings.warn(f"系统未应用窗口外观属性 {attribute}（{status:#x}）。", RuntimeWarning)


class MainWindow(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setWindowTitle(APP_NAME)
        self.setStyleSheet(THEME)
        apply_tooltip_theme(QApplication.instance())
        self._background = QPixmap(str(ART_DIR / "background.png"))
        icon_path = ART_DIR / "icon.png"
        logo = QIcon(str(icon_path)) if icon_path.is_file() else icon("sakura", "#f59fb7", 40)
        self.setWindowIcon(logo)

        outer = layout_for(self, QVBoxLayout, (19, 5, 19, 19), 10)
        self._titlebar = TitleBar(self, logo)
        outer.addWidget(self._titlebar)

        navigation = frame("nav")
        navigation.setMaximumWidth(760)
        navigation.setFixedHeight(52)
        tabs = layout_for(navigation, QHBoxLayout, (4, 4, 4, 4), 5)
        self._navigation = QButtonGroup(self)
        for index, (title, name) in enumerate(
            (("主页", "home"), ("功能", "grid"), ("设置", "settings"), ("更多", "more"))
        ):
            tab = button(title, role="nav")
            tab.setCheckable(True)
            tab.setFixedHeight(42)
            self._navigation.addButton(tab, index)
            tabs.addWidget(tab, 1)
            shortcut = QShortcut(QKeySequence(f"Ctrl+{index + 1}"), self)
            shortcut.activated.connect(lambda page=index: self._navigate(page))
        self._navigation.button(0).setChecked(True)
        self._refresh_navigation()
        self._navigation.idClicked.connect(self._navigate)
        outer.addWidget(navigation, 0, Qt.AlignmentFlag.AlignRight)

        self._home = HomePage(FEATURES)
        self._capture_pipeline = None
        self._capture_target = None
        self._animations_enabled = True
        self._run_minimized = False
        self._hand_only = False
        self._functions = FunctionPage()
        self._connect_feature_controls()
        self._settings = SettingPage()
        self._vision_device = self._settings.saved_device
        self._control = ControlAdapter(settings=self._settings.control_preferences())
        self._hotkeys = GlobalHotkeys(self)
        self._hotkeys.activated.connect(self._set_mouse_enabled)
        self._settings.shortcut_recording_changed.connect(self._on_shortcut_recording_changed)
        self._settings.control_settings_apply = self._apply_control_settings
        try:
            self._apply_control_settings(self._settings.control_preferences())
        except (OSError, ValueError) as error:
            self._settings._feedback.setText(str(error))
        self._functions.feature_toggled.connect(self._update_control_features)
        self._functions.strategy_changed.connect(self._queue_analysis_update)
        self._update_control_features()
        self._host = PageHost((self._home, self._functions, self._settings, MorePage()))
        outer.addWidget(self._host, 1)

        self.setMinimumSize(1050, 690)
        self.resize(1200, 760)
        self._home.attach_artwork_layer(self)
        self._host.page_changed.connect(self._home.set_page_active)
        self._home.feature_requested.connect(self._open_feature)
        self._home.window_target_changed.connect(self._set_capture_target)
        self._home.capture_requested.connect(self._toggle_capture_pipeline)
        self._settings.preferences_saved.connect(self._apply_preferences)
        self._apply_preferences(*self._settings.preferences())
        self._setup_mouse_notifications()

    def showEvent(self, event):
        super().showEvent(event)
        if QApplication.platformName() == "windows" and not event.spontaneous():
            try:
                _enable_native_minimize(int(self.winId()))
            except OSError as error:
                warnings.warn(f"无法启用系统最小化动画，保留默认窗口行为。{error}", RuntimeWarning)

    def nativeEvent(self, event_type, message):
        if bytes(event_type) == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == _WM_NCCALCSIZE:
                # Keep the proposed rectangle as the client area, including the title bar.
                return True, 0
        return super().nativeEvent(event_type, message)

    def _connect_feature_controls(self):
        self._home.feature_toggled.connect(self._functions.set_feature_enabled)
        self._functions.feature_toggled.connect(self._home.set_feature_enabled)
        for key, *_ in FEATURES:
            self._home.set_feature_enabled(key, self._functions.feature_enabled(key))

    def _setup_mouse_notifications(self):
        self._notified_mouse_enabled = self._control.enabled
        self._tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self._tray = QSystemTrayIcon(self.windowIcon(), self)
            state = "鼠标控制已开启" if self._control.enabled else "鼠标控制已关闭"
            self._tray.setToolTip(f"{APP_NAME} · {state}")
            self._tray.activated.connect(self._on_tray_activated)
            self._tray.show()
        # Also observe cancellation inside the capture worker; tray APIs stay on the GUI thread.
        self._notification_timer = QTimer(self)
        self._notification_timer.setInterval(200)
        self._notification_timer.timeout.connect(self._sync_mouse_notification)
        self._notification_timer.start()

    def _sync_mouse_notification(self):
        enabled = self._control.enabled
        if enabled == self._notified_mouse_enabled:
            return
        self._notified_mouse_enabled = enabled
        if self._tray is None:
            return
        state = "鼠标控制已开启" if enabled else "鼠标控制已关闭"
        self._tray.setToolTip(f"{APP_NAME} · {state}")
        if not self._settings.mouse_notifications_enabled() or not QSystemTrayIcon.supportsMessages():
            return
        detail = "鼠标自动化已启用，请保持雀魂窗口在前台。" if enabled else "鼠标自动化已停止。"
        self._tray.showMessage(state, detail, QSystemTrayIcon.MessageIcon.Information, 3000)

    def _on_tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.showNormal()
            self.raise_()
            self.activateWindow()

    def resizeEvent(self, event):
        self._home.resize_artwork_layer(event.size())
        super().resizeEvent(event)

    def _refresh_navigation(self):
        for index, name in enumerate(("home", "grid", "settings", "more")):
            tab = self._navigation.button(index)
            tab.setIcon(icon(name, "#ac2349" if tab.isChecked() else "#ffedf1"))
            tab.setIconSize(QSize(22, 22))

    def _navigate(self, index, focus_target=None):
        self._navigation.button(index).setChecked(True)
        self._refresh_navigation()
        self._host.show_page(index, self._animations_enabled, focus_target)

    def _open_feature(self, key):
        self._navigate(1, self._functions.select_feature(key))

    def _set_capture_target(self, target):
        if target == self._capture_target:
            return
        self._control.set_target(target[0] if target else None)

        if self._capture_pipeline is not None:
            self._capture_pipeline.stop()
            self._capture_pipeline.wait()
            self._capture_pipeline = None
        self._home.set_capture_running(False)
        self._settings.set_device_status("")
        self._capture_target = target

    def _toggle_capture_pipeline(self, enabled):
        if not enabled:
            self._control.disable()
            if self._capture_pipeline is not None:
                self._capture_pipeline.stop()
                self._capture_pipeline.wait()
                self._capture_pipeline = None
            self._home.set_capture_running(False)
            self._settings.set_device_status("")
            return

        if self._capture_target is None:
            self._home.set_capture_running(False)
            return
        if self._capture_pipeline is not None:
            return

        try:
            activate_window(self._capture_target[0])
        except OSError as error:
            self._home.set_capture_running(False)
            self._home.set_capture_info(0, 0, str(error))
            return
        self._start_capture_pipeline(minimize=self._run_minimized)

    def _start_capture_pipeline(self, minimize=False):
        pipeline = CapturePipeline(
            self._capture_target[0],
            interval_ms=capture_interval_ms(),
            vision_factory=partial(MahjongVision, device=self._vision_device),
            vision_regions=self._vision_regions(),
            analysis=AnalysisEngine(YakumanAdvisor(self._analysis_config()), hand_only=self._hand_only),
            control=self._control,
        )
        self._capture_pipeline = pipeline
        self._settings.set_device_status("等待识别首帧…")
        pipeline.frame_processed.connect(self._on_capture_frame)
        pipeline.stage_error.connect(self._on_capture_error)
        pipeline.capture_waiting.connect(lambda message: self._home.set_capture_info(0, 0, message))
        pipeline.finished.connect(self._on_capture_finished)
        pipeline.start()
        self._home.set_capture_running(True)
        if minimize:
            self.showMinimized()

    def _vision_regions(self):
        return REQUIRED if self._hand_only else None

    def _on_capture_frame(self, update):
        state = "鼠标控制已开启" if self._control.enabled else "鼠标控制已关闭"
        control_status = getattr(update.control_result, "status", "")
        raw = getattr(update, "raw_vision_result", None)
        devices = ""
        if raw is not None and self.sender() is self._capture_pipeline:
            devices = _device_status(raw.template_bank, self._vision_device)
            self._settings.set_device_status(devices)
        self._home.set_capture_info(
            update.capture_ms, update.vision_ms,
            "\n".join(filter(None, (state, devices, getattr(update.analysis_result, "status", ""), control_status))),
        )

    def _apply_control_settings(self, settings):
        self._control.disable()
        self._hotkeys.configure(settings.enable_key, settings.disable_key)
        self._control.configure(settings)

    def _set_mouse_enabled(self, enabled):
        if self._settings.is_recording_shortcut():
            return
        if not enabled:
            self._control.disable()
            self._home.set_capture_info(0, 0, "鼠标控制已关闭")
            self._sync_mouse_notification()
            return
        if self._capture_pipeline is None or not self._capture_pipeline.isRunning():
            self._home.set_capture_info(0, 0, "请先选择雀魂窗口并启动工具，再开启鼠标控制。")
            return
        self._update_control_features()
        self._control.enable()
        self._home.set_capture_info(0, 0, "鼠标控制已开启，请将雀魂置于前台。")
        self._sync_mouse_notification()

    def _on_shortcut_recording_changed(self, recording):
        if recording:
            self._control.disable()
        try:
            self._hotkeys.set_suspended(recording)
        except (OSError, ValueError) as error:
            self._settings._feedback.setText(f"全局快捷键恢复失败，请重新保存设置：{error}")

    def _update_control_features(self, *args):
        self._control.set_decision_enabled(
            self._functions.feature_enabled("decision") or self._functions.feature_enabled("riichi")
        )
        if not args or args[0] in {"decision", "riichi"}:
            self._queue_analysis_update()

    def _analysis_config(self):
        config = self._functions.yakuman_config()
        return config if self._functions.feature_enabled("riichi") else replace(config, preferences_percent=MappingProxyType({}))

    def _queue_analysis_update(self, *_):
        if self._capture_pipeline is not None:
            self._capture_pipeline.set_analysis(AnalysisEngine(YakumanAdvisor(self._analysis_config()), hand_only=self._hand_only))

    def _on_capture_error(self, message):
        self._control.disable()
        self._home.set_capture_error(message)
        if self._capture_pipeline is not None and not self._capture_pipeline.isRunning():
            self._capture_pipeline = None
            self._settings.set_device_status("")
            self._home.set_capture_running(False)

    def _on_capture_finished(self):
        if self.sender() is self._capture_pipeline:
            self._capture_pipeline = None
            self._settings.set_device_status("")
            self._home.set_capture_running(False)

    def _apply_preferences(self, run_minimized, hand_only):
        detection_changed = hand_only != self._hand_only or self._vision_device != self._settings.saved_device
        self._vision_device = self._settings.saved_device
        self._run_minimized = run_minimized
        self._hand_only = hand_only

        if detection_changed and self._capture_pipeline is not None:
            self._capture_pipeline.stop()
            self._capture_pipeline.wait()
            self._capture_pipeline = None
            self._home.set_capture_running(False)
            if self._capture_target is not None:
                self._start_capture_pipeline()

    def closeEvent(self, event):
        self._notification_timer.stop()
        if self._tray is not None:
            self._tray.hide()
        self._control.disable()
        self._hotkeys.close()
        if self._capture_pipeline is not None:
            self._capture_pipeline.stop()
            self._capture_pipeline.wait()
            self._capture_pipeline = None
            self._home.set_capture_running(False)
        super().closeEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(self.rect())
        backdrop = QLinearGradient(rect.topLeft(), rect.bottomRight())
        backdrop.setColorAt(0, QColor("#f8c8d0"))
        backdrop.setColorAt(.49, QColor("#fff1eb"))
        backdrop.setColorAt(1, QColor("#efb2c1"))
        painter.fillRect(rect, backdrop)
        if not self._background.isNull():
            painter.drawPixmap(rect, self._background, QRectF(self._background.rect()))
        self._paint_header(painter, rect.width())

    def _paint_header(self, painter, width):
        if self._background.isNull():
            bottom = self.height()
            waves(painter, width, bottom + 20, "#eba9ba", 61)
            for x, y, radius in ((21, bottom - 26, 19), (73, bottom - 61, 10),
                                 (width - 24, bottom - 24, 19), (width - 59, bottom - 53, 11)):
                sakura(painter, x, y, radius, "#ee9ab0", "#fff1ec")
        wash = QLinearGradient(QPointF(0, 0), QPointF(0, 154))
        wash.setColorAt(0, QColor(107, 43, 66, 155))
        wash.setColorAt(.77, QColor(139, 65, 87, 112))
        wash.setColorAt(1, QColor(196, 122, 144, 0))
        painter.fillRect(QRectF(0, 0, width + 2, 154), wash)
        if self._background.isNull():
            painter.setPen(QPen(QColor(255, 219, 225, 34), 1.2))
            for x in range(0, 390, 42):
                painter.drawLine(x, 61, x, 120)
            for y in (62, 88, 114):
                painter.drawLine(0, y, 375, y)
        sakura(painter, 28, 92, 17, "#f3a3b4", "#fff0eb")
        sakura(painter, 67, 111, 8, "#efb1bd", "#fff0eb")
        sakura(painter, width - 218, 28, 18, "#f3a3b4", "#fff0eb")
        sakura(painter, width - 249, 40, 7, "#e48da5", "#fff0eb")
