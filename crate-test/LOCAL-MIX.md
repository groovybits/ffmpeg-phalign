# Can neighboring pictures separate compression from a partial blend?

Christi Kennedy · Ensomnia Labs · December 21, 2026 · Research toward RC1

The strongest response in a 3×3 grid could flag all 21 modified recoveries in the [cadence study](CADENCE-RC.md). At that setting it would also flag all 134 correct regional additions on the fixed comparisons. **No single high-score cutoff on any of the four measures below separated even one modified recovery while preserving all tested correct controls.** The warning remains a diagnostic. The matcher and release binaries are unchanged.

## Change only the proposed frame

We extended the [earlier single-frame restoration test](RESTORE.md) to assisted regional recovery in [FrameAlign](https://github.com/groovybits/framealign/tree/2c3f71642492e4df8b54116d199ccf6f3492c711) and [FFmpeg avalign](https://github.com/groovybits/ffmpeg-phalign/tree/158f5840d971992ee0e98e0b5bbaaefda6430e6c).

After locating each modified recovery by its pre-encode identity, we replaced only that delivered picture with the unmodified source. Neighboring edits, audio, timestamps and encoder settings stayed fixed. Each restoration was a separate re-encode. We checked that exactly one input row changed and the restored source identity was unique.

| Original edit | Restorations | Target changed after decode | Only target changed after decode | Clean target accepted |
| --- | ---: | ---: | ---: | ---: |
| 7% local blend after a splice | 12 | 12 | 4 | 12 |
| 17% chroma-only blend near a hold | 6 | 6 | 2 | 6 |
| 5% local blend | 3 | 3 | 3 | 3 |

The encoder preserved some difference at the target in all 21 cases. That alone cannot establish that a detector could tell which version contained a blend. In 12 cases the source edit also affected other decoded pictures. The largest change spanned 49 decoded positions in total. All 21 clean targets matched, 20 in recovery and one in the initial pass.

## Check the motion on both sides

At each accepted position, measure how much of the residual points toward a temporal neighbor. The neighbor must differ from the center by at least 48 luma levels or 24 chroma levels. The opposite neighbor must stay within 12 or 6 levels respectively. Sum the residual times the neighbor change, divide by the sum of squared changes and retain positive values. Require 16 supported luma samples or four supported samples per chroma plane. Use both temporal directions and both input orders. Zero means no positive evidence or insufficient support.

Compare the full luma plane with the largest value from nine regions. A value above 0.04 is an illustrative warning, independent of the authored percentage. It does not estimate a blend fraction reliably. The table counts positions flagged by that rule. Only the first column is a desired rejection.

| Strongest positive projection | Modified / 21 | Clean restorations / 21 | Correct cadence additions / 80 | Correct fixed additions / 134 |
| --- | ---: | ---: | ---: | ---: |
| Full luma | 9 | 6 | 39 | 133 |
| Grid luma | 10 | 8 | 42 | 125 |
| Grid chroma | 21 | 18 | 69 | 128 |
| Grid across all three planes | 21 | 18 | 72 | 134 |

The combined grid score rose in 14 matched comparisons, tied in three and fell in four when the blend was present. Its largest value on a modified position was 0.643227. One correct control scored 0.753759. The same overlap occurs for each measure. The maximum correct score is an in-sample bound on what a single greater-than threshold could reject here. Choosing a threshold from those controls would require independent validation.

## Limits and next test

Scoring focused on the 21 modified additions and their controls. It excludes the one ambiguous recovery and separates the initial map's 209 ineligible acceptances. The 16 original cadence files still yielded 566 correct out of 1,040 eligible and 231 ineligible out of 797 accepted. The 24 fixed comparisons yielded 1,661 correct out of 1,888 eligible and 29 ineligible out of 1,690 accepted. No pair was removed. The 21 new comparisons are controlled variants of known cases. The counts do not estimate typical broadcast error rates.

A single extreme response may come from an unrelated patch. Next, keep the direction and region attached to each measurement. Compare that region's residual over neighboring positions at the local cadence and test isolated edits separately. Require zero losses on correct recoveries, including the restored pictures, before trying a rejection rule in the shared Rust core.

[Follow-up on skipped pictures, motion direction and the 12 splice targets](SKIPPED.md)

## Reproduce

Follow the [cadence build notes](CADENCE-RC.md#reproduce) for NEXT and BRIDGE. Run from this crate-test directory with NumPy, Python 3.11 or later, FFmpeg with libx264 and ffprobe. Codec versions can change target counts. The report includes the source fixture digests and per-target measurements. No media is distributed.

```sh
python3 -B test_local_mix_probe.py
python3 -B local_mix_probe.py "$BRIDGE" "$NEXT/framealign" "$NEXT/ffmpeg" > observed.json
diff -u local-mix-results.json observed.json
```

[Probe](local_mix_probe.py) · [Score and symmetry checks](test_local_mix_probe.py) · [Recorded results](local-mix-results.json)

The run covered 61 generated comparisons and 122 assisted FFmpeg graph checks. The verifier checks both input orders, actual presentation timestamps, pair indices, Hamming distances, steps, gap hints, veto counters, output YUV bytes and aligned PCM or an explicit unknown offset.
