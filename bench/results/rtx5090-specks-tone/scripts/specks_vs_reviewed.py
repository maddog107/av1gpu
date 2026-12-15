import json, sys, os
ref = json.load(open(sys.argv[1])); pages, changed = ref["pages"], ref["changed"]
got = {}
for line in open(sys.argv[2]):
    d = json.loads(line); got[os.path.basename(d["file"])] = d
tol = int(sys.argv[3]) if len(sys.argv) > 3 else 8
errs = []; n = 0
for name, info in sorted(pages.items()):
    if not info["paper"] or name not in got: continue
    n += 1
    W, H = info["size"]; r = changed.get(name, info["output"])
    box = got[name]["trim"]["box"]
    border = min(W // 100, H // 100)
    if box is None:
        errs.append((name[-7:-4], "nobox")); continue
    s, x, y = box.replace("+", " ").split(); w, h = map(int, s.split("x")); x, y = int(x), int(y)
    b = (max(0, x - border), max(0, y - border), min(W, x + w + border), min(H, y + h + border))
    d = [b[i] - r[i] for i in range(4)]
    if max(map(abs, d)) > tol: errs.append((name[-7:-4] if len(name)>7 else name, d))
print("off by >%d px on %d/%d: %s" % (tol, len(errs), n, errs))
