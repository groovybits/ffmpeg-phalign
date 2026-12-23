# What two neighboring edits do to same-clock matching

Christi Kennedy · Ensomnia Labs · Beta 7 research · December 22, 2026

**The timing can be right even when the pictures have changed.** In one new AVC test, both the Rust CLI and the Rust-backed FFmpeg filter returned frames 11 and 12 at the expected times even though we had edited both. When we kept those exact decoded pictures but replaced the rest of the delivery with the original encode, neither was returned. The surrounding pictures mattered.

We count each deliberately edited picture as ineligible for exact comparison, even if its time is correct. That is stricter than asking whether the same program is on screen. All indices start at zero. The numbers below belong to separate development controls. They do not change the fixed release benchmark.

## Shifting a three-frame window

The [earlier stage trace](STAGES.md#where-the-decision-changed) found six losses of Akiyo frame 11. These are three strengths at one source position in each of two recipes. Frame 11 still won the spatial comparisons after frame 12 changed, but frame 12 no longer won. The same-clock rule requires three adjacent winners and two motion checks.

We tried [shifting the window](flank-window.rs) one place, toward two neighbors that the existing algorithm could support without the new rule. The center still had to win and pass both replay masks. Neither a new proposal nor a clock alone could support another proposal. The other stages stayed in place. This experiment was separate from the [patch history test](HISTORY.md).

| [Instrumented Rust trials](flank-results.json) | Runs | Correct before | New correct | New wrong | Prior wrong | Previously correct lost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original deliveries | 2 | 132 / 227 | 17 | 0 | 0 | 0 |
| Re-encode after changing frame 12 | 6 | 390 / 675 | 63 | 0 | 0 | 0 |
| Substitute only decoded frame 12 | 6 | 390 / 675 | 51 | 0 | 0 | 0 |
| Also change decoded frame 11 | 24 | 1,556 / 2,676 | 184 | 20 | 0 | 0 |
| Change both source pictures, then re-encode | 18 | 1,206 / 2,007 | 138 | 17 | 2 | 0 |

The window recovered frame 11 on all six isolated runs and all six re-encodes. It also admitted **37 new wrong pairs** on the 42 challenges that changed frame 11 itself. All 37 involved that same source frame. The gains include other positions on the same short clips and cannot be added across runs as independent discoveries. We rejected the shift. The two errors in the last row already existed in the unmodified core, so we checked the native interfaces directly.

## Checking both native tools

We used the [Beta 7 preview pair](https://github.com/groovybits/videobench/blob/0492e9c081860da153013499268c1313ba013fbb/tests/suite/BETA7.md) without the window experiment. Each source change applies a six-level luma step to 16×12 pixels. The AVC and freeze recipes use the same Akiyo source but different rectangle locations. Both use x264 CRF 24, a 30-frame maximum keyframe interval and up to three B-frames. The second group below copies only the indicated pictures out of the double-edit decode. Every other frame comes from the original encode.

| [Input](paired-edits.json) | AVC indices returned among 11 and 12 | Freeze indices returned among 11 and 12 |
| --- | --- | --- |
| Original | 11 | 11 |
| Change only 11 before encode | **11**, 12 | **11** |
| Change only 12 before encode | Neither | Neither |
| Change both before encode | **11**, **12** | Neither |
| Substitute decoded 11 alone | Neither | **11** |
| Substitute decoded 12 alone | 11 | Neither |
| Substitute decoded 11 and 12 | Neither | Neither |

Bold indicates an intentionally changed picture. In the double-edit AVC case 126 of 192 samples within the first rectangle differed from the original decode, and 171 of 192 in the second. Maximum changes were seven and 21 levels respectively. The returned frames had measurable differences in the decoded samples even though the pair times agreed. All five errors entered through same-clock recovery in the corresponding stage traces. This experiment does not isolate any particular encoder prediction decision.

Ten newly checked comparisons gave **657 correct of 1,121 eligible and five wrong among 662 accepted** in each native tool. The four original and single-frame-12 controls already had verified maps, 262 correct out of 452 and zero wrong. We matched their saved map digests. Across the 14 comparisons that makes 919 correct of 1,573 and five wrong among 924 accepted. These are repeated interventions on one source. The new checks used both input orders, real input presentation times, distances, matched steps, gap hints and byte comparisons on both output pins. We count a comparison once. Native PHAlign and the browser player were outside this test.

## What a veto would cost

We examined provisional same-clock returns using the closest two accepted pairs before and after each one. The comparisons must keep the same offset within 12 pictures, with at most 2 ms of timing variation. Missing support leaves the original decision alone. We found sufficient context for 288 of the 428 same-clock returns in the 14 tests. All five errors had support.

The veto scans overlapping 12×8 luma and 6×4 chroma patches on a four-luma-pixel stride. It measures the absolute value of the signed mean error and compares it with the upper middle of four surrounding errors at that location. We also measured the cost on [39 other development cases](sync-cost.json) with progressive sources, comparable clocks, incomplete diagonal-only output and at least one accepted pair. These had 3,131 previously correct pairs. Of 573 same-clock pairs, 451 had sufficient context.

| [Proposed veto](sync-screen.json) | Errors caught out of five | Correct lost out of 919 | Correct lost out of 3,131 |
| --- | ---: | ---: | ---: |
| Patch bias above four levels | 5 | 114 | 415 |
| Bias above three with a jump above two | 4 | 14 | 335 |
| Also require 75% of samples off by two or more in the same direction | 4 | 0 | 283 |
| Also suspend for widespread differences at the 1/16 threshold | 0 | 0 | 0 |
| Adjust that threshold to 1/8 using these results | 4 | 0 | 0 |

The 283 losses included 116 pairs from field conversions, 105 with tickers, 52 from strong compression, six with level changes and four from HEVC conversions. Those transformations can be legitimate. We [suspended the veto](sync-local.json) if at least one sixteenth of any plane in any of the five pairs differed by at least four levels. That stopped all action. Raising the fraction to one eighth separated the four catches from those 283 losses **on these examples**. That fitted result required a new test.

## What survived compression

We froze the one-eighth setting. For each of five progressive development sources we made x264 deliveries at CRF 18, 28 and 32, in each case with and without two six-level luma edits before encoding. We chose nearby supported pictures close to the middle where available, otherwise a supported picture and its successor or indices 41 and 42. These are new encodes of familiar sources. They are separate from the release score.

| [Additional controls](sync-challenge.json) | Trials | Correct / eligible before | Edited pictures accepted | Screen would catch | Clean pairs it would lose |
| --- | ---: | ---: | ---: | ---: | ---: |
| Unmodified source | 15 | 1,521 / 1,800 | 0 | 0 | 4 |
| Adjacent source edits | 15 | 1,493 / 1,770 | 28 | 3 | 4 |

The lost pairs were the same four source positions on Portrait Quiet at CRF 32 in both groups. Those losses rule out the veto. The 28 errors among 1,521 accepted pairs in the edited group all had the correct time index. The problem was accepting intentionally modified content under an exact-picture rule.

**Twelve of the 30 rectangles had identical decoded luma samples to the clean encode at that location.** Ten of those 12 were returned. Three entire decoded deliveries matched their clean counterparts byte for byte, including the rest of the pictures and both chroma planes. These were Akiyo at CRF 32, Bus at CRF 28 and Landscape Active at CRF 32. Identical decoded pictures and times alone cannot determine which source history occurred. On the other six locally unchanged rectangles, differences elsewhere may still supply information. We retain all errors under the original definition and report the observability limit separately.

The [native verification](sync-native.json) checks each distinct decoded input and timestamp sequence with the original preview tools in both directions, comparing the complete map with the instrumented observer. Three identical comparisons reuse the verified result. Only the original outputs are native measurements. Every veto result is a projection. No veto or window extension is enabled.

## Reproduce

Use the [history setup](HISTORY.md#reproduce) through creation of clock-pool and the baseline observer. Use the [pinned Beta 7 CLI and filter](https://github.com/groovybits/videobench/blob/0492e9c081860da153013499268c1313ba013fbb/tests/suite/BETA7.md) for BUILD. The generators need the verified cache, the same FFmpeg and FFprobe 9.0.1 fixture tools and absolute paths. The native comparisons use the [same bounded staging](RIVALS.md#reproduce) and original disk guards. The first command checks the saved data without footage.

```sh
set -eu
python3 -IB flank-tally.py
rustc --edition=2021 -O --test -Dwarnings flank-window.rs -o "$out/window-tests"
"$out/window-tests"
python3 -IB flank-build.py "$CORE" "$out/flank"
set -- "$out/clock-pool" "$BUILD/ffmpeg" "$out/base"
python3 -IB flank-trial.py "$@" "$out/flank" --cache "$CACHE" --verify flank-results.json
python3 -IB paired-edits.py "$@" "$BUILD" --cache "$CACHE" \
    --checkpoints "$out/pairs" --verify paired-edits.json
python3 -IB sync-screen.py "$@" --cache "$CACHE" --verify sync-screen.json
python3 -IB sync-cost.py "$@" --cache "$CACHE" --checkpoints "$out/cost" --verify sync-cost.json
python3 -IB sync-local.py "$@" --cache "$CACHE" --verify sync-local.json
python3 -IB sync-challenge.py "$@" --cache "$CACHE" --verify sync-challenge.json
python3 -IB sync-native.py "$@" "$BUILD" --cache "$CACHE" \
    --checkpoints "$out/checked" --verify sync-native.json
```

The [trial](flank-trial.py) checks that initial pairs, timing hints and retained maps stay the same before the same-clock stage. The [paired edit test](paired-edits.py) checks native agreement. The [local projection](sync-screen.py), [development cost](sync-cost.py) and [picture-wide safeguard](sync-local.py) do not modify any pairs. The [new encoding recipe](sync-challenge.py) and [independent verification](sync-native.py) record their own denominators. Omit the final verification argument and path to print each generator's JSON. Use fresh checkpoint directories when changing inputs or builds.
