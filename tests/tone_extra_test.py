#!/usr/bin/env python3
"""--brightness-contrast, --sigmoidal-contrast and --modulate.

On a PNG of 4,096 colours made here, encoded with --lossless (identity / GBR planes, read back with --dump-source):
each operator puts every sample where its ImageMagick formula, computed here in double precision, puts it (within one
step, at half-step ties); identity values (0x0, 0 contrast, 100,100,100 and a hue turn of 200) give the bytes of a plain
encode; the order with --level and --negate is the documented one; 4:2:0 and 10-bit lossy encodes run.  Bad values:
status 2.  With ImageMagick (`magick`) installed, the planes are also compared with ImageMagick's own output (as 16-bit,
rounded to 8): every sample within one step, and on average within 0.1.

  tests/tone_extra_test.py --bin build/av1gpu
"""
import argparse
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

W, H = 64, 64


def colour(x, y):
    i = y * W + x   # 16 levels per channel, 4,096 colours
    return (i % 16 * 17, i // 16 % 16 * 17, i // 256 * 17)


def write_png(path, px):
    rows = [b"\x00" + b"".join(bytes(px(x, y)) for x in range(W)) for y in range(H)]

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
                           chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b""))


def clip(v):
    return min(max(v, 0.0), 1.0)


def brightness_contrast(rgb, b, c):
    s = 1e20 if c >= 100 else 100 / (100 - c) if c >= 0 else (100 + c) / 100
    return [clip((v + b / 100 - 0.5) * s + 0.5) for v in rgb]


def sigmoidal(rgb, a, m):
    s = lambda x: math.tanh(0.5 * a * (x - m))
    return [clip((s(v) - s(0)) / (s(1) - s(0))) for v in rgb]


def modulate(rgb, bb, ss, hh):
    r, g, b = rgb
    mx, mn = max(rgb), min(rgb)
    d = mx - mn
    l, h, sat = (mx + mn) / 2, 0.0, 0.0
    if d > 0:
        if mx == r:
            h = (g - b) / d + (6 if g < b else 0)
        elif mx == g:
            h = 2 + (b - r) / d
        else:
            h = 4 + (r - g) / d
        h /= 6
        sat = d / (2 * l) if l <= 0.5 else d / (2 - 2 * l)
    h += math.fmod(hh - 100, 200) / 200
    sat *= ss / 100
    l *= bb / 100
    c = 2 * l * sat if l <= 0.5 else (2 - 2 * l) * sat
    lo = l - c / 2
    hh6 = h * 6 - 6 * math.floor(h)
    x = c * (1 - abs(hh6 - 2 * math.floor(hh6 / 2) - 1))
    k = int(math.floor(hh6))
    out = [(lo + c, lo + x, lo), (lo + x, lo + c, lo), (lo, lo + c, lo + x), (lo, lo + x, lo + c), (lo + x, lo, lo + c),
           (lo + c, lo, lo + x)][k] if 0 <= k < 6 else (0, 0, 0)
    return [clip(v) for v in out]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", required=True)
    a = ap.parse_args()
    t = tempfile.mkdtemp(prefix="av1g_tone_")
    fails = []
    magick = shutil.which("magick")
    img = os.path.join(t, "c.png")
    write_png(img, colour)

    def check(name, ok, detail=""):
        print(f"{'ok  ' if ok else 'FAIL'} {name}{': ' + detail if detail else ''}")
        if not ok:
            fails.append(name)

    def run(*args):
        return subprocess.run([a.bin] + [str(x) for x in args], capture_output=True, text=True, timeout=300)

    def planes(*opts):
        """RGB of every pixel after opts, from the lossless GBR planes"""
        d = os.path.join(t, "d.yuv")
        p = run(img, os.path.join(t, "o.avif"), "--lossless", "--dump-source", d, *opts)
        if p.returncode != 0:
            return None
        raw = open(d, "rb").read()
        n = W * H
        return [(raw[2 * n + i], raw[i], raw[n + i]) for i in range(n)]   # (V = R, Y = G, U = B)

    def same(opts1, opts2):
        o1, o2 = os.path.join(t, "a.avif"), os.path.join(t, "b.avif")
        p1, p2 = run(img, o1, *opts1), run(img, o2, *opts2)
        return p1.returncode == 0 and p2.returncode == 0 and open(o1, "rb").read() == open(o2, "rb").read()

    def compare(name, opts, f, im_opts):
        got = planes(*opts)
        if got is None:
            check(name, False, "encode failed")
            return
        worst, total = 0, 0
        for i, g in enumerate(got):
            want = f([v / 255 for v in colour(i % W, i // W)])
            for k in range(3):
                e = abs(g[k] - math.floor(want[k] * 255 + 0.5))
                worst, total = max(worst, e), total + e
        check(f"{name}: the formula", worst <= 1, f"max {worst}, mean {total / (3 * W * H):.3f}")
        if magick:
            m = subprocess.run([magick, img, *im_opts, "-depth", "16", "-endian", "MSB", "rgb:-"], capture_output=True).stdout
            vals = struct.unpack(">%dH" % (len(m) // 2), m)
            worst, total = 0, 0
            for i, g in enumerate(got):
                for k in range(3):
                    e = abs(g[k] - math.floor(vals[3 * i + k] / 257 + 0.5))
                    worst, total = max(worst, e), total + e
            mean = total / (3 * W * H)
            check(f"{name}: magick {' '.join(im_opts)}", worst <= 1 and mean < 0.1, f"max {worst}, mean {mean:.3f}")

    # (no brightness of 50: it puts every sample of this image on a half step, where ImageMagick's rounding of its
    # 16-bit result goes either way)
    for g in ("10x20", "-20x40", "30x-30", "0x80", "40", "10x-50", "0x100", "-100x0"):
        b, _, c = g.partition("x")
        compare(f"--brightness-contrast {g}", ["--brightness-contrast", g],
                lambda rgb, b=float(b), c=float(c or 0): brightness_contrast(rgb, b, c), ["-brightness-contrast", g])
    for g, (c, m) in (("3x50%", (3, 0.5)), ("10x30%", (10, 0.3)), ("20x20000", (20, 20000 / 65535)), ("5", (5, 0.5))):
        compare(f"--sigmoidal-contrast {g}", ["--sigmoidal-contrast", g], lambda rgb, c=c, m=m: sigmoidal(rgb, c, m),
                ["-sigmoidal-contrast", g])
    for g in ("120", "100,150", "100,100,150", "80,60,30", "110,130,0", "150,200,77"):
        v = [float(x) for x in g.split(",")] + [100, 100]
        compare(f"--modulate {g}", ["--modulate", g], lambda rgb, v=v: modulate(rgb, v[0], v[1], v[2]), ["-modulate", g])
    # the fixed order: --level, then --negate, then these
    compare("--level 10%,90% --negate --brightness-contrast 10x20 --sigmoidal-contrast 5 --modulate 90,120",
            ["--level", "10%,90%", "--negate", "--brightness-contrast", "10x20", "--sigmoidal-contrast", "5", "--modulate", "90,120"],
            lambda rgb: modulate(sigmoidal(brightness_contrast([1 - clip((v - 0.1) / 0.8) for v in rgb], 10, 20), 5, 0.5), 90, 120, 100),
            ["-level", "10%,90%", "-negate", "-brightness-contrast", "10x20", "-sigmoidal-contrast", "5", "-modulate", "90,120"])
    # identities: no work, the bytes of a plain encode
    for opts in (["--brightness-contrast", "0x0"], ["--sigmoidal-contrast", "0"], ["--modulate", "100,100,100"],
                 ["--modulate", "100,100,300"]):
        check(f"identity {' '.join(opts)}", same([], opts))
    for fmt in ([], ["--yuv", "444"], ["--depth", "10"]):
        p = run(img, os.path.join(t, "l.avif"), "--brightness-contrast", "5x5", "--sigmoidal-contrast", "4", "--modulate", "105,90,110", *fmt)
        check(f"lossy {' '.join(fmt) or '4:2:0 8-bit'}", p.returncode == 0, p.stderr.strip())
    for opt, v in (("--brightness-contrast", "101"), ("--brightness-contrast", "10x-101"), ("--brightness-contrast", "x"),
                   ("--sigmoidal-contrast", "-3"), ("--sigmoidal-contrast", "3x101%"), ("--sigmoidal-contrast", "3%"),
                   ("--modulate", "-5"), ("--modulate", "100,100,100,100"), ("--modulate", "a")):
        p = run(img, os.path.join(t, "e.avif"), opt, v)
        check(f"error: {opt} {v}", p.returncode == 2, str(p.returncode))
    if not magick:
        print("(magick not found: ImageMagick comparison skipped)")
    shutil.rmtree(t, ignore_errors=True)
    print("FAIL: " + ", ".join(fails) if fails else "PASS")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
