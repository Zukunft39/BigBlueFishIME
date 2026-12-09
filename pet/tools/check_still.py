"""静止模式专项：多次进入静止，记录期间画了几帧、为什么。"""
import sys, pathlib, time
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent)); sys.stdout.reconfigure(encoding="utf-8")
from PySide6.QtCore import QEventLoop, QPointF, QTimer
from PySide6.QtWidgets import QApplication
from pet import winapi
from pet.window import Pet
app = QApplication([]); app.setQuitOnLastWindowClosed(False); winapi.timer_1ms(True)
def wait(ms):
    l = QEventLoop(); QTimer.singleShot(ms, l.quit); l.exec()
p = Pet(use_config=False); p.show(); wait(1000)
log = []; orig = p.play
def play(name, loop=False): log.append((round(time.perf_counter()-t0, 2), name)); orig(name, loop)
p.play = play
pressed = []; op = p.mousePressEvent
def mp(e): pressed.append(round(time.perf_counter()-t0, 2)); op(e)
p.mousePressEvent = mp
for i, throw in enumerate([0, 0, 1, 1]):
    t0 = time.perf_counter(); log.clear(); pressed.clear()
    p.set_still(False); p.play("待机呼吸休闲", loop=True); wait(800)
    if throw: p.posf, p.vel = QPointF(p.pos()), QPointF(1800, -900); wait(300)
    p.next_look = time.perf_counter() + (0.02 if i % 2 else 99)
    wait(60 if i % 2 else 0); p.stats.reset(); p.set_still(True); wait(6000)
    print(f"甩出={throw} 张望={i%2}: 6 秒内画 {p.stats.painted_keys} 帧, 末态解码={p.player is not None}, play={log}, 鼠标={pressed}", flush=True)
p._pause(); winapi.timer_1ms(False)
