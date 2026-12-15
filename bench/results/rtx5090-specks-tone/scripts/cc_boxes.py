"""PR 354's ink_mask (quarter-size, dilate, CC 24 cells) bounds per page, in pixels, for pages with a light corner."""
import json, subprocess, sys, os
from concurrent.futures import ThreadPoolExecutor
def paper(d):
    c = max(d["trim"]["corners"], key=lambda c: c["lightness"])
    if c["lightness"] < 80: return None
    r, g, b = (round(v) for v in c["rgb"]); return "srgb(%d,%d,%d)" % (r, g, b)
def one(d):
    p = paper(d)
    if p is None: return d["file"], None
    a = ["magick", d["file"] + "[0]", "-alpha", "off", "-colorspace", "sRGB", "-fuzz", "10%", "-transparent", p,
         "-alpha", "extract", "-scale", "25%", "-threshold", "0", "-morphology", "Dilate", "Square:1",
         "-define", "connected-components:area-threshold=24", "-define", "connected-components:mean-color=true",
         "-connected-components", "8", "-format", "%@ %w %h", "info:"]
    out = subprocess.run(a, capture_output=True, text=True).stdout.split()
    if len(out) != 3: return d["file"], "err"
    g, mw, mh = out
    s, x, y = g.replace("+", " ").split(); w, h = map(int, s.split("x")); x, y = int(x), int(y)
    if w == 0: return d["file"], "none"
    sx, sy = d["width"] / int(mw), d["height"] / int(mh)
    return d["file"], [int(x * sx), int(y * sy), min(d["width"], -int(-(x + w) * sx // 1)), min(d["height"], -int(-(y + h) * sy // 1))]
rows = [json.loads(l) for l in open(sys.argv[1])]
with ThreadPoolExecutor(24) as ex:
    res = dict(ex.map(one, rows))
json.dump(res, open(sys.argv[2], "w"))
