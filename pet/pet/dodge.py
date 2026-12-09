"""给候选窗让路：只看候选窗在哪、有多大，不读里面的内容。"""
import ctypes
from ctypes import wintypes

from PySide6.QtCore import QPoint, QRect
from PySide6.QtGui import QGuiApplication

from .paths import CANDIDATE_WINDOW_CLASS

CLASS = CANDIDATE_WINDOW_CLASS
GAP = 6

_u = ctypes.WinDLL("user32")
_u.FindWindowExW.restype = wintypes.HWND
_u.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
_u.IsWindowVisible.argtypes = [wintypes.HWND]
_u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]


def to_logical(left, top, right, bottom) -> QRect:
    """系统给的是物理像素，Qt 用逻辑像素；每块屏的缩放可以不同，按左上角所在的那块换算。"""
    for s in QGuiApplication.screens():
        g, d = s.geometry(), s.devicePixelRatio()
        if g.left() <= left < g.left() + g.width() * d and g.top() <= top < g.top() + g.height() * d:
            break
    else:
        s = QGuiApplication.primaryScreen()
        g, d = s.geometry(), s.devicePixelRatio()
    return QRect(round(g.left() + (left - g.left()) / d), round(g.top() + (top - g.top()) / d),
                 round((right - left) / d), round((bottom - top) / d))


def candidate_rect() -> QRect | None:
    h = None
    while h := _u.FindWindowExW(None, h, CLASS, None):
        r = wintypes.RECT()
        if _u.IsWindowVisible(h) and _u.GetWindowRect(h, ctypes.byref(r)) and r.right - r.left > 4 and r.bottom - r.top > 4:
            return to_logical(r.left, r.top, r.right, r.bottom)
    return None


def body(g: QRect) -> QRect:
    """窗口两侧是留给大动作的透明边，人物只占中间。"""
    x, y = round(g.width() * 0.2), round(g.height() * 0.05)
    return g.adjusted(x, y, -x, 0)


def escape(home: QRect, cand: QRect, area: QRect) -> QPoint | None:
    """从原位挪多远能躲开，取最近的；人物要整个留在屏幕里。躲不开返回 None，原地不动。"""
    b = body(home)
    c = cand.adjusted(-GAP, -GAP, GAP, GAP)
    if not b.intersects(c):
        return QPoint(0, 0)
    moves = [QPoint(c.left() - b.right() - 1, 0), QPoint(c.right() - b.left() + 1, 0),
             QPoint(0, c.top() - b.bottom() - 1), QPoint(0, c.bottom() - b.top() + 1)]
    ok = [m for m in moves if area.contains(b.translated(m))]
    return min(ok, key=lambda m: m.manhattanLength(), default=None)
