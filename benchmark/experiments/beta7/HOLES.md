# Short gaps on the fixed release maps

Christi Kennedy · Ensomnia Labs · Beta 7 diagnostic · December 22, 2026

**A timing check can rule out mistakes before looking at another picture.** It cannot prove identity. We found 677 plausible missing positions in evaluation and 341 in development. With the current picture requirements only 15 and zero respectively survived. These are proposals. No accepted map, quality score or release changed.

[Timing implementation](clock-pool.rs) · [Count audit](hole-budget.py) · [Saved timing totals](hole-results.json) · [Picture checks](hole-review.py) · [Counts by case](hole-counts.json)

## Start with the clocks

A video at 30000/1001 frames per second has intervals of about 33.37 ms. A container storing milliseconds may write 33, 34, 33. Requiring all intervals to match the first within a microsecond excludes many regular runs. The test allows at most one millisecond deviation from a straight line **at every timestamp** between the two bounding matches. Both decks must advance monotonically and agree in elapsed time within one millisecond throughout. Absolute start times may differ.

That wider clock test admitted 49 wrong evaluation positions and four wrong development positions. All came from reversed field order. For example, source 57 matching delivery 56 and source 59 matching delivery 58 seems to predict 58 matching 57. On the reversed sequence, delivery 57 actually came from 56. The two correct anchors are both on the same phase of an alternating sequence.

The Rust diagnostic requires at least one originally accepted match on each index parity at the same offset. It checks the two ends first, then searches at most 16 positions to either side, stopping at an offset change. Guesses cannot support later guesses. Only interior holes with one through four missing pictures on each side qualify. The algorithm consumes timestamps and matched indices, with no access to recipe names, source identities or edit maps.

| Timing proposals before picture checks | Evaluation correct / wrong | Development correct / wrong |
| --- | ---: | ---: |
| Equal gap lengths alone | 736 / 49 | 363 / 4 |
| Original microsecond rule | 120 / 31 | 96 / 4 |
| Millisecond clock rule | 693 / 49 | 343 / 4 |
| Millisecond rule plus both phases | **677 / 0** | **341 / 0** |

The last check ruled out all 53 incorrect proposals at a cost of 16 correct possibilities in evaluation and two in development. It did not remove an accepted pair. The parity condition was designed after inspecting the errors here. A local change inside a regular sequence can still pass both timing checks.

## Then check the pictures

[The replay](https://github.com/groovybits/videobench/blob/0492e9c081860da153013499268c1313ba013fbb/tests/suite/BETA7.md#fixed-replay) recorded identical Rust and FFmpeg maps in both directions and reproduced the [Beta 6 ledger](../beta6/audit-both.json). We used those existing coordinates from 210 evaluation and 176 development comparisons. The two interfaces share these observations. They do not count as twice the evidence.

We rebuilt only the 92 comparisons with timing proposals from the non-reserve source cache. We checked both image-sequence hashes, edit lineages, rates and timestamps against the measured ledger. The [picture review](hole-review.cjs) received decoded RGBA, the two clocks, existing matches and the timing pool. We required reciprocal regional separation, checked for competing pictures within 16 frames and applied the [temporal patch check](FIRST.md#testing-the-short-gaps). Both input orders agreed. The script verifies that additional coordinates cannot displace any earlier match.

| Evaluation problem | Cases with proposals | Timing candidates | Passed picture checks |
| --- | ---: | ---: | ---: |
| Edits and gaps | 24 | 208 | 11 |
| Fields | 8 | 204 | 3 |
| Picture changes | 8 | 159 | 0 |
| Compression | 6 | 89 | 1 |
| Rate and timing | 2 | 17 | 0 |
| **Evaluation** | **48** | **677** | **15** |
| **Development** | **44** | **341** | **0** |

All surviving proposals coincide with eligible missed coordinates. The timing step had already removed every incorrect proposal in this set, so this cannot establish the safety of the picture test. In [separate changed-picture controls](PIXELS.md#change-a-picture-where-the-first-pass-actually-left-a-hole), the same temporal rule offered six wrong additions on the native maps and seven on the web maps. The new timing rule also cannot certify a replacement that preserves cadence. Automatic recovery remains disabled.

The next test should count rejections at each picture check, especially for edits, low motion and field processing. Preserve the independent replacement controls. No source or target was added to the fixed benchmark.

## Reproduce

Use Rust 2021 edition, Python 3.11 or later with the [benchmark dependencies](../../README.md), Node 24 and FFmpeg/FFprobe 9.0.1. From this directory the first four checks use the saved maps and counts and need no video downloads.

```sh
set -eu
out=$(mktemp -d)
rustc --edition=2021 --test clock-pool.rs -o "$out/clock-tests"
"$out/clock-tests"
rustc --edition=2021 -O clock-pool.rs -o "$out/clock-pool"
node --test hole-review.test.cjs
python3 -IB hole-budget.py "$out/clock-pool" hole-results.json hole-counts.json
```

To reproduce the picture counts, point CACHE to the verified non-reserve [benchmark inputs](../../sources.json). The offline script processes one case at a time and checks for at least 16 GiB free plus the standard 256 MiB working allowance. It reports per-case counts as it goes. A run interrupted by the disk check after 91 cases finished with the single remaining case. The saved table contains final counts per case. Omit the verification argument to print full coordinates on a fresh run.

```sh
python3 -IB hole-review.py "$out/clock-pool" --cache "$CACHE" --scratch "$out" --verify hole-counts.json
```

To repeat just one comparison with a nonempty timing pool, append for example `--case foreman.replay`.
