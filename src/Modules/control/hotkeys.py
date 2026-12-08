import ctypes
from ctypes import wintypes
import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal
from PySide6.QtWidgets import QApplication

from .config import parse_hotkey


class _Filter(QAbstractNativeEventFilter):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            msg = ctypes.cast(int(message), ctypes.POINTER(wintypes.MSG)).contents
            if (
                msg.message == 0x0312 and msg.wParam in self.owner.ids
                and self.owner._registered and not self.owner._suspended and not self.owner._closed
            ):
                self.owner.activated.emit(msg.wParam == self.owner.ids[0])
                return True, 0
        return False, 0


class GlobalHotkeys(QObject):
    activated = Signal(bool)
    ids = (0x5A10, 0x5A11)

    def __init__(self, parent=None, *, api=None):
        super().__init__(parent)
        if api is None and sys.platform != "win32":
            raise OSError("全局快捷键仅支持 Windows。")
        self.api = api or ctypes.WinDLL("user32", use_last_error=True)
        if api is None:
            self.api.RegisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
            self.api.RegisterHotKey.restype = wintypes.BOOL
            self.api.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)
            self.api.UnregisterHotKey.restype = wintypes.BOOL
        self._registered = ()
        self._suspended = False
        self._closed = False
        self._filter = _Filter(self)
        QApplication.instance().installNativeEventFilter(self._filter)

    def _register(self, keys):
        registered = []
        for identifier, (modifiers, vk) in zip(self.ids, keys):
            if not self.api.RegisterHotKey(None, identifier, modifiers | 0x4000, vk):
                for previous in registered:
                    self.api.UnregisterHotKey(None, previous)
                raise OSError("全局快捷键已被占用，或系统无法注册，请换一个组合。")
            registered.append(identifier)

    def configure(self, enable_key, disable_key):
        if self._closed:
            raise ValueError("全局快捷键已关闭。")
        keys = (parse_hotkey(enable_key), parse_hotkey(disable_key))
        if keys[0] == keys[1]:
            raise ValueError("开启与关闭快捷键不能相同。")
        if self._suspended:
            self._registered = keys
            return
        previous = self._registered
        for identifier in self.ids:
            self.api.UnregisterHotKey(None, identifier)
        self._registered = ()
        try:
            self._register(keys)
        except OSError:
            if previous:
                self._register(previous)
                self._registered = previous
            raise
        self._registered = keys

    def set_suspended(self, suspended):
        if self._closed or self._suspended == suspended:
            return
        if suspended:
            for identifier in self.ids:
                self.api.UnregisterHotKey(None, identifier)
            self._suspended = True
        else:
            if self._registered:
                try:
                    self._register(self._registered)
                except OSError:
                    self._registered = ()
                    self._suspended = False
                    raise
            self._suspended = False

    def close(self):
        for identifier in self.ids:
            self.api.UnregisterHotKey(None, identifier)
        self._registered = ()
        self._closed = True
        app = QApplication.instance()
        if app is not None:
            app.removeNativeEventFilter(self._filter)
