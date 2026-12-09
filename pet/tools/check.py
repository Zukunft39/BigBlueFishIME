"""功能检查：用 Qt 事件走一遍点击、拖动、尺寸、静止、隐藏，不碰真实鼠标，不写配置。"""
import ctypes
import pathlib
import sys
import threading
import time

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
sys.stdout.reconfigure(encoding="utf-8")
from PySide6.QtCore import QEventLoop, QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu

from pet import window, winapi
from pet.window import CLICKS, DRAG, IDLE, Pet


class PMC(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong), ("pf", ctypes.c_ulong)] + [(n, ctypes.c_size_t) for n in "abcdefgh"]


def mem() -> int:
    c = PMC()
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = ctypes.c_void_p
    ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(k.GetCurrentProcess()), ctypes.byref(c), ctypes.sizeof(c))
    return c.b // 2**20


def wait(ms: int):
    """不能用 QTest.qWait：它占着 GIL，会饿死解码线程。"""
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


bad = 0


def check(name, ok, extra=""):
    global bad
    bad += not ok
    print("OK  " if ok else "FAIL", name, extra, flush=True)


app = QApplication([])
app.setQuitOnLastWindowClosed(False)
winapi.timer_1ms(True)
p = Pet(use_config=False)
p.show()
wait(1200)
check("待机播放", p.player and p.player.clip == IDLE and not p.image.isNull())
c = QPoint(p.width() // 2, p.height() // 2)
corner = p.image.pixelColor(1, 1).alpha()
check("角落透明、身体不透明", corner == 0 and p.image.pixelColor(p.image.width() // 2, p.image.height() // 2).alpha() > 200)

seen = []
for _ in range(4):
    QTest.mouseClick(p, Qt.MouseButton.LeftButton, pos=c)
    wait(300)
    seen.append(p.player.clip)
check("点击有反应且不连续重复", all(s in CLICKS for s in seen) and all(a != b for a, b in zip(seen, seen[1:])), str(seen))

p.move(600, 400)
wait(50)
start = p.pos()
QTest.mousePress(p, Qt.MouseButton.LeftButton, pos=c)
for i in range(20):
    QTest.mouseMove(p, c + QPoint(8, 4))
    wait(16)
wait(200)
moved = p.pos() - start
check("拖动跟手并播悬空动画", p.dragging and p.player.clip == DRAG and moved.x() > 20, f"{moved.x()},{moved.y()}")
QTest.mouseRelease(p, Qt.MouseButton.LeftButton, pos=c)
wait(400)
check("松手回待机", not p.dragging and p.player.clip == IDLE)
p.vel = QPointF()

for name in ("小", "大", "中"):
    bottom = p.y() + p.height()
    p.set_size(name)
    wait(500)
    p.stats.reset()
    wait(4000)
    fps = p.stats.painted_keys / (time.perf_counter() - p.stats.start)
    check(f"尺寸 {name}：60 帧且脚下不动", fps >= 58.5 and abs(p.y() + p.height() - bottom) <= 1, f"{fps:.1f} 帧/秒")

p.set_still(True)
wait(600)
check("静止模式停止解码", p.player is None and p.image is not None)
QTest.mouseClick(p, Qt.MouseButton.LeftButton, pos=c)
wait(500)
check("静止时点击仍有反应", p.player is not None and p.player.clip in CLICKS)
p.set_still(False)
p.toggle()
wait(200)
check("隐藏后不再解码", not p.isVisible() and p.player is None)
p.toggle()
wait(500)
check("再次显示恢复播放", p.isVisible() and p.player is not None)
p.move(-900, -900)
p.posf, p.vel = QPointF(p.pos()), QPointF(-100, -100)
wait(200)
check("甩到屏幕外会回来", p.x() >= -1 and p.y() >= -1, f"{p.x()},{p.y()}")
m = QMenu()
p.fill_menu(m)
p.fill_menu(m)
check("菜单重建不重复", len([a for a in m.actions() if a.text() == "退出"]) == 1)

wait(1000)
m0, t0 = mem(), threading.active_count()
for _ in range(40):
    p.react()
    wait(120)
wait(1500)
m1, t1 = mem(), threading.active_count()
check("连点 40 次不漏内存和线程", m1 - m0 < 60 and t1 - t0 <= 2, f"内存 {m0}→{m1} MB，线程 {t0}→{t1}")

img = QImage(p.image.width() * 2, p.image.height(), QImage.Format.Format_RGB32)
img.fill(QColor("white"))
q = QPainter(img)
q.fillRect(p.image.width(), 0, p.image.width(), p.image.height(), QColor("#2b2b2b"))
q.drawImage(0, 0, p.image)
q.drawImage(p.image.width(), 0, p.image)
q.end()
img.save(sys.argv[1])
p._pause()
for f in (pathlib.Path(sys.argv[1]).with_name("bad_config.json"),):
    for text in ("{坏的", "[1,2]", '{"size":"巨大","pos":["a"],"still":false}', '{"pos":[99999,99999]}'):
        f.write_text(text, "utf-8")
        window.CONFIG = f
        try:
            q2 = Pet(use_config=True, book_path=f.with_name("t_words.db"))
            good = app.screenAt(q2.geometry().center()) is not None
            q2.timer.stop(); q2.slow.stop(); q2._pause()
        except Exception as e:
            good = False
            print(repr(e))
        check("坏配置能启动", good, text)
winapi.timer_1ms(False)
print("失败", bad)
sys.exit(bool(bad))
