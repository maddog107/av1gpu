#!/usr/bin/env python3
"""spd.py OUT ROUNDS SPECS -- SET...: interleaved batch speed runs (after the maintainer's spd65.py).

SPECS: NAME=BINARY[|extra args];... (separated by semicolons); the first spec is the reference for the paired ratios.
SET: NAME=GLOB[|options]; every set repeated to >= 1,000 MP (bench.speed_set), outputs on /dev/shm.
One warm-up run of every spec, then ROUNDS rounds, the order rotating and reversing round by round.
Prints per set and spec: median MP/s and wall ms; per-round paired ratios against the first spec (median, min, max)."""
import glob, json, os, shutil, statistics as st, subprocess, sys, time
sys.path.insert(0, os.path.expanduser("~/av1gpu/bench"))
import bench  # noqa: E402
from PIL import Image  # noqa: E402
OUT, ROUNDS = sys.argv[1], int(sys.argv[2])
k = sys.argv.index("--")
SPECS = []
for s in sys.argv[3].split(";"):
    n, _, v = s.partition("=")
    p, _, ex = v.partition("|")
    SPECS.append((n, p, ex.split()))
SETS = []
for s in sys.argv[k + 1:]:
    n, _, v = s.partition("=")
    g, _, opts = v.partition("|")
    SETS.append((n, g, opts.split()))
W = "/dev/shm/spdwork"; O = "/dev/shm/spdout"
os.makedirs(W, exist_ok=True)
log = open(OUT + ".jsonl", "a")
for name, pat, opts in SETS:
    files = sorted(glob.glob(pat))
    sizes = {}
    for f in files:
        with Image.open(f) as im:
            sizes[os.path.basename(f)] = im.size[0] * im.size[1] / 1e6
    d, _, mp, rep = bench.speed_set(files, sizes, 1000, f"{W}/set_{name}")
    res = {n: [] for n, _, _ in SPECS}
    def one(spec, rnd):
        n, path, ex = spec
        shutil.rmtree(O, ignore_errors=True)
        t0 = time.perf_counter()
        p = subprocess.run([path, "--batch", d, "--outdir", O, "--stats"] + opts + ex, capture_output=True, text=True)
        wall = time.perf_counter() - t0
        s = json.loads(p.stdout.strip().splitlines()[-1])
        rec = dict(set=name, spec=n, round=rnd, wall=wall, mp_s=s["mp_s"], wall_ms=s["wall_ms"], mp=s["mp"], images=s["images"])
        log.write(json.dumps(rec) + "\n"); log.flush()
        return rec
    for spec in SPECS:
        one(spec, -1)
    for r in range(ROUNDS):
        order = SPECS[r % len(SPECS):] + SPECS[:r % len(SPECS)]
        if r % 2: order = order[::-1]
        for spec in order:
            res[spec[0]].append(one(spec, r))
    ref = SPECS[0][0]
    print(f"\n{name}: {len(files)} files x {rep} = {mp:.0f} MP, options {' '.join(opts) or '(none)'}, {ROUNDS} rounds")
    for n, _, ex in SPECS:
        mps = [x["mp_s"] for x in res[n]]
        ratios = [a["mp_s"] / b["mp_s"] for a, b in zip(res[n], res[ref])]
        print(f"  {n:<10} {' '.join(ex):<45} median {st.median(mps):8.1f} MP/s  wall {st.median(x['wall_ms'] for x in res[n]):8.0f} ms"
              f"  vs {ref}: {st.median(ratios):.4f} ({min(ratios):.4f}..{max(ratios):.4f})  MP coded {res[n][0]['mp']:.0f}")
    sys.stdout.flush()
