import ctypes
import json
import sys
from ctypes import wintypes
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = PROJECT_ROOT / "config.json"
DEFAULT_WINDOW_TITLE = "雀魂麻將 "


def configured_window_title():
    try:
        with CONFIG_PATH.open("r", encoding="utf-8") as config_file:
            config = json.load(config_file)
    except (OSError, json.JSONDecodeError):
        return DEFAULT_WINDOW_TITLE

    window = config.get("window", {}) if isinstance(config, dict) else {}
    title = window.get("title") if isinstance(window, dict) else None
    return title if isinstance(title, str) and title else DEFAULT_WINDOW_TITLE


def save_window_title(title):
    try:
        with CONFIG_PATH.open("r", encoding="utf-8") as config_file:
            config = json.load(config_file)
    except FileNotFoundError:
        config = {}
    except (OSError, json.JSONDecodeError) as error:
        raise OSError(f"无法读取配置文件 {CONFIG_PATH}: {error}") from error

    if not isinstance(config, dict):
        raise ValueError("config.json 顶层必须是对象。")
    window = config.setdefault("window", {})
    if not isinstance(window, dict):
        raise ValueError("config.json 的 window 必须是对象。")
    window["title"] = title

    try:
        with CONFIG_PATH.open("w", encoding="utf-8", newline="\n") as config_file:
            json.dump(config, config_file, ensure_ascii=False, indent=2)
            config_file.write("\n")
    except OSError as error:
        raise OSError(f"无法写入配置文件 {CONFIG_PATH}: {error}") from error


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
                found.append((native_handle, title))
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
        and _window_title(user32, handle) == title
    )


def find_window(title_fragment, excluded_handles=()):
    if not title_fragment:
        return None
    return next(
        (
            (handle, title)
            for handle, title in visible_windows(excluded_handles)
            if title_fragment in title
        ),
        None,
    )
