# When a ticker keeps running through a cut

Christi Kennedy · Ensomnia Labs · December 21, 2026 · RC1 research

Two programs can show the same text without sharing a frame. One program can also lose five frames while the ticker keeps scrolling on a separate clock. The second situation fooled the earlier matcher on a low-motion shot. The [shared Rust check](https://github.com/groovybits/framealign/blob/c7681b27d58f5b841b46bc97d592c9e5202987de/regional/ticker.rs) withheld all 111 wrong pairs in these examples and preserved every previously correct program time. It did not recover missed frames.

## Program timing

Each row counts once per comparison. The Rust CLI and Rust-backed FFmpeg framealign filter were both measured in both input orders. They agreed on all pair maps. The [transport audit](../../transport.py) checks positions, distances, discontinuities, actual timestamps and the pixels delivered to both output pins. The native phalign filter and the default Beta 2 profile do not use this opt-in research check.

| Window set | Comparisons | Correct program times / eligible | Misses | Wrong / accepted before | Wrong / accepted after | Correct with identical source pictures |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Development](original.json) → [candidate](candidate.json) | 24 | 553 / 1,032 | 479 | 55 / 608 | 0 / 553 | 354 |
| [Disjoint](original-fresh.json) → [candidate](candidate-fresh.json) | 24 | 559 / 1,032 | 473 | 56 / 615 | 0 / 559 | 325 |

The 16 unrelated comparisons had no eligible pairs. Neither build emitted any, including the eight comparisons with identical moving strips on different programs. These controls provide no positive recall credit. Zero observed errors on two source titles cannot establish a general false-match rate.

| Same program, 8 comparisons per row | Correct before and after / eligible | Wrong before → after | Misses | Identical pre-encode pictures among correct pairs |
| --- | ---: | ---: | ---: | ---: |
| No ticker | 213 / 344 | 0 → 0 | 131 | 213 |
| Ticker edited with program | 324 / 344 | 0 → 0 | 20 | 324 |
| Ticker continues through deletion | 203 / 344 | 51 → 0 | 141 | 142 |
| Ticker seven frames ahead | 90 / 344 | 60 → 0 | 254 | 0 |
| Different text, colors, direction and speed | 103 / 344 | 0 → 0 | 241 | 0 |
| Ticker on one input | 179 / 344 | 0 → 0 | 165 | 0 |

[verify.py](verify.py) checks stream hashes, exact before and after coordinate sets and the independent deletion map. Every missed eligible pair counts as a miss, even when its place was taken by a wrong pair. The displayed wrong fraction uses accepted pairs as its denominator. Of 1,112 correct program times, 679 had identical pictures before compression. The other 433 have changed graphics. A downstream full-frame metric will also measure those graphics.

## What changed

When a broad lower strip dominates both decks, the matcher subtracts each deck's stationary picture and tests the upper three quarters for a single, well-supported timing jump. A first-pass pair is withheld only when its ticker favors the lock and its upper picture favors the other timing. It never adds a new pair. Inspect the CLI's `regional.ticker_conflicts` for coordinates. The [adapter](https://github.com/groovybits/ffmpeg-phalign/blob/04effcd94cf01e1faeea01a8b1c116f6bbaf7e97/BRIDGE.md) includes these in its detail veto count. This bounded check handles a short completed file with a small length difference and stable frame rates. It does not solve multiple edits, equal-length time shifts, arbitrary graphic positions or live clock tracking.

## Separate timing experiment

In [20 offline comparisons](timing.json), [timing.py](timing.py) used the length difference and searched every possible location of a single deletion. With different tickers the whole-picture test located the correct jump on 4 of 8 encodes. The area above the strip located it on all 8. Its left and right halves independently agreed at B21, where the source advances from A20 to A26. All three views abstained on 12 unrelated controls. These are four source windows at two geometries with the same deletion. The diagnostic knows which area to examine. It cannot identify individual blends, prove unmodified frames or add credit to either matcher. The next test should vary the edit and include competing cuts and repeated shots.

## Reproduce

Use the [benchmark prerequisites and source terms](../../README.md) with Python 3.11+, NumPy, FFmpeg and ffprobe. From the [pinned manifest](../../sources.json), place the Crew and Akiyo CIF files in CACHE. No reserve material is used. FFmpeg 9.0.1 generated both streams. The longer file uses MPEG-2 and the shorter uses H.264, both progressive 704×480 MPEG-TS at 30000/1001 with a 15-frame GOP. We compare a common center crop and a horizontally resized reference against a cropped candidate. In the 48-frame source, B omits original frames 21–25 and uses a new continuous clock. The windows start at Crew 192 and Akiyo 96, then Crew 48 and Akiyo 192 after freezing the candidate. The overlays are synthetic. All encodes of a window are related.

Use the [benchmark build instructions](../../Dockerfile), substituting these source pins for the two existing build_pair rows. The stock image uses earlier revisions. Place the matching executables in separate folders named by PRIOR and NEXT. The release version string alone cannot distinguish the research builds.

| Build | Rust core | FFmpeg adapter |
| --- | --- | --- |
| PRIOR · v32 | [7aed69b](https://github.com/groovybits/framealign/tree/7aed69bedfb1dadb0d930bfd1f3624b8c7aa4966) | [8bf4c24](https://github.com/groovybits/ffmpeg-phalign/tree/8bf4c24b1a9fcfcfa8f4a09f5efbe54fd90455b8) |
| NEXT · v33 | [c7681b2](https://github.com/groovybits/framealign/tree/c7681b27d58f5b841b46bc97d592c9e5202987de) | [04effcd](https://github.com/groovybits/ffmpeg-phalign/tree/04effcd94cf01e1faeea01a8b1c116f6bbaf7e97) |

Run in this directory. The first command verifies saved ledgers with the Python standard library. New encodes require the tools, matching builds and cache. Timing diagnostics check exact encoded digests, so changing encoder versions can prevent that replay.

```sh
set -eu
python3 -B verify.py
mkdir results
for variant in original candidate
do
    build=$PRIOR
    if test "$variant" = candidate
    then
        build=$NEXT
    fi
    set -- --build "$build/framealign" "$build/ffmpeg" --cache "$CACHE" --offline
    python3 -B run.py "$@" --out "results/$variant.json"
    python3 -B run.py "$@" --fresh --out "results/$variant-fresh.json"
done
python3 -B timing.py --cache "$CACHE" --out results/timing.json
python3 -B verify.py results
cmp timing.json results/timing.json
```

## Earlier checks

The [66 cut comparisons, 18 graphics comparisons and three quality records](../locked/) reproduced byte-for-byte on v33, including the six previously reported Crew blend errors. The Bus subset retained 69 of 86 clean frames and withheld all 36 tested blends. PSNR, SSIM and VMAF NEG matched on 102 retained pairs. Run the locked suite with NEXT set to v33, keeping its original PRIOR (v31) for the graphics runner, then compare its three JSON files to the committed locked ledgers. The broader benchmark was not rerun. These ticker results do not cover the separate non-regional chroma demo, which still accepts four wrong pairs.
