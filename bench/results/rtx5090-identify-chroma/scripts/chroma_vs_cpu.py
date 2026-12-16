#!/usr/bin/env python3
"""chroma_vs_cpu.py "BIN [options]" DIR...: chroma_p99 / chroma_max of every JPEG against libjpeg-turbo's decode (Pillow), and the
wall time of both: one --batch run, and Pillow + numpy in 32 processes."""
import collections, glob, json, os, subprocess, sys, time
from multiprocessing import Pool
import numpy as np
from PIL import Image
def cpu(f):
    a = np.asarray(Image.open(f).convert("RGB")).astype(np.int16)
    h = np.bincount((a.max(2) - a.min(2)).ravel(), minlength=256)
    c = h.cumsum(); n = int(c[-1])
    return f, int(np.searchsorted(c, (99 * n + 99) // 100)), int(np.nonzero(h)[0][-1])
if __name__ == "__main__":
    BIN, *OPTS = sys.argv[1].split(); Image.MAX_IMAGE_PIXELS = None
    tot = collections.Counter(); totm = collections.Counter()
    with Pool(32) as pool:
        pool.map(abs, range(64))
        for d in sys.argv[2:]:
            fs = sorted(glob.glob(d + "/*.jpg"))
            t = time.perf_counter(); ref = {f: v for f, *v in pool.imap_unordered(cpu, fs)}; tc = time.perf_counter() - t
            t = time.perf_counter(); p = subprocess.run([BIN, "--batch", d, "--identify", "--identify-chroma"] + OPTS, capture_output=True, text=True); tg = time.perf_counter() - t
            got = {os.path.join(d, os.path.basename(r["file"])): (r["chroma_p99"], r["chroma_max"]) for r in map(json.loads, p.stdout.splitlines())}
            assert set(got) == set(ref), (len(got), len(ref), p.stderr[-300:])
            dp = collections.Counter(abs(got[f][0] - ref[f][0]) for f in fs); dm = collections.Counter(abs(got[f][1] - ref[f][1]) for f in fs)
            tot += dp; totm += dm
            q = sorted(got[f][0] for f in fs); m = sorted(got[f][1] for f in fs); n = len(fs)
            print(f"{os.path.basename(d):9} {n:4} pages  GPU {tg:5.2f} s  CPU {tc:5.2f} s   p99 min/median/max {q[0]}/{q[n//2]}/{q[-1]}  max {m[0]}/{m[n//2]}/{m[-1]}"
                  f"   p99 <= 12: {sum(v <= 12 for v in q)}   |diff| p99 {dict(sorted(dp.items()))}  max {dict(sorted(dm.items()))}", flush=True)
    print("ALL |diff| p99", dict(sorted(tot.items())), " max", dict(sorted(totm.items())))
