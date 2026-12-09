"""让路检查：用一个假的候选窗（同样的窗口类名）压过来。请经 hidden.py 跑。"""
import ctypes
import pathlib
import sys
import tempfile
import time
from ctypes import wintypes

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
sys.stdout.reconfigure(encoding="utf-8")
from PySide6.QtCore import QEventLoop, QPoint, QPointF, QRect, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from pet import dodge, winapi
from pet.window import Pet

bad = 0


def check(name, ok, extra=""):
    global bad
    bad += not ok
    print("OK  " if ok else "FAIL", name, extra, flush=True)


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def until(f, ms=2500):
    end = time.monotonic() + ms / 1000
    while not f() and time.monotonic() < end:
        wait(15)
    return f()


A = QRect(0, 0, 1707, 912)
H = QRect(700, 400, 280, 240)
E = lambda c, h=H, a=A: dodge.escape(h, QRect(*c), a)
check("碰不到就不动", E((0, 0, 300, 100)) == QPoint(0, 0))
for c in ((600, 560, 500, 130), (500, 300, 400, 130), (860, 420, 400, 130), (700, 400, 280, 240), (0, 420, 1707, 60)):
    m = E(c)
    check(f"躲开 {c}", m is not None and not dodge.body(H.translated(m)).intersects(QRect(*c)) and A.contains(dodge.body(H.translated(m))), str(m))
check("右下角也不会躲出屏幕", (lambda h: A.contains(dodge.body(h.translated(E((1300, 700, 407, 212), h)))))(QRect(1427, 672, 280, 240)))
check("没地方躲就不动", E((0, 0, 1707, 912)) is None)

app = QApplication([])
app.setQuitOnLastWindowClosed(False)
winapi.timer_1ms(True)
u = ctypes.WinDLL("user32")
WP = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
u.DefWindowProcW.restype = ctypes.c_ssize_t
u.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
proc = WP(lambda h, m, w, l: u.DefWindowProcW(h, m, w, l))


class WC(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("proc", WP), ("a", ctypes.c_int), ("b", ctypes.c_int), ("inst", wintypes.HINSTANCE),
                ("icon", wintypes.HICON), ("cur", wintypes.HANDLE), ("bg", wintypes.HBRUSH), ("menu", wintypes.LPCWSTR), ("name", wintypes.LPCWSTR)]


u.RegisterClassW(ctypes.byref(WC(proc=proc, name=dodge.CLASS)))
u.CreateWindowExW.restype = wintypes.HWND
u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD] + [ctypes.c_int] * 4 + [wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p]
u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
w = u.CreateWindowExW(0x08000088, dodge.CLASS, "", 0x80000000, 0, 0, 10, 10, None, None, None, None)
check("没显示的候选窗不算", dodge.candidate_rect() is None)
D = app.primaryScreen().devicePixelRatio()


def place(x, y, cw, ch):
    u.SetWindowPos(w, None, round(x * D), round(y * D), round(cw * D), round(ch * D), 0x54)


def hide():
    u.ShowWindow(w, 0)


place(300, 200, 400, 100)
check("读到的位置换算正确", dodge.candidate_rect() == QRect(300, 200, 400, 100), f"{dodge.candidate_rect()} 缩放 {D}")
hide()

p = Pet(use_config=False, book_path=pathlib.Path(tempfile.mkdtemp()) / "w.db")
p.show()
wait(900)
S = QPoint(700, 350)


def reset():
    hide()
    p.typing = False
    p._stay()
    p.vel = QPointF()
    p.move(S)
    wait(80)


hit = lambda: (lambda c: c is not None and dodge.body(p.geometry()).intersects(c))(dodge.candidate_rect())
reset()
place(650, 480, 500, 110)
wait(300)
check("没在打字不让", p.pos() == S)
p._ime_event({"t": "typing", "on": True})
t = time.perf_counter()
ok = until(lambda: not hit() and p.goal is None)
check("打字时让开", ok, f"{p.pos() - S}，{(time.perf_counter() - t) * 1000:.0f} ms")
place(p.x() - 40, p.y() + 60, 560, 110)
check("候选窗跟过来再让", until(lambda: not hit() and p.goal is None), str(p.pos() - S))
check("记得原位", p.home == S)
at = p.pos()
wait(400)
check("没再碰到就不乱动", p.pos() == at)
p._ime_event({"t": "typing", "on": False})
hide()
wait(250)
check("刚打完先不急着回", p.pos() == at)
check("停下来回原位", until(lambda: p.pos() == S and p.home is None), str(p.pos() - S))
p._ime_event({"t": "typing", "on": True})
place(650, 480, 500, 110)
until(lambda: p.goal is None and p.home is not None)
hide()
p._ime_event({"t": "typing", "on": False})
wait(100)
p._ime_event({"t": "typing", "on": True})
place(650, 480, 500, 110)
at = p.pos()
wait(900)
check("连着打字不来回晃", p.pos() == at and p.home == S)
import json
from pet import window
window.CONFIG = pathlib.Path(tempfile.mkdtemp()) / "c.json"
p.use_config = True
p.save()
p.use_config = False
check("让路位置不记成新位置", p.pos() != S and json.loads(window.CONFIG.read_text("utf-8"))["pos"] == [S.x(), S.y()])
c = QPoint(p.width() // 2, p.height() // 2)
QTest.mousePress(p, Qt.MouseButton.LeftButton, pos=c)
check("用户一碰就以现在的位置为准", p.home is None and p.goal is None)
QTest.mouseRelease(p, Qt.MouseButton.LeftButton, pos=c)
reset()
p._ime_event({"t": "typing", "on": True})
place(650, 480, 500, 110)
until(lambda: p.home is not None)
p.set_size("小")
check("让路途中改大小不跑偏", p.home is None and abs(p.y() + p.height() - S.y() - 240) <= 1, str(p.pos()))
p.set_size("中")
reset()
p._ime_event({"t": "typing", "on": True})
place(650, 480, 500, 110)
until(lambda: p.home is not None and p.goal is None)
p.toggle()
check("让路途中隐藏会先回原位", p.pos() == S and p.home is None)
p.toggle()
wait(300)
reset()
p.cfg["dodge"] = False
p._ime_event({"t": "typing", "on": True})
place(650, 480, 500, 110)
wait(400)
check("可以关掉", p.pos() == S)
p.cfg["dodge"] = True
reset()
p.set_still(True)
wait(500)
p._ime_event({"t": "typing", "on": True})
place(650, 480, 500, 110)
check("静止模式也会让", until(lambda: not hit() and p.home is not None))
p._ime_event({"t": "typing", "on": False})
hide()
check("静止模式也会回", until(lambda: p.pos() == S, 3000))
p.set_still(False)
reset()
p._ime_event({"t": "typing", "on": True})
place(650, 480, 500, 110)
until(lambda: p.home is not None)
p._ime_state(False)
hide()
check("青简断开也会回原位", until(lambda: p.pos() == S, 3000))
reset()
wait(300)
p.stats.reset()
t = c0 = time.perf_counter()
p._ime_event({"t": "typing", "on": True})
i = 0
while time.perf_counter() - t < 5:
    place(600 + (i % 60) * 4, 470, 480, 110)
    i += 1
    wait(30)
el = time.perf_counter() - t
gaps = sorted(b - a for a, b in zip(p.stats.paints, p.stats.paints[1:]))
check("边打字边让路不掉帧", p.stats.painted_keys / el >= 58.5, f"{p.stats.painted_keys / el:.1f} 帧/秒，最大间隔 {gaps[-1] * 1000:.0f} ms")
t = time.perf_counter()
for _ in range(200):
    dodge.candidate_rect()
check("查一次候选窗很便宜", (time.perf_counter() - t) / 200 < 0.001, f"{(time.perf_counter() - t) * 5:.3f} ms")
hide()
p.quit()
winapi.timer_1ms(False)
print("失败", bad)
sys.exit(bool(bad))
