"""全局快捷键，以及取得别的软件里选中的文字。"""
import ctypes
import threading
import time
from ctypes import wintypes

from PySide6.QtCore import QMimeData, QObject, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QImage

_u = ctypes.WinDLL("user32", use_last_error=True)
_k = ctypes.WinDLL("kernel32", use_last_error=True)
_u.GetAsyncKeyState.restype = ctypes.c_short
MODS = {"ctrl": 2, "alt": 1, "shift": 4, "win": 8}
FKEYS = {f"f{n}": 0x6F + n for n in range(1, 12)}  # F12 归调试器，注册不了
VK_CONTROL, VK_MENU, VK_SHIFT, VK_LWIN, VK_RWIN, VK_INSERT = 0x11, 0x12, 0x10, 0x5B, 0x5C, 0x2D


def parse_combo(combo: str) -> tuple[int, int]:
    """返回 (修饰键, 键码)。字母数字必须带 Ctrl / Alt / Win，不然会把这个字从所有软件里抢走；功能键可以单用。"""
    *mods, key = combo.lower().split("+")
    mod = 0
    for m in mods:
        mod |= MODS[m]
    if key in FKEYS:
        return mod, FKEYS[key]
    if not mod & (MODS["ctrl"] | MODS["alt"] | MODS["win"]):
        raise ValueError(combo)
    if key == "`":
        return mod, 0xC0
    if len(key) == 1 and key.isascii() and key.isalnum():
        return mod, ord(key.upper())
    raise ValueError(combo)


class Hotkey(QObject):
    """单独一个线程等热键，不占界面线程。注册成没成看 `ok`。"""
    pressed = Signal()

    def __init__(self, combo: str):
        super().__init__()
        self.mod, self.vk = parse_combo(combo)
        self.tid, self.ok = 0, False
        self._ready = threading.Event()
        self.thread_ = threading.Thread(target=self._loop, daemon=True, name="hotkey")
        self.thread_.start()
        self._ready.wait(2)

    def _loop(self):
        msg = wintypes.MSG()
        _u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)  # 先让系统建好消息队列，stop 才叫得停
        self.tid = _k.GetCurrentThreadId()
        self.ok = bool(_u.RegisterHotKey(None, 1, self.mod | 0x4000, self.vk))  # 按住不重复
        self._ready.set()
        if not self.ok:
            return
        while _u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x312:
                if self.mod & MODS["alt"] and not self.mod & MODS["ctrl"]:
                    _send_dummy()
                self.pressed.emit()
        _u.UnregisterHotKey(None, 1)

    def stop(self):
        """停下并等它真的注销，同一个组合才能马上再注册。"""
        if self.thread_.is_alive():
            _u.PostThreadMessageW(self.tid, 0x12, 0, 0)
            self.thread_.join(1)


class _KI(ctypes.Structure):
    _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]


class _IN(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", _KI), ("pad", ctypes.c_byte * 32)]
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def _send_dummy():
    """只按 Alt 的组合：软件只看到 Alt 按下又松开，会跳去菜单栏。趁 Alt 还按着补一个没有意义的键。"""
    arr = (_IN * 2)()
    for x, flags in zip(arr, (0, 2)):
        x.type = 1
        x.u.ki.vk, x.u.ki.flags = 0xE8, flags
    _u.SendInput(2, arr, ctypes.sizeof(_IN))


def _send_copy():
    """发 Ctrl+Insert 而不是 Ctrl+C：在终端里 Ctrl+C 会中断正在跑的程序。"""
    seq = [(VK_CONTROL, 0), (VK_INSERT, 1), (VK_INSERT, 3), (VK_CONTROL, 2)]
    arr = (_IN * 4)()
    for x, (vk, flags) in zip(arr, seq):
        x.type = 1
        x.u.ki.vk, x.u.ki.flags = vk, flags
    _u.SendInput(4, arr, ctypes.sizeof(_IN))


def _snapshot(m: QMimeData) -> QMimeData | None:
    """留一份剪贴板以便还原；有文件或太大时返回 None（不碰，免得还原不全）。"""
    if any(u.isLocalFile() for u in m.urls()):
        return None
    out, total = QMimeData(), 0
    for f in m.formats():
        if f == "application/x-qt-image":
            img = QImage(m.imageData())
            total += img.sizeInBytes()
            out.setImageData(img)
            continue
        data = m.data(f)
        total += data.size()
        if total > 80_000_000:
            return None
        out.setData(f, data)
    return out


class Grabber(QObject):
    """取选中的文字：松开快捷键 → 复制 → 读出 → 还原剪贴板。`done` 的参数是文字，没选中为空串。"""
    done = Signal(str)

    def __init__(self):
        super().__init__()
        self.busy = False

    def start(self):
        if self.busy:
            return
        self.busy = True
        self.t0 = time.monotonic()
        self._wait_release()

    def _wait_release(self):
        held = any(_u.GetAsyncKeyState(v) & 0x8000 for v in (VK_CONTROL, VK_MENU, VK_SHIFT, VK_LWIN, VK_RWIN))
        if held and time.monotonic() - self.t0 < 1.5:
            QTimer.singleShot(15, self._wait_release)
            return
        if held:
            return self._finish("")
        clip = QGuiApplication.clipboard()
        self.saved = _snapshot(clip.mimeData())
        if self.saved is None:  # 剪贴板里是文件：宁可不取，也不弄丢
            return self._finish("")
        self.seq = _u.GetClipboardSequenceNumber()
        _send_copy()
        self.t0 = time.monotonic()
        QTimer.singleShot(30, self._poll)

    def _poll(self):
        if _u.GetClipboardSequenceNumber() == self.seq:
            if time.monotonic() - self.t0 < 0.6:
                QTimer.singleShot(20, self._poll)
            else:
                self._finish("")
            return
        QTimer.singleShot(60, self._read)  # 有的软件分几次写，等它写完

    def _read(self):
        clip = QGuiApplication.clipboard()
        text = clip.text()
        if self.saved.formats():
            clip.setMimeData(self.saved)
        else:
            clip.clear()
        self._finish(text)

    def _finish(self, text: str):
        self.busy, self.saved = False, None
        self.done.emit(text)
