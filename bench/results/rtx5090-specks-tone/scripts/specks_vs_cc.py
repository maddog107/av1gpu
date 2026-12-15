import json, sys, collections
def box(g):
    s, x, y = g.replace("+", " ").split(); w, h = map(int, s.split("x")); x, y = int(x), int(y); return (x, y, x + w, y + h)
for idf, ccf in zip(sys.argv[1::2], sys.argv[2::2]):
    cc = json.load(open(ccf)); hist = collections.Counter(); bad = []; n = 0; plain_bad = 0
    for l in open(idf):
        d = json.loads(l); c = cc.get(d["file"])
        if not isinstance(c, list): continue
        if min(k["lightness"] for k in d["trim"]["corners"]) < 80: continue
        n += 1
        g = d["trim"]["box"]
        if g is None: bad.append((d["file"][-8:], "none")); continue
        g = box(g); diff = max(abs(g[i] - c[i]) for i in range(4))
        hist["<=4" if diff <= 4 else "<=8" if diff <= 8 else "<=16" if diff <= 16 else "<=32" if diff <= 32 else ">32"] += 1
        if diff > 16: bad.append((d["file"][-8:], [g[i] - c[i] for i in range(4)]))
    print(idf.split("/")[-1], n, "pages; GPU speck box vs CPU CC box (max side diff px):", dict(sorted(hist.items())), "\n  >16:", bad[:25])
