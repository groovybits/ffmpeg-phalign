# Cadence and neighboring frames

Ensomnia Labs · December 21, 2026 · Opt-in file research · RC1 remains open

[FrameAlign](https://github.com/groovybits/framealign/tree/2c3f71642492e4df8b54116d199ccf6f3492c711) · [FFmpeg](https://github.com/groovybits/ffmpeg-phalign/tree/158f5840d971992ee0e98e0b5bbaaefda6430e6c) · [Previous regional comparison](REGIONAL-RC.md) · [Results by mode and test](cadence-results.json) · [Target positions](cadence_targets.json)

## What changed

The Rust matcher recovered **27 of the 37 positions** withheld by the previous regional build on 24 fixed comparisons. Rust and the rebuilt FFmpeg graphs agreed. The 27 include 21 same-rate pairs and all six half-rate targets. The 37 came from one synthetic scene, Beacon. Several deliveries share pictures while the audio changes. Counting distinct source indices, this recovered nine of thirteen. These are results on a selected subset of misses.

| Fixed comparisons | Correct / 1,888 eligible | Coverage | Altered / ambiguous / wrong time accepted |
| --- | ---: | ---: | ---: |
| Beta 2 control with explicit guards | 1,527 | 80.88% | 17 / 12 / 0 |
| Prior pictures only | 1,619 | 85.75% | 17 / 12 / 0 |
| Current pictures only | 1,640 | 86.86% | 17 / 12 / 0 |
| Prior assisted | 1,634 | 86.55% | 17 / 12 / 0 |
| Current assisted | 1,661 | 87.98% | 17 / 12 / 0 |

Coverage counts correct, uniquely identifiable source pairs divided by eligible pairs. The 29 other acceptances were already present in the control. Of 1,690 total accepted by the assisted run, 1,661 qualify as correct (98.28%). Shared timestamps reproduced the assisted result on these same-origin files. This comparison cannot attribute the gain to sound. Conditional file recovery produced the same counts. The previously explored 1,671 would cover 88.51% but that approach admitted extra altered pictures in broader testing.

The ten remaining target observations cover four source indices. Seven are at index 29 near an edit, one at 42 in a repeat case, and two at 15 and 16 in the two-cut case. A proposed exception for the last picture before a cut also let through 5% and 10% mixtures of the preceding picture. We left it out. There are still 227 eligible misses across the fixed suite, including those ten.

## How the second check works

- The reciprocal regional search and existing locks stay in place. Replay, small-region disagreement, prior blend and prior color exclusions still apply.
- At a steady rate, two nearby locks must agree on the offset and both clocks must stay regular. Over seven pictures, compare the residual to motion at native resolution and over 2×2 luma averages. Require consistent motion support and check the directions before and after separately.
- At 2:1, at least four locks must agree on the sampling phase. Test nine slower positions against the intervening fast pictures. Separate limits on the two overlapping five-position spans prevent a mixture at a boundary from disappearing in the average. Only this path can look for motion support as far as 128 pictures on the fast deck.
- This remains a bounded file pass. Rebuild FFmpeg against the Rust revision above. The existing regional switches on `framealign` and `avalign` select it. Native `phalign`, live operation and installed defaults are unchanged.

## Additional checks

These rows reuse inputs and vary eligibility. Read them separately. Each counts a comparison once across both directions. Except where marked, the values refer to assisted recovery. The last column counts bad acceptances across the entire resulting map, including the initial pass.

| Test | Eligible | Prior correct | Current correct | Prior errors still present |
| --- | ---: | ---: | ---: | ---: |
| 10 marked or repeated scenes | 854 | 670 | 670 | 20 |
| 24 additional replay controls | 1,972 | 1,755 | 1,755 | 47 |
| 72 deliveries | 8,264 | 6,592 | 6,593 | 219 |
| 12 blend controls | 654 | 621 | 621 | 167 |
| 116 distinct blend variations | 5,920 | 4,605 | 4,641 | 931 |
| 18 isolated pre-cut mixtures | 1,440 | 1,018 | 1,042 | 4 |
| 22 half-rate variations, common clock | 522 | 242 | 280 | 108 |
| 16 independently designed cadence cases | 1,040 | 566 | 566 | 231 |

The cadence change introduced no new ineligible pair or loss of a correct pair in these checks. The 116 conditions are two sets of 48 and 72 with four overlaps. Of the 931 errors, 216 arose in prior assisted recovery. On the 22 half-rate cases, the first pass already had 40 errors and prior recovery added 68. The 198 chroma controls and 72 same-origin variants kept their previous results. The 30 file recovery checks retained all 3,204 eligible pairs with no extras. On the Beacon joint cut, the [example VMAF graph](REGIONAL-RC.md#repeat-the-comparison) scored 67 pairs, up from 63. A quality score on selected pairs cannot measure coverage.

## Why the release gate fails

The [independent 16-case test](CADENCE-HOLDOUT.md) fixes the truth before compression. It includes changing cadence, local blends, repeated content and audio offsets. Both research builds made the same decisions across 192 filter checks. The initial map already accepted 201 altered pictures and eight ambiguous occurrences. Assisted recovery then accepted 80 correct additions, **21 modified pictures and one ambiguous occurrence**. Twelve of the modified additions were at a splice, six affected only chroma near a hold and three were local 5% blends. Picture-only and shared-clock recovery each added ten modified pictures and one ambiguous occurrence. Audio and clock maps differed at 40 positions.

The next experiment should compare regional residuals against both adjacent frames in the affected luma and chroma areas. Track which correct additions would be lost before promoting a veto. Keep prior-map errors separate and reserve new footage for confirmation.

[Follow-up measuring local mixtures against 21 single-picture restorations](LOCAL-MIX.md)

## Reproduce

Follow the [build and fixture instructions](REGIONAL-RC.md#repeat-the-comparison). Use the previous Rust and adapter revisions linked there for BASE. Build the two revisions at the top of this report for NEXT. Each directory should contain its own `framealign` and `ffmpeg`. Set BRIDGE to the current adapter checkout. CLI13 and FF13 refer to the Beta 2 binaries. Run from this crate-test directory using Python with assertions enabled. The tests generate all inputs. Codec versions can affect results.

```sh
set -eu
export FRAMEALIGN_FFMPEG="$NEXT/ffmpeg"
set -- "$BRIDGE" "$BASE/framealign" "$BASE/ffmpeg" "$NEXT/framealign" "$NEXT/ffmpeg"
python3 -B cadence_targets.py "$@"
python3 -B regional_half_rate.py "$@"
python3 -B regional_pressure.py "$@" --all-modes
python3 -B regional_pressure.py "$@" --all-modes --all-graphs --isolated
set -- "$BRIDGE" "$CLI13" "$NEXT/framealign" "$NEXT/ffmpeg"
python3 -B regional_verify.py "$@" --previous-regional "$BASE/framealign"
python3 -B regional_verify.py "$@" --previous-regional "$BASE/framealign" --group frozen --file-recovery
python3 -B regional_blends.py "$@" --previous-regional "$BASE/framealign"
python3 -B regional_chroma.py "$@" "$BRIDGE/chroma-guard.json" --previous-regional "$BASE/framealign"
python3 -B delivery72_verify.py "$BRIDGE" "$CLI13" "$NEXT/framealign" --baseline-ffmpeg "$FF13" --graphs "$NEXT/ffmpeg" --strict-baseline --previous-regional "$BASE/framealign"
# This final check writes JSON and exits 1 on the documented existing failures.
python3 -B cadence_verify.py "$BRIDGE" "$BASE/framealign" "$BASE/ffmpeg" \
  --candidate-cli "$NEXT/framealign" --candidate-ff "$NEXT/ffmpeg" > comparison.json
```

The target audit checks the historical coordinates directly against generated truth. The main comparisons verify both input orders, the retained pair indices and distances, timestamps, steps, gaps, counters, and decoded output. The 116-case test checks FFmpeg on changed maps by default. Add `--all-graphs` to test unchanged ones too. The chroma checks run FFmpeg when recovery adds a pair. These tests describe specific controlled distortions. They do not estimate the frequency of errors on live programming.
