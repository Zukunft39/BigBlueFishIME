import sys
from pathlib import Path

from PySide6.QtCore import QLockFile
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from . import winapi
from .window import Pet, make_tray


def main() -> int:
    test = "--selftest" in sys.argv
    root = Path(__file__).parent.parent
    data = root / "data"
    data.mkdir(exist_ok=True)
    app = QApplication(sys.argv[:1])
    app.setApplicationName("大肥鱼输入法")
    icon_p = root / "assets" / "icon.png"
    if icon_p.exists():
        app.setWindowIcon(QIcon(str(icon_p)))
    app.setQuitOnLastWindowClosed(False)
    lock = QLockFile(str(data / ("test.lock" if test else "pet.lock")))
    if not lock.tryLock(100):
        return 0
    winapi.timer_1ms(True)
    try:
        pet = Pet(use_config=not test)
        pet.show()
        if test:
            from . import selftest
            sys.stdout.reconfigure(encoding="utf-8")
            print(f"屏幕 {pet.screen().refreshRate():.0f} Hz  缩放 {pet.devicePixelRatioF()}  窗口 {pet.width()}x{pet.height()}", flush=True)
            selftest.run(pet)
        else:
            app.tray = make_tray(pet)
        return app.exec()
    finally:
        winapi.timer_1ms(False)


sys.exit(main())
