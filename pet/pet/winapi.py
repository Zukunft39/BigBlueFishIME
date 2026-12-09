"""少量 Windows 接口：高精度计时、全屏检测。"""
import ctypes
from ctypes import wintypes

_u = ctypes.windll.user32
_u.GetForegroundWindow.restype = wintypes.HWND
_u.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
_u.MonitorFromWindow.restype = wintypes.HMONITOR
_u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]


class _MI(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("mon", wintypes.RECT),
                ("work", wintypes.RECT), ("flags", wintypes.DWORD)]


_u.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MI)]


def timer_1ms(on: bool):
    w = ctypes.windll.winmm
    (w.timeBeginPeriod if on else w.timeEndPeriod)(1)


def fullscreen_active() -> bool:
    """前台窗口是否铺满整块屏（桌面和任务栏不算）。只看大小和类名，不读内容。"""
    h = _u.GetForegroundWindow()
    if not h:
        return False
    name = ctypes.create_unicode_buffer(64)
    _u.GetClassNameW(h, name, 64)
    if name.value in ("Progman", "WorkerW", "Shell_TrayWnd", "XamlExplorerHostIslandWindow"):
        return False
    r, mi = wintypes.RECT(), _MI()
    mi.cb = ctypes.sizeof(mi)
    if not _u.GetWindowRect(h, ctypes.byref(r)):
        return False
    if not _u.GetMonitorInfoW(_u.MonitorFromWindow(h, 2), ctypes.byref(mi)):
        return False
    m = mi.mon
    return r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom
