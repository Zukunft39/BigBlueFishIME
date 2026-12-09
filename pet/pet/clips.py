"""动画解码：后台线程把 webm 解成可直接贴的帧，主线程按时间取。"""
import os
import threading
from collections import deque
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import av
import numpy as np
from av.video.reformatter import VideoReformatter
from PySide6.QtGui import QImage

CLIPS = Path(__file__).parent.parent / "assets" / "clips"
SRC_W, SRC_H = 1280, 720
# 所有动画共用的裁剪框（tools/probe.py 量出的并集，四周留 2 像素），切换时脚下不跳
CROP = (248, 33, 1032, 704)
BUFFER = 20  # 预解码帧数，约 1/3 秒


def frame_size(scale: float) -> tuple[int, int]:
    return round((CROP[2] - CROP[0]) * scale), round((CROP[3] - CROP[1]) * scale)


class Player(threading.Thread):
    """一段动画一个播放器。`scale` 是相对 720p 的物理像素比例；`trim=(起, 止)` 可只播中间段（秒）。"""

    def __init__(self, name: str, scale: float, loop: bool, trim: tuple[float, float] | None = None):
        super().__init__(daemon=True, name=f"decode-{name}")
        self.clip, self.scale, self.loop, self.trim = name, scale, loop, trim
        self._q: deque = deque()
        self._cv = threading.Condition()
        self._halt = self._done = False
        self.error: str | None = None
        self.start()

    def run(self):
        try:
            offset = 0.0
            while not self._halt:
                offset = self._decode_once(offset)
                if not self.loop:
                    break
        except Exception as e:  # 解码失败要让主线程知道，不能静默停住
            self.error = f"{type(e).__name__}: {e}"
        with self._cv:
            self._done = True

    def _decode_once(self, offset: float) -> float:
        w, h = round(SRC_W * self.scale), round(SRC_H * self.scale)
        fw, fh = frame_size(self.scale)
        x, y = round(CROP[0] * self.scale), round(CROP[1] * self.scale)
        t_start, t_end = self.trim if self.trim else (0.0, None)
        last = offset
        with av.open(str(CLIPS / f"{self.clip}.webm")) as box:
            stream = box.streams.video[0]
            # 自带的 vp9 解码器会丢掉透明通道，必须用 libvpx-vp9
            dec = av.CodecContext.create("libvpx-vp9", "r")
            dec.thread_count = 1  # 实测单线程每帧 2 毫秒足够，多线程反而更费
            sws = VideoReformatter()  # 复用缩放上下文，每帧新建一个要多花几毫秒
            for packet in box.demux(stream):
                for f in dec.decode(packet if packet.size else None):
                    pts = float(f.pts * stream.time_base)
                    if pts < t_start:
                        continue
                    if t_end is not None and pts >= t_end:
                        return last + 1 / 60
                    full = sws.reformat(f, width=w, height=h, format="bgra", interpolation="BILINEAR", threads=1)
                    out = np.ascontiguousarray(full.to_ndarray()[y:y + fh, x:x + fw])
                    last = offset + (pts - t_start)
                    img = QImage(out.data, out.shape[1], out.shape[0], out.shape[1] * 4,
                                 QImage.Format.Format_ARGB32
                                 ).convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
                    with self._cv:
                        while len(self._q) >= BUFFER and not self._halt:
                            self._cv.wait(0.5)
                        if self._halt:
                            return last
                        self._q.append((last, img))
        return last + 1 / 60

    def ready(self, n: int = 6) -> bool:
        with self._cv:
            return len(self._q) >= n or self._done

    def take(self, t: float):
        """取 t 时刻该显示的帧。返回 (图或 None, 跳过帧数, 是否断供)。"""
        img, n = None, 0
        with self._cv:
            while self._q and self._q[0][0] <= t:
                img = self._q.popleft()[1]
                n += 1
            starved = not self._q and not self._done
            if n:
                self._cv.notify()
        return img, max(0, n - 1), starved

    def next_at(self) -> float | None:
        with self._cv:
            return self._q[0][0] if self._q else None

    def finished(self) -> bool:
        with self._cv:
            return self._done and not self._q

    def stop(self):
        with self._cv:
            self._halt = True
            self._q.clear()
            self._cv.notify()
