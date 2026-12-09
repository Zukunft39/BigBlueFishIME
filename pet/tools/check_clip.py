"""剪贴板检查：在独立的窗口站里跑，那里的剪贴板与用户的互不相干。模拟按键换成文本框自己的复制。"""
import ctypes
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
sys.stdout.reconfigure(encoding="utf-8")
u = ctypes.WinDLL("user32", use_last_error=True)
for f in ("CreateWindowStationW", "CreateDesktopW", "GetProcessWindowStation"):
    getattr(u, f).restype = ctypes.c_void_p
before = u.GetClipboardSequenceNumber()
sta = u.CreateWindowStationW(None, 0, 0x37F, None)
if not sta or not u.SetProcessWindowStation(ctypes.c_void_p(sta)):
    sys.exit(f"建不了独立窗口站 {ctypes.get_last_error()}")
desk = u.CreateDesktopW("t", None, None, 0, 0x1FF, None)
if not desk or not u.SetThreadDesktop(ctypes.c_void_p(desk)):
    sys.exit(f"建不了独立桌面 {ctypes.get_last_error()}")

from PySide6.QtCore import QEventLoop, QMimeData, QTimer, QUrl
from PySide6.QtGui import QColor, QGuiApplication, QImage
from PySide6.QtWidgets import QApplication, QPlainTextEdit

from pet import grab

bad = 0


def check(name, ok, extra=""):
    global bad
    bad += not ok
    print("OK  " if ok else "FAIL", name, extra, flush=True)


app = QApplication([])
app.setQuitOnLastWindowClosed(False)
clip = QGuiApplication.clipboard()
clip.clear()
check("独立剪贴板一开始是空的", clip.mimeData().formats() == [])
ed = QPlainTextEdit("alpha beta gamma")
grab._u = type("U", (), {"GetAsyncKeyState": lambda s, v: 0, "GetClipboardSequenceNumber": lambda s: u.GetClipboardSequenceNumber()})()
grab._send_copy = ed.copy
got = []
g = grab.Grabber()
g.done.connect(got.append)


def run():
    got.clear()
    g.start()
    end = time.monotonic() + 3
    while not got and time.monotonic() < end:
        loop = QEventLoop()
        QTimer.singleShot(30, loop.quit)
        loop.exec()
    return list(got)


ed.selectAll()
clip.setText("原来的")
check("取到选中文字并还原文本", run() == ["alpha beta gamma"] and clip.text() == "原来的", f"{got} {clip.text()}")
clip.clear()
check("原来为空，取完仍为空", run() == ["alpha beta gamma"] and clip.text() == "", clip.text())
pic = QImage(40, 30, QImage.Format.Format_RGB32)
pic.fill(QColor("red"))
clip.setImage(pic)
check("取词后图片还在", run() == ["alpha beta gamma"] and clip.image().size() == pic.size()
      and clip.image().pixelColor(5, 5) == QColor("red"), f"{got} {clip.image().size()}")
m = QMimeData()
m.setHtml("<b>a</b>")
m.setText("a")
clip.setMimeData(m)
check("取词后富文本还在", run() == ["alpha beta gamma"] and "<b>a</b>" in clip.mimeData().html() and clip.text() == "a")
m = QMimeData()
m.setUrls([QUrl("https://example.com/")])
clip.setMimeData(m)
check("取词后网址还在", run() == ["alpha beta gamma"] and clip.mimeData().urls() == [QUrl("https://example.com/")])
m = QMimeData()
m.setUrls([QUrl.fromLocalFile("C:/Windows/win.ini")])
clip.setMimeData(m)
seq = u.GetClipboardSequenceNumber()
check("文件不碰", run() == [""] and u.GetClipboardSequenceNumber() == seq)
c = ed.textCursor()
c.clearSelection()
ed.setTextCursor(c)
clip.setText("保留")
check("没选中返回空、剪贴板不动", run() == [""] and clip.text() == "保留")
print("失败", bad)
sys.exit(bool(bad))
