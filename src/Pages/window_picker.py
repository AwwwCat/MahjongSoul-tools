import ctypes
import sys
from ctypes import wintypes


def _user32():
    if sys.platform != "win32":
        raise OSError("窗口选择功能仅支持 Windows。")

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.IsWindow.argtypes = (wintypes.HWND,)
    user32.IsWindow.restype = wintypes.BOOL
    user32.IsWindowVisible.argtypes = (wintypes.HWND,)
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.GetWindowTextLengthW.argtypes = (wintypes.HWND,)
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    user32.GetWindowTextW.restype = ctypes.c_int
    return user32


def _window_title(user32, handle):
    length = user32.GetWindowTextLengthW(handle)
    if not length:
        return ""
    title = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(handle, title, len(title))
    return title.value


def visible_windows(excluded_handles=()):
    user32 = _user32()
    excluded = set(excluded_handles)
    found = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def collect(handle, _):
        native_handle = int(handle)
        if native_handle not in excluded and user32.IsWindowVisible(native_handle):
            title = _window_title(user32, native_handle)
            if title.strip():
                found.append((native_handle, title.strip()))
        return True

    callback = callback_type(collect)
    user32.EnumWindows.argtypes = (callback_type, wintypes.LPARAM)
    user32.EnumWindows.restype = wintypes.BOOL
    if not user32.EnumWindows(callback, 0):
        error_code = ctypes.get_last_error()
        if error_code:
            raise ctypes.WinError(error_code)
    return found


def is_window_open(handle, title):
    user32 = _user32()
    return (
        user32.IsWindow(handle)
        and user32.IsWindowVisible(handle)
        and _window_title(user32, handle).strip() == title
    )
