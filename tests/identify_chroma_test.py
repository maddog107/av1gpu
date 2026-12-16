#!/usr/bin/env python3
"""--identify-chroma.

Opt-in with --identify: emits top-level chroma_p99 and chroma_max (0..255) from a 256-bin GPU histogram of
reconstructed RGB pixel chroma max(R, G, B) - min(R, G, B).  Covers monochrome (PNG type 0), neutral RGB grey,
solid colour across 4:2:0 / 4:4:4 / 8-bit / 10-bit / --lossless / --ycgco-re, p99 vs max separation (0.5% vs 2%
coloured area), combination with --trim, --batch --identify --identify-chroma, unchanged plain --identify output
without --identify-chroma, and status 2 when --identify-chroma is given without --identify.

Both fields are also compared with the same statistic computed here: exactly, from the pixels of --lossless PNGs (sizes
from 1x1 to more rows than one launch has threads, 8-bit and RGBA), and from libjpeg-turbo's decode of 4:2:0 and 4:4:4
JPEGs (jpeg_gray_gen --ycbcr), on the nvJPEG and the CPU route.  Gray JPEGs give 0, 0 whatever their sampling factors.
The 99th percentile's rank is exact: 1% of the pixels coloured leave it at 0, one pixel more does not.  Removing the two
fields from a line gives the line of plain --identify, with and without --trim; --crop does not change them (they are the
whole image's).  A batch of mixed sizes gives every image the values of its single run, in any order.

  tests/identify_chroma_test.py --bin build/av1gpu --gen build/jpeg_gray_gen
"""
import argparse
import json
import os
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib


def _chunk(t, d):
    return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)


def write_png_rgb(path, w, h, px):
    rows = [b"\x00" + b"".join(bytes(px(x, y)) for x in range(w)) for y in range(h)]
    open(path, "wb").write(
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + _chunk(b"IDAT", zlib.compress(b"".join(rows)))
        + _chunk(b"IEND", b"")
    )


def write_png_gray(path, w, h, px):
    rows = [b"\x00" + bytes(px(x, y) for x in range(w)) for y in range(h)]
    open(path, "wb").write(
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
        + _chunk(b"IDAT", zlib.compress(b"".join(rows)))
        + _chunk(b"IEND", b"")
    )


def write_png_rgba(path, w, h, px):
    rows = [b"\x00" + b"".join(bytes(px(x, y)) for x in range(w)) for y in range(h)]
    open(path, "wb").write(
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
        + _chunk(b"IDAT", zlib.compress(b"".join(rows)))
        + _chunk(b"IEND", b"")
    )


def stats(chromas):
    """(p99, max) of the pixel chromas: p99 is the smallest value with at least ceil(0.99 n) pixels at or below it"""
    c = sorted(chromas)
    return c[(99 * len(c) + 99) // 100 - 1], c[-1]


def stats_ycbcr(planes, w, h):
    """stats() of full-range BT.601 YCbCr planes (Y, Cb, Cr of w x h bytes), RGB rounded to whole 8-bit samples"""
    def clip(v):
        return min(255, max(0, int(v + 0.5)))
    n = w * h
    out = []
    for i in range(n):
        y, cb, cr = planes[i], planes[n + i] - 128, planes[2 * n + i] - 128
        rgb = clip(y + 1.402 * cr), clip(y - 0.344136286 * cb - 0.714136286 * cr), clip(y + 1.772 * cb)
        out.append(max(rgb) - min(rgb))
    return stats(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", required=True)
    ap.add_argument("--gen", required=True)
    a = ap.parse_args()
    t = tempfile.mkdtemp(prefix="av1g_chroma_")
    fails = []

    def check(name, ok, detail=""):
        print(f"{'ok  ' if ok else 'FAIL'} {name}{': ' + detail if detail else ''}")
        if not ok:
            fails.append(name)

    def run(*args, env=None):
        return subprocess.run([a.bin] + [str(x) for x in args], capture_output=True, text=True, timeout=300,
                              env=dict(os.environ, **(env or {})))

    def identify(img, *opts, env=None):
        p = run(img, "--identify", *opts, env=env)
        if p.returncode != 0:
            return None
        lines = p.stdout.strip().split("\n")
        return json.loads(lines[0]) if len(lines) == 1 else None

    def chroma(img, *opts, env=None):
        d = identify(img, "--identify-chroma", *opts, env=env)
        return (d.get("chroma_p99"), d.get("chroma_max")) if d else None

    W, H = 100, 100
    mono = os.path.join(t, "mono.png")
    write_png_gray(mono, W, H, lambda x, y: (x + y) % 256)

    gray_rgb = os.path.join(t, "gray_rgb.png")
    write_png_rgb(gray_rgb, W, H, lambda x, y: ((x + y) % 256,) * 3)

    solid = os.path.join(t, "solid.png")
    write_png_rgb(solid, W, H, lambda x, y: (220, 80, 40))  # chroma = 180

    # 0.5% saturated red (10x5 = 50 of 10000 px) on neutral grey -> p99 == 0, max == 255
    sparse = os.path.join(t, "sparse.png")
    write_png_rgb(sparse, W, H, lambda x, y: (255, 0, 0) if 10 <= x < 20 and 10 <= y < 15 else (128, 128, 128))

    # 2% saturated red (20x10 = 200 of 10000 px, 2x2-aligned) on neutral grey -> p99 == 255, max == 255
    dense = os.path.join(t, "dense.png")
    write_png_rgb(dense, W, H, lambda x, y: (255, 0, 0) if 10 <= x < 30 and 10 <= y < 20 else (128, 128, 128))

    # 1. Plain --identify is unchanged without --identify-chroma
    d = identify(solid)
    check("plain --identify unchanged", d == {"file": solid, "width": W, "height": H, "orientation": 1}, str(d))

    # 2. Monochrome and neutral grey RGB -> (0, 0)
    d = identify(mono, "--identify-chroma")
    check("mono PNG -> 0, 0", d is not None and d["chroma_p99"] == 0 and d["chroma_max"] == 0, str(d))
    d = identify(gray_rgb, "--identify-chroma")
    check("neutral RGB PNG -> 0, 0", d is not None and d["chroma_p99"] == 0 and d["chroma_max"] == 0, str(d))

    # 3. Solid colour across 4:2:0 / 4:4:4 / 8-bit / 10-bit / lossless / ycgco-re
    for fmt, tol in (
        ([], 1),
        (["--yuv", "444"], 1),
        (["--depth", "10"], 1),
        (["--yuv", "444", "--depth", "10"], 1),
        (["--lossless"], 0),
        (["--lossless", "--ycgco-re"], 0),
    ):
        d = identify(solid, "--identify-chroma", *fmt)
        ok = (
            d is not None
            and isinstance(d.get("chroma_p99"), int)
            and isinstance(d.get("chroma_max"), int)
            and abs(d["chroma_p99"] - 180) <= tol
            and abs(d["chroma_max"] - 180) <= tol
        )
        check(f"solid colour {' '.join(fmt) or '(4:2:0 8-bit)'}", ok, str(d))

    # 4. Percentile vs max separation
    d = identify(sparse, "--identify-chroma", "--lossless")
    check("0.5% red lossless -> p99=0, max=255", d is not None and d["chroma_p99"] == 0 and d["chroma_max"] == 255, str(d))
    d = identify(sparse, "--identify-chroma", "--yuv", "444")
    check("0.5% red 4:4:4 -> p99=0, max>=250", d is not None and d["chroma_p99"] == 0 and d["chroma_max"] >= 250, str(d))
    d = identify(dense, "--identify-chroma", "--lossless")
    check("2% red lossless -> p99=255, max=255", d is not None and d["chroma_p99"] == 255 and d["chroma_max"] == 255, str(d))
    d = identify(dense, "--identify-chroma")
    check("2% red 4:2:0 -> p99>=250, max>=250", d is not None and d["chroma_p99"] >= 250 and d["chroma_max"] >= 250, str(d))

    # 5. Combined with --trim
    d = identify(dense, "--identify-chroma", "--trim", "--fuzz", "10%")
    ok = d is not None and "trim" in d and d["trim"]["box"] == "20x10+10+10" and d["chroma_p99"] >= 250 and d["chroma_max"] >= 250
    check("--identify-chroma with --trim", ok, str(d))

    # 6. Batch mode (with and without --identify-chroma)
    lst = os.path.join(t, "list.txt")
    open(lst, "w").write("\n".join([mono, gray_rgb, solid, sparse, dense]) + "\n")
    before = sorted(os.listdir(t))
    p = run("--batch", lst, "--identify", "--identify-chroma", "--yuv", "444")
    rows = [json.loads(line) for line in p.stdout.strip().split("\n")] if p.returncode == 0 else []
    got = {os.path.basename(r["file"]): (r["chroma_p99"], r["chroma_max"]) for r in rows}
    ok = (
        len(rows) == 5
        and got.get("mono.png") == (0, 0)
        and got.get("gray_rgb.png") == (0, 0)
        and abs(got["solid.png"][0] - 180) <= 1 and abs(got["solid.png"][1] - 180) <= 1
        and got["sparse.png"][0] == 0 and got["sparse.png"][1] >= 250
        and got["dense.png"][0] >= 250 and got["dense.png"][1] >= 250
    )
    check("--batch --identify --identify-chroma", ok, str(got))
    check("--batch --identify --identify-chroma writes nothing", sorted(os.listdir(t)) == before)

    p = run("--batch", lst, "--identify")
    rows = [json.loads(line) for line in p.stdout.strip().split("\n")] if p.returncode == 0 else []
    check("--batch plain --identify omits chroma fields",
          len(rows) == 5 and all("chroma_p99" not in r and "chroma_max" not in r for r in rows))

    # 7. Error: --identify-chroma without --identify
    p = run(mono, os.path.join(t, "out.avif"), "--identify-chroma")
    check("error: --identify-chroma without --identify", p.returncode == 2, str(p.returncode))
    p = run("--batch", lst, "--identify-chroma", "--outdir", t)
    check("error: --batch --identify-chroma without --identify", p.returncode == 2, str(p.returncode))

    # 8. The two fields are the only change to a line, and they are the whole image's
    for opts in ([], ["--trim", "--fuzz", "10%"]):
        plain, full = run(dense, "--identify", *opts).stdout, run(dense, "--identify", "--identify-chroma", *opts).stdout
        check(f"line without the fields = plain --identify's {' '.join(opts)}",
              plain != "" and plain != full and re.sub(r',"chroma_p99":\d+,"chroma_max":\d+', "", full) == plain, full.strip())
    got = chroma(dense, "--lossless", "--trim", "--fuzz", "10%", "--crop", "40x40+60+60")   # (no red inside the crop)
    check("--crop does not change them", got == (255, 255), str(got))

    # 9. Against the same statistic computed here
    rng = random.Random(7)
    exact = {}
    for w, h in ((1, 1), (1, 9), (9, 1), (2, 3), (255, 5), (257, 4), (313, 211), (7, 4099)):
        # a triangular spread (below 255, so that the 99th percentile and the maximum differ)
        base = [rng.randint(70, 185) for _ in range(3)]
        pix = [tuple(b + rng.randint(0, 35) - rng.randint(0, 35) for b in base) for _ in range(w * h)]
        img = os.path.join(t, f"noise_{w}x{h}.png")
        write_png_rgb(img, w, h, lambda x, y: pix[y * w + x])
        exact[img] = stats([max(p) - min(p) for p in pix])
        for opts in (["--lossless"], ["--lossless", "--ycgco-re"]):
            got = chroma(img, *opts)
            check(f"noise {w}x{h} {' '.join(opts)}", got == exact[img], f"{got}, want {exact[img]}")
    img = os.path.join(t, "alpha.png")
    write_png_rgba(img, W, H, lambda x, y: (200, 60, 60, 128) if x < 50 else (90, 90, 90, 255))
    got = chroma(img, "--lossless")
    check("RGBA: the colour planes' chroma", got == (140, 140), str(got))
    for n, want in ((100, (0, 255)), (101, (255, 255))):
        img = os.path.join(t, f"rank_{n}.png")
        write_png_rgb(img, W, H, lambda x, y: (255, 0, 0) if y * W + x < n else (128, 128, 128))
        got = chroma(img, "--lossless")
        check(f"{n} of 10000 pixels red", got == want, f"{got}, want {want}")
        exact[img] = want

    # 10. A batch of mixed sizes, either way round
    for name, order in (("", list(exact)), (", reversed", list(exact)[::-1])):
        open(lst, "w").write("\n".join(order) + "\n")
        p = run("--batch", lst, "--identify", "--identify-chroma", "--lossless")
        rows = [json.loads(line) for line in p.stdout.strip().split("\n")] if p.returncode == 0 and p.stdout.strip() else []
        got = {r["file"]: (r["chroma_p99"], r["chroma_max"]) for r in rows}
        check(f"batch of mixed sizes{name}", got == exact, str({os.path.basename(k): v for k, v in got.items() if v != exact.get(k)}))

    # 11. JPEGs, on the nvJPEG and the CPU route
    jg, jc = os.path.join(t, "gray"), os.path.join(t, "ycc")
    for d, opts in ((jg, []), (jc, ["--ycbcr"])):
        os.makedirs(d)
        subprocess.run([a.gen] + opts + [d], check=True, capture_output=True, timeout=300)
    for route, env in (("nvJPEG", {}), ("CPU route", {"GP_INGEST_DECODER": "1"})):
        for tag in ("11", "22", "21", "12"):
            got = chroma(os.path.join(jg, f"base_640x480_{tag}.jpg"), env=env)
            check(f"gray JPEG tagged {tag}, {route}", got == (0, 0), str(got))
        # (a 4:4:4 JPEG at 4:2:0 loses chroma that the reference decode has)
        for name, formats in (("ycc_2x2_1x1_1x1_333x257", ([], ["--yuv", "444"])), ("ycc_1x1_1x1_1x1_333x257", (["--yuv", "444"],))):
            want = stats_ycbcr(open(os.path.join(jc, name + ".444"), "rb").read(), 333, 257)
            for opts in formats:
                got = chroma(os.path.join(jc, name + ".jpg"), *opts, env=env)
                check(f"{name} {' '.join(opts) or '(4:2:0)'}, {route}", got == want, f"{got}, want {want}")

    shutil.rmtree(t, ignore_errors=True)
    print("FAIL: " + ", ".join(fails) if fails else "PASS")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
