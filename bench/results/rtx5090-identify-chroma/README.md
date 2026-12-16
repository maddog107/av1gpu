# --identify-chroma on an RTX 5090

Raw results for the RESULTS section "Identify chroma (contributed by pickae)". Environment: `env.txt`.

| File | What |
|---|---|
| `test.txt`, `ctest.txt` | the new test's output; the whole ctest, decoder gate included |
| `identity.txt`, `identity2.txt` | encodes without the option: byte identity with the base build (`scripts/identity.sh`, `identity2.sh`) |
| `identity_identify.txt` | `--identify` lines: the base build's without the option, and with it once the two fields are removed (`scripts/identity_identify.sh`) |
| `speed_off.txt`, `identify_off.txt` | interleaved speed without the option: base, a byte copy of base, branch (`scripts/spd.py`, `identify_cost.py`) |
| `identify_on.txt`, `identify_all.txt` | the option's cost, per book and for all pages in one batch (`again`: the first command repeated) |
| `chroma_vs_cpu_444.txt`, `chroma_vs_cpu.txt` | both fields against libjpeg-turbo's decode, with `--yuv 444` and at the default 4:2:0 (`scripts/chroma_vs_cpu.py`) |
| `where_the_time_goes.txt` | load of the JPEG engines and the compute units during a run; one CPU core's decode and statistic |
| `fuzz.txt`, `san.txt` | `scripts/fuzz_chroma.py`, two seeds; compute-sanitizer (`scripts/san.sh`) |

Image sets (not in the repository; the scripts take their folders): nine comic books, 1,698 JPEG pages (8,569 MP):
`colour1`..`4` colour albums, `manga1` black-and-white pages stored as three components, `manga2` a coloured volume,
`scans1` black-and-white scans as one-component JPEGs, `scans2` old colour prints, `novel1` a colour graphic novel.
`ident/jpg` is 105 of those pages, `ident/png` 49 PNG and WebP images made from them (8 and 16 bits, RGBA),
`ident/photo` the 100 JPEGs of `bench/images`, `gamut` 22 photos of the gamut set.
