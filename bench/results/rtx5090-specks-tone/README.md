# --trim-specks, --identify and three tone operators on an RTX 5090

Raw results for the RESULTS section "Trim specks, identify and three tone operators (contributed by pickae)".
Environment: `env.txt`.

| File | What |
|---|---|
| `identity.txt`, `identity2.txt` | byte identity with `main` without the new options (`scripts/identity.sh`, `scripts/identity2.sh`) |
| `speed_off.txt` / `.jsonl` | interleaved speed, `main` vs a byte copy of `main` vs the branch, options off (`scripts/spd.py`) |
| `speed_on.txt` / `.jsonl` | the cost of the new options, and the `--palette off` check |
| `specks_vs_cc.txt` | `--trim-specks 4` vs a CPU connected-components filter on 4,009 scanned pages (`scripts/cc_boxes.py`, `scripts/specks_vs_cc.py`) |
| `specks_vs_reviewed_album.txt` | `--trim-specks 4` and plain `--trim` vs reviewed crops of a 53-page album (`scripts/specks_vs_reviewed.py`) |
| `tone_vs_imagemagick.txt`, `trim_specks_test.txt` | the two new tests' output |
| `san.txt` | compute-sanitizer (`scripts/san.sh`) |
| `fuzz.txt` | `scripts/fuzz_specks_tone.py`, two seeds |
| `ctest.txt` | the whole ctest, decoder gate included |

Image sets (not in the repository; the scripts take their folders):
- `ident/jpg`: 153 comic pages as JPEG, 53 of a colour album (1920 × 2698) and 100 of a black-and-white volume
  (about 2000 × 3000);
- `ident/photo`: the 100 JPEGs of `bench/images`;
- `gamut`: the 100 photos of `fetch_images.py`'s gamut set. 78 failed their hashes on download (the hosted copies have
  changed); unverified copies were used, which is enough for a main-vs-branch comparison;
- `ident/png`: 46 PNG and WebP images (scanned pages, the gate image, RGB 8/16-bit, RGBA, gray, WebP);
- the four volumes for `specks_vs_cc`: 4,009 scanned black-and-white pages with paper corners, PNG and JPEG.
