"""帧率验收：待机、点击、拖动、甩出、静止分段统计，结束自动退出。数的是真正画到窗口上的不同画面。"""
import math
import statistics
import time

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtWidgets import QApplication


def run(pet):
    results = []
    cpu = [time.process_time()]
    origin = pet.pos()
    clock = time.perf_counter

    def report(name, judged=True):
        s = pet.stats
        el = clock() - s.start
        gaps = sorted((b - a) * 1000 for a, b in zip(s.paints, s.paints[1:]))
        mv = [(b - a) * 1000 for a, b in zip(s.moves, s.moves[1:])]
        c = time.process_time()
        p99 = gaps[int(len(gaps) * .99)] if gaps else 0
        late = sum(g > 34 for g in gaps)
        fps = s.painted_keys / el
        print(f"[{name}] {el:.1f}s  画出 {fps:.1f} 帧/秒  跳帧 {s.skipped}  断供 {s.starved}\n"
              f"   间隔 中位 {statistics.median(gaps) if gaps else 0:.1f}  99% {p99:.1f}  最大 {gaps[-1] if gaps else 0:.1f} ms"
              f"  超过两帧 {late} 次\n"
              f"   移动 {len(s.moves)} 次, 间隔中位 {statistics.median(mv) if mv else 0:.1f} ms"
              f"  切换等待 {[round(x * 1000) for x in s.switch]} ms  CPU {(c - cpu[0]) / el * 100:.0f}% 单核", flush=True)
        if judged:
            results.append(fps >= 58.5 and late <= len(s.switch) + 1)
        cpu[0] = c
        s.reset()

    drag = QTimer(pet)
    drag.setTimerType(Qt.TimerType.PreciseTimer)
    state = {"t0": 0.0}

    def drag_step():
        t = clock() - state["t0"]
        p = QPointF(origin.x() - 300 + 250 * math.cos(t * 3), origin.y() - 150 + 80 * math.cos(t * 5))
        pet._move(p.toPoint())

    drag.timeout.connect(drag_step)

    def click():
        report("待机")
        pet.react()

    def start_drag():
        report("点击反应")
        state["t0"] = clock()
        pet.begin_drag()
        drag.start(6)

    def throw():
        report("拖动")
        drag.stop()
        pet.trail = []
        pet.end_drag()
        pet.posf, pet.vel = QPointF(pet.pos()), QPointF(1800, -900)

    def still():
        report("甩出与回弹")
        pet.cfg["still"] = True

    def done():
        report("静止模式", judged=False)
        ok = all(results)
        print("结论：", "通过" if ok else "未达标", results, flush=True)
        pet._pause()
        QApplication.exit(0 if ok else 1)

    for ms, fn in [(2000, lambda: report("启动", judged=False)), (24000, click), (33000, start_drag),
                   (39000, throw), (44000, still), (50000, done)]:
        QTimer.singleShot(ms, fn)
