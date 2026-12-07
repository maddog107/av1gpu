#!/usr/bin/env python3
"""--trim-specks and --identify.

On PNGs made here (a page of paper with a grey picture): specks in the margin hold plain --trim out and do not hold
--trim --trim-specks out; a page number, a thin line beside the picture and a thin line on its own are kept; a blank page
with dust has no box (and is blank with --skip-blank); the box is the same at 4:2:0 and 4:4:4, 8 and 10 bits and with
--lossless; with --trim-specks N% the cell follows the shorter side; a page without specks has the box of plain --trim.
--identify prints one JSON line per image with the box in ImageMagick's %@ form, the verdict, the kept rectangle and
the corners, and encodes nothing; the encode with the same options has the kept size; --identify without --trim prints
the size only; in --batch mode it prints one line per image and writes no file.  Errors (status 2): --trim-specks
without --trim, bad values, --identify with an output file or --outdir.  With ImageMagick (`magick`) installed, the
--identify box without specks is compared with `magick -fuzz F -format %@ info:`.

  tests/trim_specks_test.py --bin build/av1gpu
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


def ispe(path):
    d = open(path, "rb").read()
    i = d.find(b"ispe")
    return struct.unpack(">II", d[i + 8:i + 16]) if i >= 0 else None


def write_png(path, w, h, px):
    rows = [b"\x00" + b"".join(bytes(px(x, y)) for x in range(w)) for y in range(h)]

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) +
                           chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b""))


def page(w, h, picture, marks=()):
    """paper with a grey checker picture in picture = (x, y, w, h) and dark marks: rectangles (x, y, w, h)"""
    px0, py0, pw, ph = picture

    def px(x, y):
        for mx, my, mw, mh in marks:
            if mx <= x < mx + mw and my <= y < my + mh:
                return (30, 30, 30)
        if px0 <= x < px0 + pw and py0 <= y < py0 + ph:
            return (60, 60, 60) if ((x - px0) // 4 + (y - py0) // 4) % 2 else (100, 100, 100)
        return (255, 255, 255)
    return px


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", required=True)
    a = ap.parse_args()
    t = tempfile.mkdtemp(prefix="av1g_specks_")
    fails = []
    magick = shutil.which("magick")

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

    def box(img, *opts):
        d = identify(img, "--trim", "--fuzz", "10%", *opts)
        return d["trim"]["box"] if d else "error"

    W, H = 400, 560
    pic = (60, 70, 280, 400)               # the picture: 280x400+60+70
    specks = [(20, 20, 2, 2), (380, 300, 3, 2), (200, 530, 2, 3), (15, 500, 1, 1)]
    plain = os.path.join(t, "plain.png")
    write_png(plain, W, H, page(W, H, pic))
    dusty = os.path.join(t, "dusty.png")
    write_png(dusty, W, H, page(W, H, pic, specks))
    # a page number below the picture, on its own (and far from the specks): two 10x16 digits of 2-pixel strokes
    digit = lambda x0: [(x0, 500, 10, 2), (x0, 507, 10, 2), (x0, 514, 10, 2), (x0, 500, 2, 16), (x0 + 8, 500, 2, 16)]
    numbered = os.path.join(t, "numbered.png")
    write_png(numbered, W, H, page(W, H, pic, specks + digit(300) + digit(314)))
    # a 1-pixel line 6 pixels right of the picture (within 3 cells of it), and one far from anything, 300 pixels long
    lined = os.path.join(t, "lined.png")
    write_png(lined, W, H, page(W, H, pic, specks + [(346, 100, 1, 300), (20, 100, 1, 300)]))
    blank = os.path.join(t, "blank.png")
    write_png(blank, W, H, page(W, H, (0, 0, 0, 0), specks))

    want = "280x400+60+70"
    check("plain page: --trim box", box(plain) == want, str(box(plain)))
    check("plain page: --trim-specks box = --trim box", box(plain, "--trim-specks", "4") == want)
    b = box(dusty)
    check("specks hold plain --trim out", b != want and b is not None, str(b))
    for fmt in ([], ["--yuv", "444"], ["--depth", "10"], ["--yuv", "444", "--depth", "10"], ["--lossless"]):
        b = box(dusty, "--trim-specks", "4", *fmt)
        check(f"specks ignored {' '.join(fmt) or '(4:2:0 8-bit)'}", b == want, str(b))
    b = box(dusty, "--trim-specks", "1%")   # 1% of 400 = 4
    check("--trim-specks 1% = 4 pixels", b == want, str(b))
    b = box(numbered, "--trim-specks", "4")
    check("page number kept", b == "280x446+60+70", str(b))
    b = box(lined, "--trim-specks", "4")
    check("thin lines kept (beside the picture and on their own)", b == "327x400+20+70", str(b))
    check("blank page with dust: no box", box(blank, "--trim-specks", "4") is None)
    d = identify(blank, "--trim", "--fuzz", "10%", "--trim-specks", "4", "--skip-blank", "99")
    check("blank page with dust: blank with --skip-blank", d is not None and d["trim"]["verdict"] == "blank")
    p = run(blank, os.path.join(t, "b.avif"), "--trim", "--fuzz", "10%", "--trim-specks", "4", "--skip-blank", "99")
    check("blank page with dust: status 3 when encoding", p.returncode == 3, str(p.returncode))

    # --identify: the fields, and the encode with the same options has the kept size
    d = identify(dusty, "--trim", "--fuzz", "10%", "--trim-specks", "4", "--trim-margin", "5")
    ok = d is not None and d["width"] == W and d["height"] == H and d["orientation"] == 1
    ok = ok and d["trim"]["verdict"] == "cut" and d["trim"]["keep"] == "290x410+55+65" and d["trim"]["speck_cell"] == 4
    ok = ok and len(d["trim"]["corners"]) == 4 and all(c["rgb"] == [255, 255, 255] and c["lightness"] == 100
                                                         for c in d["trim"]["corners"])
    check("--identify fields", ok, json.dumps(d))
    out = os.path.join(t, "o.avif")
    p = run(dusty, out, "--trim", "--fuzz", "10%", "--trim-specks", "4", "--trim-margin", "5")
    check("encode = --identify's kept size", p.returncode == 0 and ispe(out) == (290, 410), str(ispe(out)))
    d = identify(dusty)
    check("--identify without --trim: the size only", d == {"file": dusty, "width": W, "height": H, "orientation": 1}, str(d))
    d = identify(dusty, "--trim", "--fuzz", "10%", "--trim-limits", "1%,5%")
    check("--identify: conditions decide the verdict", d is not None and d["trim"]["verdict"] == "whole" and
          d["trim"]["keep"] == "400x560+0+0", str(d))
    lst = os.path.join(t, "list.txt")
    open(lst, "w").write("\n".join([plain, dusty, numbered, blank]) + "\n")
    before = sorted(os.listdir(t))
    p = run("--batch", lst, "--identify", "--trim", "--fuzz", "10%", "--trim-specks", "4")
    rows = [json.loads(line) for line in p.stdout.strip().split("\n")] if p.returncode == 0 else []
    got = {os.path.basename(r["file"]): r["trim"]["box"] for r in rows}
    check("--batch --identify: one line per image", got == {"plain.png": want, "dusty.png": want,
                                                             "numbered.png": "280x446+60+70", "blank.png": None}, str(got))
    check("--batch --identify writes nothing", sorted(os.listdir(t)) == before)

    # errors
    for args in (["--trim-specks", "4"], ["--trim", "--trim-specks", "0"], ["--trim", "--trim-specks", "11%"],
                 ["--trim", "--trim-specks", "2.5"], ["--trim", "--trim-specks", "x"]):
        p = run(dusty, out, *args)
        check(f"error: {' '.join(args)}", p.returncode == 2, str(p.returncode))
    p = run(dusty, out, "--identify")
    check("error: --identify with an output file", p.returncode == 2, str(p.returncode))
    p = run("--batch", lst, "--identify", "--outdir", t)
    check("error: --identify with --outdir", p.returncode == 2, str(p.returncode))

    if magick:
        for img in (plain, dusty, numbered):
            for fuzz in ("0%", "10%"):
                m = subprocess.run([magick, img, "-fuzz", fuzz, "-format", "%@", "info:"], capture_output=True, text=True)
                b = box(img) if fuzz == "10%" else (identify(img, "--trim") or {}).get("trim", {}).get("box")
                check(f"magick %@ {os.path.basename(img)} fuzz {fuzz}", m.stdout.strip() == b, f"{m.stdout.strip()} vs {b}")
    else:
        print("(magick not found: ImageMagick comparison skipped)")

    shutil.rmtree(t, ignore_errors=True)
    print("FAIL: " + ", ".join(fails) if fails else "PASS")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
