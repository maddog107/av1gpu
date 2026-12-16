#!/usr/bin/env python3
"""--identify-chroma.

Opt-in with --identify: emits top-level chroma_p99 and chroma_max (0..255) from a 256-bin GPU histogram of
reconstructed RGB pixel chroma max(R, G, B) - min(R, G, B).  Covers monochrome (PNG type 0), neutral RGB grey,
solid colour across 4:2:0 / 4:4:4 / 8-bit / 10-bit / --lossless / --ycgco-re, p99 vs max separation (0.5% vs 2%
coloured area), combination with --trim, --batch --identify --identify-chroma, unchanged plain --identify output
without --identify-chroma, and status 2 when --identify-chroma is given without --identify.

  tests/identify_chroma_test.py --bin build/av1gpu
"""
import argparse
import json
import os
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", required=True)
    a = ap.parse_args()
    t = tempfile.mkdtemp(prefix="av1g_chroma_")
    fails = []

    def check(name, ok, detail=""):
        print(f"{'ok  ' if ok else 'FAIL'} {name}{': ' + detail if detail else ''}")
        if not ok:
            fails.append(name)

    def run(*args):
        return subprocess.run([a.bin] + [str(x) for x in args], capture_output=True, text=True, timeout=300)

    def identify(img, *opts):
        p = run(img, "--identify", *opts)
        if p.returncode != 0:
            return None
        lines = p.stdout.strip().split("\n")
        return json.loads(lines[0]) if len(lines) == 1 else None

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

    shutil.rmtree(t, ignore_errors=True)
    print("FAIL: " + ", ".join(fails) if fails else "PASS")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
