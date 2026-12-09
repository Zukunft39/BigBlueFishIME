"""逐帧核对透明通道：四角必须全透明、身体必须不透明。"""
import sys, pathlib, av, numpy as np
sys.stdout.reconfigure(encoding="utf-8")
bad_total=0
for f in sorted((pathlib.Path(__file__).parent.parent/"assets/clips").glob("*.webm")):
    c=av.open(str(f)); s=c.streams.video[0]; d=av.CodecContext.create("libvpx-vp9","r"); d.thread_count=4
    n=bad=0; names=set(); planes=set(); lo=1.0; hi=0.0
    for p in c.demux(s):
        for fr in (d.decode(p) if p.size else d.decode(None)):
            names.add((fr.format.name,len(fr.format.name))); planes.add(len(fr.planes))
            a=fr.reformat(format="bgra").to_ndarray()[...,3]
            r=float((a>200).mean()); lo=min(lo,r); hi=max(hi,r)
            ok=max(int(a[:20,:20].max()),int(a[:20,-20:].max()),int(a[-20:,:20].max()),int(a[-20:,-20:].max()))<=24 and 0.02<r<0.6
            bad+=not ok; n+=1
    bad_total+=bad
    print(f"{f.stem} frames={n} bad={bad} planes={planes} opaque {lo:.3f}-{hi:.3f} names={names}")
print("TOTAL BAD", bad_total); sys.exit(bool(bad_total))
