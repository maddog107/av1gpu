#!/usr/bin/env python3
"""identify_cost.py ROUNDS NAME=BINARY|opts;... -- SET=DIR...: interleaved wall time of --batch DIR --identify runs.
One warm-up of every spec, then ROUNDS rounds, the order rotating and reversing.  Prints median wall ms and the median
and range of the per-round ratios against the first spec; one JSON line per run goes to identify_cost.jsonl."""
import glob, json, statistics as st, subprocess, sys, time
R = int(sys.argv[1]); k = sys.argv.index("--")
specs = []
for s in sys.argv[2].split(";"):
    n, _, v = s.partition("="); b, _, o = v.partition("|"); specs.append((n, b, o.split()))
log = open("identify_cost.jsonl", "a")
for s in sys.argv[k + 1:]:
    name, _, d = s.partition("=")
    n = len(glob.glob(d + "/*"))
    res = {x[0]: [] for x in specs}
    def one(x, r):
        t = time.perf_counter()
        p = subprocess.run([x[1], "--batch", d, "--identify"] + x[2], capture_output=True, text=True)
        w = (time.perf_counter() - t) * 1e3
        rows = [json.loads(l) for l in p.stdout.splitlines()]
        assert p.returncode == 0 and len(rows) == n, (x, p.returncode, len(rows), n, p.stderr[-300:])
        mp = sum(q["width"] * q["height"] for q in rows) / 1e6
        log.write(json.dumps(dict(set=name, spec=x[0], round=r, wall_ms=w, mp=mp, images=n)) + "\n"); log.flush()
        return w, mp
    for x in specs: one(x, -1)
    for r in range(R):
        o = specs[r % len(specs):] + specs[:r % len(specs)]
        for x in (o[::-1] if r % 2 else o): res[x[0]].append(one(x, r))
    mp = res[specs[0][0]][0][1]
    print(f"\n{name}: {n} images, {mp:.0f} MP, {R} rounds")
    ref = [w for w, _ in res[specs[0][0]]]
    for x in specs:
        w = [q for q, _ in res[x[0]]]; ra = [a / b for a, b in zip(w, ref)]
        print(f"  {x[0]:<22} median {st.median(w):7.0f} ms ({min(w):.0f}..{max(w):.0f})  {mp / st.median(w) * 1e3:6.0f} MP/s  wall vs {specs[0][0]}: {st.median(ra):.3f} ({min(ra):.3f}..{max(ra):.3f})", flush=True)
