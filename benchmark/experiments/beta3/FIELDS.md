# Beta 3 research · Field timing and a fixed release benchmark

Christi Kennedy · Ensomnia Labs · December 22, 2026

[Shared Rust core](https://github.com/groovybits/framealign/tree/0b1519f9fc97eedb14cd4bac8c81d3243d07b4e0) · [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/fcd59b7d6599cf40d7d6af10ae3c49403ee8106f) · [Case manifest](release-scope.json) · [Progress by source and recipe](field-progress.json) · [Pair evidence](fields2.json)

## What changed

Field 2 removed 18 wrong timestamps and kept all 16,099 correct matches from v50 on the fixed set. It recovered zero additional frames. All 18 errors came from reversed field order in development. Rejecting those pairs leaves three more comparisons with no score. Neither evaluation coverage nor the evaluation error count changed this round.

The first check required consecutive matches. It removed all 18, plus three of six incorrect pairs on later Akiyo footage. At 50 pictures per second the other three were at positions 75, 76 and 79. Field 2 allows a short gap if the offset stays constant, the full group fits in seven picture times, and no nearby independent match contradicts it. The rule checks 24 successive transitions on 2×2 luma sums. One phase shows backward motion while the other tracks forward. Motion measured two pictures apart must also agree. Irregular clocks, inadequate context and motionless transitions prevent the check. It can only veto a match. It cannot swap fields or create a replacement.

## Fixed benchmark

The release cohort contains **386 comparisons** from 13 non-reserve sources in [Benchmark 1.0](../../README.md). A comparison is one source and one transformation. The 11 dedicated artificial mixture cases from the earlier 397-case ledger are outside this cohort. On frame-rate conversions, only surviving originals can earn a match. Generated pictures cannot. New experiments stay outside these denominators. The two reserve sources stay closed until RC1.

[release-scope.json](release-scope.json) freezes the names, splits, categories, eligible counts and a SHA-256 of every case's decoded input hashes, rates, timestamps, edit map, boundary and exact target coordinates. The manifest SHA-256 is `9e8416512500aeca1afc578e7d40e3f1a84d8ed33d222ad64ec352eeddde6ba0`. [release_progress.py](release_progress.py) checks those inputs before comparing builds. Keep old evidence intact and publish any future scope change separately.

The Beta 2 and v50 rows reuse [saved maps](maps.jsonl) and the [v50 ledger](v50.json), restricted to the same inputs and rescored against the same truth. Field 2 ran the full cohort on the Rust CLI and both output pads of the Rust-backed FFmpeg framealign filter. Both input orders agreed. Count a target once. Native phalign has a different matcher. This benchmark does not measure it.

| Split and build | Correct / eligible | Coverage | Wrong time | Other ineligible outputs | Empty / cases with targets |
|---|---:|---:|---:|---:|---:|
| Evaluation · Beta 2 | 7,556 / 18,354 | 41.17% | 3 | 50 | 59 / 172 |
| Evaluation · v50 | 7,934 / 18,354 | 43.23% | 0 | 0 | 54 / 172 |
| Evaluation · Field 2 | 7,934 / 18,354 | 43.23% | 0 | 0 | 54 / 172 |
| Development · Beta 2 | 7,678 / 15,365 | 49.97% | 18 | 42 | 42 / 144 |
| Development · v50 | 8,165 / 15,365 | 53.14% | 18 | 0 | 34 / 144 |
| Development · Field 2 | 8,165 / 15,365 | 53.14% | 0 | 0 | 37 / 144 |

Beta 2's other ineligible outputs were ambiguous repeats at the correct source time. For a target with a wrong answer, the bar counts one wrong match. The unanswered count excludes that slot. Coverage uses every eligible target. Rejections at positions without a unique target are counted separately, so they cannot raise coverage. Compared with Beta 2, Field 2 gained 378 evaluation pairs and 487 development pairs without losing a correct coordinate. No accepted pairs fell outside the exact map in the fixed Field 2 run.

The 210 evaluation comparisons comprise 16 fully matched, 102 partially matched, 54 unanswered with targets and 38 without unique targets. The 176 development cases stay separate. These are short, repeatedly examined samples, including controlled transformations. They do not estimate the prevalence of errors in broadcasts.

## Remaining coverage

| Evaluation group | Correct | Eligible | Unrecovered | Share of misses |
|---|---:|---:|---:|---:|
| Fields and deinterlacing | 1,843 | 5,460 | 3,617 | 34.71% |
| Frame rate and timing | 1,074 | 3,660 | 2,586 | 24.82% |
| Edits and gaps | 2,600 | 4,194 | 1,594 | 15.30% |
| Levels, scale and graphics | 720 | 2,160 | 1,440 | 13.82% |
| Compression | 977 | 2,160 | 1,183 | 11.35% |
| Unchanged | 720 | 720 | 0 | 0% |

In reversed field order, neighboring source times cross. A strictly increasing path can represent at most 780 of the 1,560 reversed instants. Across all evaluation cases this caps a single ordered path at 17,574 of 18,354. The raw shortfall is 10,420. The distance to the mathematical ceiling is 9,640. That ceiling does not guarantee the pictures can be distinguished after encoding. Keep the original denominator.

For Beta 4, improve on 7,934 correct evaluation pairs and reduce the 54 empty comparisons. Preserve all correct pairs and exclude incorrect outputs. Check programs with shared graphics separately. The [suite plan](https://github.com/groovybits/videobench/blob/main/RELEASE.md#beta-3-to-stable) also covers cadence, audio, devices, packaging and independent review. A perfect score is a research goal. This is an opt-in experiment, with Beta 2 still the released suite.

## Additional controls

[Sixty comparisons](field-controls.jsonl) use frames 150 through 269 of Akiyo, Crew, Mobile, News, Foreman and Container at 50 and 60000/1001 pictures per second. Both directions and both tools ran on each build. These later windows reuse titles, and the Akiyo results informed the final rule. They are separate regression checks. They are outside the fixed release cohort.

Field 2 excluded all six remaining wrong timestamps from v50 and preserved 21 correct reversed-order pairs, 680 bwdif pairs, 648 yadif pairs and 979 progressive pairs. The twelve repeated-picture controls emitted nothing in either build and earn no exact recovery credit. On the initial Crew example, both input orders sent the same 117 pairs to VMAF, with mean 80.993. Akiyo with reversed fields produced no score.

A separate local installation demo makes two disjoint sequences with identical luma and different moving chroma ticks. Both research builds still admitted positions 0, 1, 38 and 39 in either order. These four existing boundary errors remain open outside the fixed comparisons. Zero observed wrong matches within a benchmark is not a guarantee for other media.

## Reproduction

From this directory with Python 3.11 or later, NumPy and the [assembly tools](../../README.md#reproduce-a-case), verify the committed ledgers without downloading video.

```sh
python3 -IB field_check.py
python3 -IB release_progress.py
python3 -IB field_controls.py
python3 -IB test_field_check.py
```

For a fresh run, follow the [source and cache instructions](../../RUNS.md). Use the original non-reserve files only. Follow the pinned adapter's [build instructions](https://github.com/groovybits/ffmpeg-phalign/blob/fcd59b7d6599cf40d7d6af10ae3c49403ee8106f/BRIDGE.md) against the core linked above. Put the CLI and patched executable under the names framealign and ffmpeg in FIELD. For the additional comparison, use the [previous core](https://github.com/groovybits/framealign/tree/7b6207230ad2f6dbba203319c4c1b9da3780db54) and [previous adapter](https://github.com/groovybits/ffmpeg-phalign/tree/913502fd7bfbdaa9c6b26c3ce926b6ca149d1ac2) in V50. Set CACHE and use a fresh OUT directory. Replay checkpoints require the same binaries and sources.

```sh
mkdir -p "$OUT"
python3 -IB release_replay.py --cache "$CACHE" --build "$FIELD" --out "$OUT/replay"
python3 -IB field_check.py --run "$OUT/replay"
python3 -IB field_controls.py --cache "$CACHE" --v50 "$V50" --fields2 "$FIELD" --out "$OUT/checks.jsonl"
python3 -IB field_demo.py --build "$FIELD" --cache "$CACHE"
```

The replay compares actual output pixels, pair indices, timestamps, distances, steps, hints and decoded input digests. A change of encoder can invalidate the input hashes. Child CPU measurements and build digests are recorded separately from deterministic trace equality. The demo requires libvmaf. No video is included in the ledgers.
