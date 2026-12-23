# Can nearby matches explain a suspicious patch?

Christi Kennedy · Ensomnia Labs · Beta 7 research · December 22, 2026

The [previous experiment](STAGES.md#when-opposite-changes-cancel) restored matches next to a changed picture, but let changes to the proposed picture slip through. Bright and dark stripes can cancel in a signed average. Taking absolute values instead can penalize an unchanged textured edge. We asked whether the error at the **same location** on four previously matched pictures could tell the two apart.

## What counts as evidence

We used the eight rescued coordinates from the strongest isolated substitutions. Five deliveries on Akiyo and Portrait Quiet produced them. The insertion and replay use some of the same source pictures. There are only six distinct combinations of source and source index. All numbers below refer to development controls. No reserve footage or new benchmark targets are involved.

For each delivery, we reran both input orders through the instrumented, pinned Rust bridge with and without the earlier experimental retry. The baseline always keeps its original pairs. We compare only additional proposals and require the common pairs to retain their distances. The script stops if the trial drops a pair. The proposed coordinate, adjacent accepted coordinates, presentation times and pixels are available to the checks. Edited coordinates and known correspondences are reserved for scoring. Both orders must agree before a trial counts once.

Each proposal needs two already accepted pairs on each side within 12 pictures. A change of offset, a timestamp difference that departs by more than 2 ms from the proposed offset, or a crossing with an existing pair prevents the check. Another tentative match cannot provide support. This is a bounded file experiment. It needs future pictures and has no live latency measurement.

## Comparing like with like

For each position we compare the candidate pair's errors with those from the four surrounding pairs. We use the upper middle of the four historic measurements. A single unusually bad neighbor cannot set the threshold. We compare overlapping 8×8 patches of luma and the corresponding 4×4 patches on both chroma planes. We test three kinds of change.

* **Brightness or tint** uses the absolute value of the mean signed difference.
* **Error magnitude** uses the mean of absolute differences.
* **Spatial detail** uses the absolute coefficients of a two-dimensional Walsh–Hadamard transform. We compare each nonconstant component with the same component in the same patch on earlier and later pairs. A stripe can change one component even when the average stays flat.

Each measure permits an increase of two code values. A fourth check withholds the proposal if at least three quarters of a patch's samples have an absolute error increase of two levels or more. All four must pass. We also record the simpler individual checks and a fixed two-level baseline in [the first comparison](history-results.json). The stored peak vectors contain absolute signed mean, mean absolute error, their positive increases, largest positive nonconstant coefficient increase, and counts growing by at least two and at least three. Units are sums or counts on a 64-sample scale.

## What the square patches missed

| Interventions | Trials | Correct before retry | Unscreened additions, correct / wrong | Four checks, correct / wrong | With line check, correct / wrong |
| --- | ---: | ---: | ---: | ---: | ---: |
| Neighbor changed, center intact | 5 | 421 / 556 | 8 / 0 | 3 / 0 | 2 / 0 |
| Earlier brightness and stripe tests | 32 | 2,868 / 3,472 | 24 / 27 | 8 / 0 | 8 / 0 |
| Milder flat and horizontal changes | 48 | 4,302 / 5,208 | 36 / 45 | 12 / 0 | 12 / 0 |
| Checkerboards and thin horizontal lines | 48 | 4,302 / 5,208 | 36 / 48 | 12 / 8 | 12 / 0 |

The rows reuse the same eight sites. A test that changes one site can still recover a different unchanged neighbor. Adding rows would count the same pictures many times. No prior correct matches were lost. The simple fixed limit kept none of the eight clean proposals. With history, the four checks kept three but admitted eight wrong proposals. All eight came from thin lines. A two-row change of seven levels contributes only 1.75 levels to an eight-row average.

We then counted samples whose absolute error grew by at least three levels and whose current error had the same sign. The new check withholds a proposal if at least 75% of a span of 12 luma samples or six chroma samples meets both criteria. We check horizontal, vertical and both diagonal orientations. The Rust and NumPy implementations agreed on all 224 proposals in both orders. The [line results](history-lines.json) follow the proposal order in the first comparison.

The extra check blocked all eight remaining errors here and withheld one more clean proposal. The two clean survivors both used **Portrait Quiet frame 112 paired with frame 136**, once after an insert and once after a replay. That is one distinct source position. These tests informed the change, so they cannot establish that it generalizes.

## Fresh changes and full encodes

We kept the line check fixed. At each of the eight sites, we introduced a vertical line, a descending diagonal, a 4×4 square or a change to the source before a full encode. Each test modified only Y, Cb or Cr. Locations and signs were determined by a separate seed. We ran the original and retry maps again with no truth data. The line check then evaluated only the new proposals. The final column below includes all four square checks.

| [Independent shapes and encodes](history-pressure.json) | Trials | Correct before retry | Unscreened additions, correct / wrong | Screened additions, correct / wrong |
| --- | ---: | ---: | ---: | ---: |
| Earlier neighboring edit, fully re-encoded | 5 | 421 / 556 | 8 / 0 | 2 / 0 |
| Vertical line, two luma samples wide | 24 | 2,151 / 2,604 | 18 / 24 | 6 / 0 |
| Diagonal made of 2×2 cells | 24 | 2,151 / 2,604 | 18 / 24 | 6 / 0 |
| Small square, eight levels | 24 | 2,151 / 2,604 | 18 / 24 | 6 / 6 |
| 16×12 source change, six levels, re-encoded | 24 | 2,156 / 2,604 | 18 / 0 | 6 / 0 |

**The rule failed the small-square test.** Both occurrences of the surviving source position accepted an altered center on all three planes. On that group alone, the result was 2,157 correct with six wrong among 2,163 projected pairs. It preserved every previous correct pair. A 4×4 change occupies too little of both an 8×8 patch and a 12-sample line to count on either screen catching it.

For the full encodes we changed both the neighbor and the center in the source, then ran the benchmark's x264 recipe at CRF 24 with maximum keyframe intervals of 12 or 30 and up to three B-frames. All 24 decoded centers differed from their counterpart with only the neighbor changed. The unscreened retry already avoided every edited center here. The six extra correct matches came from other unchanged positions. The absence of new errors in this group gives no evidence that the screen corrected an encoder error.

The 101 further trials produced 152 proposals with sufficient context. Together the two studies checked 376 proposed pairs in Rust and NumPy. These are decisions on top of instrumented maps. The screen is outside the shipping engine. There is no new CLI, FFmpeg, browser or fixed-suite score. A release decision would require a fresh matched build, both native interfaces and an independent full replay.

## Reproduce

Start in this directory with Python 3.11 or later, NumPy and the [benchmark dependencies](../../RUNS.md). For the full experiment use [the previous setup](STAGES.md#reproduce). Set absolute paths for CORE, the pinned FrameAlign Git checkout, BUILD, the unmodified Beta 7 preview pair, CACHE, the verified offline development cache, and out, a fresh scratch directory. The measurements used FFmpeg and FFprobe 9.0.1 and Rust 1.100.1. Test drivers use the pinned core in temporary copies. The first two commands check the saved numbers and array operations without media, network access or compiled tools.

```sh
set -eu
python3 -IB history-tally.py
python3 -IB history-gate.py
: "${CORE:?}" "${BUILD:?}" "${CACHE:?}" "${out:?}"
mkdir -p "$out"
rustc --edition=2021 -O -Dwarnings history.rs -o "$out/history"
rustc --edition=2021 -O -Dwarnings --test history.rs -o "$out/history-tests"
"$out/history-tests"
rustc --edition=2021 -O clock-pool.rs -o "$out/clock-pool"
python3 -IB stage-build.py "$CORE" "$out/base"
python3 -IB stage-build.py "$CORE" "$out/color" --color
set -- "$out/clock-pool" "$BUILD/ffmpeg" "$out/base" "$out/color"
python3 -IB history-trial.py "$@" --cache "$CACHE" --verify history-results.json
python3 -IB history-rust.py "$out/clock-pool" "$out/history" --cache "$CACHE" --verify history-lines.json
python3 -IB history-pressure.py "$@" "$out/history" --cache "$CACHE" --verify history-pressure.json
```

The [trial generator](history-trial.py) uses the earlier verified clean and changed maps as cross-checks. The [Rust implementation](history.rs) sees five pairs of decoded pictures and no edit map. The [cross-check](history-rust.py) reproduces the measurements in both directions. The [new shapes and encodes](history-pressure.py) also compare the decoded center with the delivery before that edit. Omit a generator's final verification option and its path to print new JSON. The source footage stays outside Git.

The [same-clock experiment](FLANK.md) follows another cause of missing matches from the same investigation.
