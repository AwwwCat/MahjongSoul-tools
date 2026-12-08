import ctypes
from ctypes import wintypes
import sys


class WindowTarget:
    """Translate screenshot client coordinates, checking focus and occlusion."""

    def __init__(self, hwnd):
        if sys.platform != "win32":
            raise OSError("鼠标窗口控制仅支持 Windows。")
        self.hwnd = int(hwnd)
        self.api = ctypes.WinDLL("user32", use_last_error=True)
        for name in ("IsWindow", "IsWindowVisible", "IsIconic"):
            fn = getattr(self.api, name)
            fn.argtypes = (wintypes.HWND,)
            fn.restype = wintypes.BOOL
        self.api.GetForegroundWindow.restype = wintypes.HWND
        self.api.GetAncestor.argtypes = (wintypes.HWND, wintypes.UINT)
        self.api.GetAncestor.restype = wintypes.HWND
        self.api.GetClientRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
        self.api.GetClientRect.restype = wintypes.BOOL
        self.api.ClientToScreen.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.POINT))
        self.api.ClientToScreen.restype = wintypes.BOOL
        self.api.WindowFromPoint.argtypes = (wintypes.POINT,)
        self.api.WindowFromPoint.restype = wintypes.HWND

    def bounds(self):
        if not self.api.IsWindow(self.hwnd) or not self.api.IsWindowVisible(self.hwnd) or self.api.IsIconic(self.hwnd):
            raise OSError("雀魂窗口不可见或已最小化，鼠标动作已停止。")
        if self.api.GetAncestor(self.api.GetForegroundWindow(), 2) != self.api.GetAncestor(self.hwnd, 2):
            raise OSError("雀魂窗口不在前台，未执行鼠标操作。")
        rect, origin = wintypes.RECT(), wintypes.POINT(0, 0)
        if not self.api.GetClientRect(self.hwnd, ctypes.byref(rect)) or not self.api.ClientToScreen(self.hwnd, ctypes.byref(origin)):
            raise OSError("无法读取雀魂窗口坐标。")
        return origin.x, origin.y, rect.right - rect.left, rect.bottom - rect.top

    def check_point(self, point):
        hit = self.api.WindowFromPoint(wintypes.POINT(*point))
        if not hit or self.api.GetAncestor(hit, 2) != self.api.GetAncestor(self.hwnd, 2):
            raise OSError("点击位置被其他窗口遮挡，鼠标动作已停止。")
