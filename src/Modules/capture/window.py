import ctypes
import sys
from ctypes import wintypes
from dataclasses import dataclass
from datetime import datetime, timezone
from time import perf_counter_ns

import numpy as np


class CaptureError(RuntimeError):
    pass


class CapturePending(CaptureError):
    """The game is presenting a blank loading frame; no image may be acted on."""


@dataclass(frozen=True)
class CapturedFrame:
    hwnd: int
    title: str
    captured_at: str
    capture_ms: float
    pixels: np.ndarray


class _BitmapInfoHeader(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD),
        ("width", wintypes.LONG),
        ("height", wintypes.LONG),
        ("planes", wintypes.WORD),
        ("bit_count", wintypes.WORD),
        ("compression", wintypes.DWORD),
        ("image_size", wintypes.DWORD),
        ("x_pixels_per_meter", wintypes.LONG),
        ("y_pixels_per_meter", wintypes.LONG),
        ("colors_used", wintypes.DWORD),
        ("colors_important", wintypes.DWORD),
    ]


class _RgbQuad(ctypes.Structure):
    _fields_ = [
        ("blue", ctypes.c_ubyte),
        ("green", ctypes.c_ubyte),
        ("red", ctypes.c_ubyte),
        ("reserved", ctypes.c_ubyte),
    ]


class _BitmapInfo(ctypes.Structure):
    _fields_ = [("header", _BitmapInfoHeader), ("colors", _RgbQuad * 1)]


class WindowCapture:
    """Capture a window's client area with Win32 PrintWindow."""

    def __init__(self, hwnd: int):
        if sys.platform != "win32":
            raise CaptureError("窗口截图仅支持 Windows。")

        self.hwnd = int(hwnd)
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
        self._configure_apis()

    def _configure_apis(self):
        self._user32.IsWindow.argtypes = (wintypes.HWND,)
        self._user32.IsWindow.restype = wintypes.BOOL
        self._user32.IsWindowVisible.argtypes = (wintypes.HWND,)
        self._user32.IsWindowVisible.restype = wintypes.BOOL
        self._user32.IsIconic.argtypes = (wintypes.HWND,)
        self._user32.IsIconic.restype = wintypes.BOOL
        self._user32.GetClientRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
        self._user32.GetClientRect.restype = wintypes.BOOL
        self._user32.GetWindowTextLengthW.argtypes = (wintypes.HWND,)
        self._user32.GetWindowTextLengthW.restype = ctypes.c_int
        self._user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
        self._user32.GetWindowTextW.restype = ctypes.c_int
        self._user32.GetDC.argtypes = (wintypes.HWND,)
        self._user32.GetDC.restype = ctypes.c_void_p
        self._user32.ReleaseDC.argtypes = (wintypes.HWND, ctypes.c_void_p)
        self._user32.ReleaseDC.restype = ctypes.c_int
        self._user32.PrintWindow.argtypes = (wintypes.HWND, ctypes.c_void_p, wintypes.UINT)
        self._user32.PrintWindow.restype = wintypes.BOOL

        self._gdi32.CreateCompatibleDC.argtypes = (ctypes.c_void_p,)
        self._gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
        self._gdi32.CreateCompatibleBitmap.argtypes = (
            ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
        )
        self._gdi32.CreateCompatibleBitmap.restype = ctypes.c_void_p
        self._gdi32.SelectObject.argtypes = (ctypes.c_void_p, ctypes.c_void_p)
        self._gdi32.SelectObject.restype = ctypes.c_void_p
        self._gdi32.DeleteObject.argtypes = (ctypes.c_void_p,)
        self._gdi32.DeleteDC.argtypes = (ctypes.c_void_p,)
        self._gdi32.GetDIBits.argtypes = (
            ctypes.c_void_p,
            ctypes.c_void_p,
            wintypes.UINT,
            wintypes.UINT,
            ctypes.c_void_p,
            ctypes.POINTER(_BitmapInfo),
            wintypes.UINT,
        )
        self._gdi32.GetDIBits.restype = ctypes.c_int

    def capture(self) -> CapturedFrame:
        started = perf_counter_ns()
        if not self._user32.IsWindow(self.hwnd) or not self._user32.IsWindowVisible(self.hwnd):
            raise CaptureError("目标窗口已关闭或不可见。")
        if self._user32.IsIconic(self.hwnd):
            raise CaptureError("目标窗口已最小化。")

        client = wintypes.RECT()
        if not self._user32.GetClientRect(self.hwnd, ctypes.byref(client)):
            raise self._win_error("无法读取窗口客户区")
        width, height = client.right - client.left, client.bottom - client.top
        if width < 64 or height < 64:
            raise CaptureError(f"目标窗口客户区尺寸无效：{width} × {height}。")

        title_length = self._user32.GetWindowTextLengthW(self.hwnd)
        title_buffer = ctypes.create_unicode_buffer(title_length + 1)
        self._user32.GetWindowTextW(self.hwnd, title_buffer, len(title_buffer))

        window_dc = self._user32.GetDC(self.hwnd)
        if not window_dc:
            raise self._win_error("无法获取窗口设备上下文")
        memory_dc = None
        bitmap = None
        previous_bitmap = None
        try:
            memory_dc = self._gdi32.CreateCompatibleDC(window_dc)
            bitmap = self._gdi32.CreateCompatibleBitmap(window_dc, width, height)
            if not memory_dc or not bitmap:
                raise self._win_error("无法创建截图缓冲区")
            previous_bitmap = self._gdi32.SelectObject(memory_dc, bitmap)
            if not previous_bitmap:
                raise self._win_error("无法选择截图缓冲区")

            flags = 0x00000001 | 0x00000002
            if not self._user32.PrintWindow(self.hwnd, memory_dc, flags):
                raise self._win_error("PrintWindow 截图失败")

            info = _BitmapInfo()
            info.header.size = ctypes.sizeof(_BitmapInfoHeader)
            info.header.width = width
            info.header.height = -height
            info.header.planes = 1
            info.header.bit_count = 32
            info.header.compression = 0
            pixels = (ctypes.c_ubyte * (width * height * 4))()
            copied = self._gdi32.GetDIBits(
                memory_dc,
                bitmap,
                0,
                height,
                pixels,
                ctypes.byref(info),
                0,
            )
            if copied != height:
                raise self._win_error("无法读取截图像素")

            bgra = np.frombuffer(pixels, dtype=np.uint8).reshape(height, width, 4)
            image = np.ascontiguousarray(bgra[:, :, :3])
            if int(image.max()) < 16:
                raise CapturePending("窗口画面暂时为空，等待加载或切场完成。")
        finally:
            if previous_bitmap:
                self._gdi32.SelectObject(memory_dc, previous_bitmap)
            if bitmap:
                self._gdi32.DeleteObject(bitmap)
            if memory_dc:
                self._gdi32.DeleteDC(memory_dc)
            self._user32.ReleaseDC(self.hwnd, window_dc)

        return CapturedFrame(
            hwnd=self.hwnd,
            title=title_buffer.value,
            captured_at=datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            capture_ms=(perf_counter_ns() - started) / 1_000_000,
            pixels=image,
        )

    @staticmethod
    def _win_error(message):
        error = ctypes.get_last_error()
        if error:
            return CaptureError(f"{message}（Win32 错误 {error}）。")
        return CaptureError(f"{message}。")
