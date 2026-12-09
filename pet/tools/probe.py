import sys, time, pathlib, json, av, numpy as np
sys.stdout.reconfigure(encoding="utf-8")
C = pathlib.Path(__file__).parent.parent / "assets"; box = None
for f in sorted((C/"clips").glob("*.webm")):
    c = av.open(str(f)); s = c.streams.video[0]; d = av.CodecContext.create("libvpx-vp9", "r"); d.thread_count = 4
    n = 0; t = time.perf_counter(); b = None; fmt = None
    for p in c.demux(s):
        for fr in (d.decode(p) if p.size else d.decode(None)):
            fmt = fr.format.name
            if n % 10 == 0:
                a = fr.reformat(format="bgra").to_ndarray()[..., 3] > 24
                ys = np.where(a.any(1))[0]; xs = np.where(a.any(0))[0]
                r = (xs[0], ys[0], xs[-1]+1, ys[-1]+1)
                b = r if b is None else (min(b[0],r[0]),min(b[1],r[1]),max(b[2],r[2]),max(b[3],r[3]))
            n += 1
    print(f.stem, fmt, n, float(s.average_rate), "bbox", tuple(map(int, b)), round(time.perf_counter()-t, 2), "s")
    box = b if box is None else (min(box[0],b[0]),min(box[1],b[1]),max(box[2],b[2]),max(box[3],b[3]))
print("union", tuple(map(int, box)))
