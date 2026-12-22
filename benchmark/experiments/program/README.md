# Matching a program above two different tickers

Christi Kennedy · Ensomnia Labs · December 21, 2026 · RC1 research

The Rust CLI and the Rust-backed FFmpeg `framealign` filter recovered **96 of 241 missed program times** on eight comparisons with different scrolling text. Coverage rose from **103/344 (29.94%) to 199/344 (57.85%)**. The same build recovered 27 additional times when one ticker started seven frames ahead. All 1,112 prior correct positions survived. No incorrect positions were accepted in the 64 fixed comparisons or 72 additional tests. This is completed-file research with regional recovery enabled. Beta 2, native `phalign` and live operation are unchanged.

## Independent evidence above the strip

Both decks must show a broad, moving difference near the bottom. The [Rust pass](https://github.com/groovybits/framealign/blob/22b1b516103a872769d83b7c5095f06e668775e7/regional/normalize/program.rs) estimates horizontal crop from the top three quarters and tests the left and right halves independently. Both must locate the same deletion. Each half must then prefer the exact picture to every other candidate in both input directions. We require nearby support on the same side of the cut, motion evidence on both halves and no compact luma or chroma discrepancy outside the strip. No earlier match can move. See the [limits and reporting fields](https://github.com/groovybits/framealign/blob/22b1b516103a872769d83b7c5095f06e668775e7/CRATE.md#recovering-program-time-above-different-tickers).

The earlier [timing experiment](../ticker/#separate-timing-experiment) located eight jumps. A jump alone cannot tell which pictures were blended. Each of the 96 additions here was present in the final map in both interfaces and both input orders. We count a coordinate once. The [transport check](../../transport.py) verifies counts, coordinates, steps, distances, timestamps and both decoded output pictures.

## Fixed comparison

Each of the [two](v36/candidate.json) [window sets](v36/candidate-fresh.json) uses two titles and two geometries. We reuse the exact [v33 inputs and scoring](../ticker/#program-timing). The edited deck drops source frames 21–25. The most difficult overlays differ in text, colors, direction and speed. Rows for Crew and Akiyo below split the first row.

| Group | v33 correct | v36 correct | Eligible | Gained | Missed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Different tickers | 103 | 199 | 344 | 96 | 145 |
| ↳ Crew | 78 | 159 | 172 | 81 | 13 |
| ↳ Akiyo | 25 | 40 | 172 | 15 | 132 |
| Same ticker shifted in time | 90 | 117 | 344 | 27 | 227 |
| Four other conditions combined | 919 | 919 | 1,376 | 0 | 457 |
| All 48 same-program comparisons | 1,112 | 1,235 | 2,064 | 123 | 829 |

Of the 96 new times, 89 came from the four comparisons with a horizontal crop difference. The other seven came from common crops. Akiyo has little motion, leaving many frames without enough evidence for a unique match. The other 16 comparisons paired unrelated programs, including eight with identical moving tickers. Both builds returned zero pairs for these. These controls contribute no positive recall credit.

**Program time and picture fidelity are separate.** The number of accepted pairs with identical images before encoding remained 679. Every additional position had altered graphics. The [quality replay](quality.py) independently selected both full decoded frames at each of the [199 accepted positions](v36/quality-ticker.json) in the target group. Every per-frame PSNR and SSIM log entry and every VMAF NEG score matched the output of the real filter graph. Different text still contributes to the measured quality difference.

## Why 145 positions remain open

A [diagnostic build](trace.patch) replayed the eight target streams in reference-first order and reproduced every final pair. Both halves first agreed on the correct deletion in all eight clips. Of 145 remaining misses, **135 passed the local timing checks** before a motion check stopped them. The [per-coordinate trace](misses.json) records the first stop for each position. The order matters because a frame can fail more than one test.

| First stop | Count |
| --- | ---: |
| One half exceeded the motion bias limit after its noise allowance | 65 |
| One half had fewer than 12 moving blocks | 56 |
| Error pointed consistently toward a neighbor | 14 |
| A competing time was too close in one half | 8 |
| Too few nearby timings agreed | 2 |

These are valid source times that the matcher withheld. The next experiment should pool evidence over a short sequence in low-motion shots while keeping individual blend and repeat checks. A correct edit location cannot validate an individual frame.

## Weak blends after compression

We rejected two experimental versions. Averaging both halves hid opposing errors in one example. Enforcing independent motion checks and allowing for sparse motion removed two false accepts in Akiyo. That version recovered 108 of the target misses but accepted ten 4% blends when we added Bus. A 4% source blend can produce a much smaller measured shift after encoding. The final version also projects the residual onto the difference between the two neighboring pictures. A small consistent shift across many moving blocks can veto a candidate. The threshold is empirical because nearby blocks are correlated. This costs 12 potential recoveries on the original target compared with the rejected trial.

The [additional tests](challenge.py) use synthetic graphics, MPEG-2 and H.264 in 704×480 progressive MPEG-TS at 30000/1001. Each source window has 48 frames. Controls vary the deletion, use two cuts or none, repeat a section, shift the program, alter a color patch, raise the strip or switch programs. Repeated positions, missing frames, blends and patches have no unique acceptable target. An accepted match at any of these positions is an error. Frame indices below are zero-based.

| Group | Comparisons | v33 correct | v36 correct | Eligible | Wrong on v36 |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Crew and Akiyo controls](v36/challenge.json) | 28 | 0 | 370 | 1,010 | 0 |
| [4%, 8%, 12% blends](v36/sweep.json) | 12 | 0 | 217 | 420 | 0 |
| [Moved edit and blends](v36/stagger.json) | 8 | 0 | 137 | 272 | 0 |
| [Bus controls and blends](v36/bus.json) | 20 | 0 | 442 | 715 | 0 |
| [Separate Bus excerpt](v36/bus-stagger.json) | 4 | 0 | 97 | 136 | 0 |
| Total | 72 | 0 | 1,263 | 2,553 | 0 |

The 72 cases include **270 altered blend positions**, nine color patches and 36 positions in repeated sections. All were withheld. The no-edit, two-cut, repeat and shifted-window examples produced no pairs, including at their otherwise valid times. Silence on valid frames counts as a miss. First windows start at Crew 132, Akiyo 24 and Bus 82. The moved edit removes frames 26–31 on windows starting at Crew 240, Akiyo 240 and Bus 24. The last four Bus cases were run after the final change. All three titles informed development. Repeated encodes are correlated. These counts cannot predict accuracy across broadcasts.

## Earlier regressions

Replay the [locked tests](../locked/) with NEXT set to v36 and retain their original graphics baseline. The 66 cut cases, 18 graphics cases and three downstream metric ledgers matched v33 byte for byte, including the six remaining Crew blend errors. The fixed Bus display retained 69 of 86 clean times and withheld all 36 altered positions. The separate non-regional demo still accepts four wrong pairs. The [full benchmark](../../RESULTS.md) was not rerun.

## Reproduce

Use the [source terms and requirements](../../README.md) and the [pinned](../../sources.json) Crew, Akiyo and Bus CIF files. Set `CACHE` to their directory. The scripts use Python 3.11+, NumPy, ffprobe and the system FFmpeg for encoding. These ledgers used FFmpeg 9.0.1. An encoder change may produce different stream digests and stop the comparison. New runs default to a 16 GiB free-space reserve plus scratch space. Each encode is temporary.

The patched executables are separate from the assembly tools. Substitute these Rust and adapter revisions in the two `build_pair` lines of the [benchmark build](../../Dockerfile), in that order. Point `PRIOR` and `NEXT` at the respective executable directories. Both research builds report bridge.14. Use the revisions to identify them.

| Build | Rust core | FFmpeg adapter |
| --- | --- | --- |
| PRIOR · v33 | [c7681b2](https://github.com/groovybits/framealign/tree/c7681b27d58f5b841b46bc97d592c9e5202987de) | [04effcd](https://github.com/groovybits/ffmpeg-phalign/tree/04effcd94cf01e1faeea01a8b1c116f6bbaf7e97) |
| NEXT · v36 | [22b1b51](https://github.com/groovybits/framealign/tree/22b1b516103a872769d83b7c5095f06e668775e7) | [7d1df08](https://github.com/groovybits/ffmpeg-phalign/tree/7d1df0898d85b2de97f2e106eacaa2ef9e0f5f8a) |

Run in this directory. The first command checks the saved ledgers using only the standard library. Regeneration uses a new results directory and compares the fixed suite with the [previous v33 ledgers](../ticker/). The final commands require exact replay of the supplementary cases too.

```sh
set -eu
python3 -IB verify.py
mkdir -p results/v33 results/v36
for v in v33 v36
do
    build=$PRIOR
    if test "$v" = v36
    then
        build=$NEXT
    fi
    set -- --build "$build/framealign" "$build/ffmpeg" --cache "$CACHE"
    for group in controls sweep stagger bus bus-stagger
    do
        name=$group
        if test "$group" = controls
        then
            name=challenge
        fi
        python3 -B challenge.py "$@" --group "$group" --out "results/$v/$name.json"
    done
done
set -- --build "$NEXT/framealign" "$NEXT/ffmpeg" --cache "$CACHE"
python3 -B ../ticker/run.py "$@" --offline --out results/v36/candidate.json
python3 -B ../ticker/run.py "$@" --offline --fresh --out results/v36/candidate-fresh.json
python3 -B quality.py "$@" --results results/v36
python3 -IB verify.py results
for file in v33/*.json v36/*.json
do
    cmp "$file" "results/$file"
done
```

To reproduce the optional stop trace, set `CORE` to a repository containing the v36 Rust revision. Make a temporary copy to keep the instrumentation out of the normal binaries. Use the same `NEXT` FFmpeg and `CACHE` as above. The [diagnostic](diagnose.py) requires identical media digests and final maps.

```sh
set -eu
mkdir results/trace
git -C "$CORE" archive 22b1b516103a872769d83b7c5095f06e668775e7 | tar -xf - -C results/trace
(cd results/trace && git apply --no-index ../../trace.patch)
cargo build --release --locked --manifest-path results/trace/Cargo.toml --target-dir "$PWD/results/trace/target"
python3 -B diagnose.py --build "$PWD/results/trace/target/release/framealign" "$NEXT/ffmpeg" \
    --cache "$CACHE" --out results/misses.json
cmp misses.json results/misses.json
```
