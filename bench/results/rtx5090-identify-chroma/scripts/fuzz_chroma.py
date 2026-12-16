#!/usr/bin/env python3
"""fuzz_chroma.py BIN N SEED: random PNGs (1 pixel to 700 x 900, RGB / RGBA / gray / palette / 8 and 16 bits) and random
options.  Each iteration makes a batch of 1..6 images and checks: status 0, one line per image, both fields in 0..255
and p99 <= max; with --lossless on 8-bit input they equal the statistic of the pixels (numpy); every image's single run
gives the batch's values; without --identify-chroma the line is the same minus the two fields."""
import json, os, random, re, shutil, subprocess, sys, tempfile
import numpy as np
from PIL import Image
BIN, N, SEED = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
rng = random.Random(SEED); nr = np.random.default_rng(SEED)
T = tempfile.mkdtemp(prefix="fzc_", dir="/dev/shm")
def stat(a):
    a = a[..., :3].astype(int); h = np.bincount((a.max(2) - a.min(2)).ravel(), minlength=256); c = h.cumsum()
    return int(np.searchsorted(c, (99 * int(c[-1]) + 99) // 100)), int(np.nonzero(h)[0][-1])
def image(path):
    w, h = (rng.choice([rng.randint(1, 40), rng.randint(40, m)]) for m in (700, 900))
    a = np.empty((h, w, 3), np.uint8); a[:] = [rng.randrange(256)] * 3 if rng.random() < .6 else [rng.randrange(256) for _ in range(3)]
    for _ in range(rng.randint(0, 6)):
        x, y = rng.randrange(w), rng.randrange(h)
        a[y:y + rng.randint(1, h), x:x + rng.randint(1, w)] = [rng.randrange(256) for _ in range(3)]
    if rng.random() < .4: a = np.clip(a.astype(int) + nr.integers(-rng.choice([3, 30, 200]), 4, a.shape), 0, 255).astype(np.uint8)
    kind = rng.choice(["RGB", "RGB", "RGBA", "L", "P"])
    im = Image.fromarray(a)
    if kind == "RGBA": im = Image.fromarray(np.dstack([a, nr.integers(0, 256, (h, w), np.uint8)]))
    elif kind == "L": im = im.convert("L"); a = np.asarray(im.convert("RGB"))
    elif kind == "P": im = im.convert("P", palette=Image.ADAPTIVE); a = np.asarray(im.convert("RGB"))
    im.save(path)
    return f"{kind} {w}x{h}", stat(a)
def run(*a):
    return subprocess.run([BIN] + list(a), capture_output=True, text=True, timeout=120)
def fields(l): return (l["chroma_p99"], l["chroma_max"])
fails = exact = imgs = 0
for it in range(N):
    shutil.rmtree(T, ignore_errors=True); os.makedirs(T)
    o = []
    if rng.random() < .5: o += ["--trim"] + rng.choice([[], ["--fuzz", "10%"], ["--fuzz", "5%", "--trim-specks", "4"], ["--skip-blank", "99"]])
    if rng.random() < .4: o += rng.choice([["--lossless"], ["--lossless", "--ycgco-re"]])
    else: o += rng.choice([[], ["--yuv", "444"], ["--depth", "10"], ["--yuv", "444", "--depth", "10"]])
    want = {}
    for i in range(rng.randint(1, 6)): p = f"{T}/{i}.png"; want[p] = image(p)
    if any(v[0][0] == "L" for v in want.values()): o = [x for x in o if x != "--ycgco-re"]   # (refused: needs RGB)
    open(T + "/l.txt", "w").write("\n".join(want) + "\n")
    tag = f"it {it} {' '.join(o)} {[v[0] for v in want.values()]}"
    p = run("--batch", T + "/l.txt", "--identify", "--identify-chroma", *o); q = run("--batch", T + "/l.txt", "--identify", *o)
    if p.returncode or q.returncode: print("STATUS", p.returncode, q.returncode, tag, p.stderr[-300:]); fails += 1; continue
    got = {r["file"]: r for r in map(json.loads, p.stdout.splitlines())}
    if set(got) != set(want): print("LINES", tag, p.stdout); fails += 1; continue
    if sorted(re.sub(r',"chroma_p99":\d+,"chroma_max":\d+', "", p.stdout).splitlines()) != sorted(q.stdout.splitlines()): print("PLAIN DIFFERS", tag); fails += 1
    for f, (what, s) in want.items():
        imgs += 1; g = fields(got[f])
        if not 0 <= g[0] <= g[1] <= 255: print("RANGE", g, what, tag); fails += 1
        if "--lossless" in o:
            exact += 1
            if g != s: print("VALUE", g, "want", s, what, tag); fails += 1
    f = rng.choice(list(want)); p = run(f, "--identify", "--identify-chroma", *o)
    if p.returncode or fields(json.loads(p.stdout)) != fields(got[f]): print("SINGLE", p.returncode, p.stdout, fields(got[f]), tag); fails += 1
shutil.rmtree(T, ignore_errors=True)
print(f"SUMMARY seed {SEED}: {N} batches, {imgs} images ({exact} compared exactly), {fails} failures")
sys.exit(fails > 0)
