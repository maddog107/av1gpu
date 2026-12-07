#!/usr/bin/env python3
"""fuzz_new.py BIN N SEED: random pages and random combinations of the new options (--trim-specks, --identify,
--brightness-contrast, --sigmoidal-contrast, --modulate) with the existing ones.  Per iteration: --identify, then the
encode with the same options; checks: no signal / timeout, status 0 (or 3 = blank, or 2 = refused, with --identify
agreeing; 3 is also main's refusal of an output larger than AV1 can code), --identify's keep size = the encode's ispe size, the file decodes (ffmpeg / libdav1d) to that size.
Prints a line per failure and a summary."""
import json, os, random, struct, subprocess, sys, tempfile, zlib

BIN, N, SEED = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
rng = random.Random(SEED)
T = tempfile.mkdtemp(prefix="fz_", dir="/dev/shm")


def png(path, w, h, px, alpha, depth16):
    ch = 4 if alpha else 3
    rows = []
    for y in range(h):
        r = bytearray(b"\x00")
        for x in range(w):
            v = px(x, y)[:ch]
            r += b"".join(struct.pack(">H", c * 257) for c in v) if depth16 else bytes(v)
        rows.append(bytes(r))
    ct = 6 if alpha else 2
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 16 if depth16 else 8, ct, 0, 0, 0)) +
                           chunk(b"IDAT", zlib.compress(b"".join(rows), 1)) + chunk(b"IEND", b""))


def page():
    w, h = rng.choice([rng.randint(1, 40), rng.randint(40, 700)]), rng.choice([rng.randint(1, 40), rng.randint(40, 900)])
    paper = tuple(rng.choice([255, 250, 240, 0, 128, rng.randint(0, 255)]) for _ in range(3)) + (255,)
    rects = []
    for _ in range(rng.randint(0, 6)):
        rw, rh = rng.randint(1, max(1, w // 2)), rng.randint(1, max(1, h // 2))
        rects.append((rng.randint(-5, w), rng.randint(-5, h), rw, rh, tuple(rng.randint(0, 255) for _ in range(3)) + (rng.choice([255, 255, 0, 128]),)))
    for _ in range(rng.randint(0, 12)):   # specks
        rects.append((rng.randint(0, w), rng.randint(0, h), rng.randint(1, 4), rng.randint(1, 4), (20, 20, 20, 255)))
    noise = rng.random() < 0.2
    def px(x, y):
        for rx, ry, rw, rh, c in reversed(rects):
            if rx <= x < rx + rw and ry <= y < ry + rh:
                return c
        if noise and (x * 7 + y * 13) % 17 == 0:
            return tuple(min(255, max(0, v + ((x * y) % 21) - 10)) for v in paper[:3]) + (255,)
        return paper
    return w, h, px


def opts():
    o = []
    trim = rng.random() < 0.85
    if trim:
        o += ["--trim"]
        if rng.random() < 0.8: o += ["--fuzz", rng.choice(["0%", "3%", "10%", "25%", "60%", "1000"])]
        if rng.random() < 0.8: o += ["--trim-specks", rng.choice(["1", "2", "4", "8", "33", "1024", "0.5%", "1%", "10%"])]
        if rng.random() < 0.3: o += ["--trim-margin", rng.choice(["0", "5", "1%", "50%"])]
        if rng.random() < 0.3: o += ["--trim-limits", rng.choice(["1%,20%", "0%,100%", "5%,6%"])]
        if rng.random() < 0.2: o += ["--trim-lightness", rng.choice(["0", "80", "100"])]
        if rng.random() < 0.3: o += ["--skip-blank", rng.choice(["50", "99", "100"])]
    if rng.random() < 0.4: o += ["--brightness-contrast", rng.choice(["10x20", "-100x0", "0x100", "100x-100", "30", "-5x99.9", "0x0"])]
    if rng.random() < 0.4: o += ["--sigmoidal-contrast", rng.choice(["0", "0.0000000000001", "3", "20x0%", "50x100%", "5x30000", "100"])]
    if rng.random() < 0.4: o += ["--modulate", rng.choice(["100", "0", "200,0", "100,100,0", "150,300,77", "50,50,350", "100,100,300"])]
    if rng.random() < 0.2: o += [rng.choice(["--auto-level", "--negate"])]
    if rng.random() < 0.15: o += ["--level", "10%,90%"]
    if rng.random() < 0.3: o += ["--yuv", "444"]
    if rng.random() < 0.3: o += ["--depth", "10"]
    if rng.random() < 0.1: o += ["--lossless"]
    if rng.random() < 0.15: o += ["--resize", rng.choice(["50%", "x100", "300x300^", "7x7!"])]
    if rng.random() < 0.1: o += ["--grayscale", "Rec709Luma"]
    return o


def ispe(path):
    d = open(path, "rb").read()
    i = d.find(b"ispe")
    return struct.unpack(">II", d[i + 8:i + 16]) if i >= 0 else None


def decoded_size(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", path],
                       capture_output=True, text=True)
    try:
        s = json.loads(p.stdout)["streams"][0]
    except Exception:
        return None
    q = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-c:v", "libdav1d", "-i", path, "-frames:v", "1", "-f", "null", "-"],
                       capture_output=True, text=True)
    return (s["width"], s["height"]) if q.returncode == 0 and not q.stderr.strip() else ("decode error", q.stderr.strip()[:200])


fails = 0
stats = {"ok": 0, "blank": 0, "refused": 0}
for it in range(N):
    w, h, px = page()
    alpha, d16 = rng.random() < 0.15, rng.random() < 0.15
    img = os.path.join(T, "p.png")
    png(img, w, h, px, alpha, d16)
    o = opts()
    out = os.path.join(T, "o.avif")
    if os.path.exists(out): os.remove(out)
    tag = f"it {it} {w}x{h}{' alpha' if alpha else ''}{' 16-bit' if d16 else ''} {' '.join(o)}"
    try:
        pi = subprocess.run([BIN, img, "--identify"] + o, capture_output=True, text=True, timeout=60)
        pe = subprocess.run([BIN, img, out] + o, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        print("TIMEOUT", tag); fails += 1; continue
    if pi.returncode < 0 or pe.returncode < 0:
        print("SIGNAL", pi.returncode, pe.returncode, tag); fails += 1; continue
    if pe.returncode == 2:
        stats["refused"] += 1
        print("refused:", pe.stderr.strip().splitlines()[-1][:160] if pe.stderr.strip() else "", "|", " ".join(o))
        if pi.returncode != 2:
            print("identify accepted what the encode refused", tag, pe.stderr.strip()[:200]); fails += 1
        continue
    if pi.returncode != 0:
        print("identify status", pi.returncode, tag, pi.stderr.strip()[:200]); fails += 1; continue
    try:
        j = json.loads(pi.stdout)
    except Exception:
        print("identify output", tag, pi.stdout[:200]); fails += 1; continue
    t = j.get("trim")
    if pe.returncode == 3 and "larger than AV1 can code" in pe.stderr:
        stats["too large"] = stats.get("too large", 0) + 1   # (status 3 is also the size refusal, as on main)
        continue
    if pe.returncode == 3:
        stats["blank"] += 1
        if not t or t["verdict"] != "blank":
            print("blank status without a blank verdict", tag, pi.stdout.strip()); fails += 1
        continue
    if pe.returncode != 0:
        print("encode status", pe.returncode, tag, pe.stderr.strip()[:200]); fails += 1; continue
    if t and t["verdict"] == "blank":
        print("blank verdict but encoded", tag); fails += 1; continue
    got = ispe(out)
    if t and not any(x in o for x in ("--resize",)):
        kw, kh = (int(v) for v in t["keep"].split("+")[0].split("x"))
        if got != (kw, kh):
            print("keep size", t["keep"], "vs ispe", got, tag); fails += 1; continue
    ds = decoded_size(out)
    if ds != got:
        print("decode", ds, "vs ispe", got, tag); fails += 1; continue
    stats["ok"] += 1
print(f"SUMMARY seed {SEED}: {N} iterations, {fails} failures, {stats}")
