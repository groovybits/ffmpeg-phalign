# Does a skipped source picture leave a trace after a splice?

Christi Kennedy · Ensomnia Labs · December 21, 2026 · Research toward RC1

Only **five of twelve** modified recoveries near the test splice borrowed from a picture missing in the delivery. The other seven borrowed from a neighbor the delivery actually kept. A detector looking only for skipped pictures would miss that distinction.

[Earlier single-picture restorations](LOCAL-MIX.md) · [Matcher comparison](CADENCE-RC.md) · [Probe results](skipped-results.json) · [All-position controls](skipped-oracle.json)

[Follow the seven retained neighbors through the Rust and FFmpeg motion test](RETAINED.md)

## What we tested

The [Rust matcher](https://github.com/groovybits/framealign/tree/2c3f71642492e4df8b54116d199ccf6f3492c711) and [FFmpeg avalign](https://github.com/groovybits/ffmpeg-phalign/tree/158f5840d971992ee0e98e0b5bbaaefda6430e6c) retained their existing assisted recovery settings. This diagnostic reads their decisions without changing the map.

1. Look for an interval in which two source steps span one delivered step. Check presentation time differences within one millisecond in both directions. Clocks can have different origins. Timing alone cannot establish which picture was deleted.
2. In the faster deck, find the most energetic of nine regions where the middle picture differs from two similar endpoints. Require a change of at least 48 levels in luma or 24 in chroma, with endpoints within 12 or 6 levels. Require at least 16 supported luma samples or four per color plane. Choose the region using the faster deck alone.
3. Project the difference between the decks onto the middle picture's deviation from its two endpoints. The **direct** measure uses only the current residual. The **temporal** measure subtracts the residual at the other endpoint in the same region and direction. Take the strongest positive response. An unsupported position cannot trigger a warning.
4. Compare against a separate re-encode for each restored picture. Keep the audio, encoder, timestamps and all other edits fixed. Use the authored source identities only to score the result.

On four of the five splice targets with a skipped contributor, the temporal response was higher for the blend than for its clean counterpart. One tied. On the seven where the contaminating picture was retained, six tied and one was lower. The other nine local or chroma-only blend targets had no qualifying interval. These are repeated observations on two synthetic scenes.

## Why this remains a diagnostic

The highest temporal response across 134 correct fixed recoveries, 80 correct cadence recoveries and 21 accepted restorations was 0.072227. One modified recovery exceeded it at 0.073615. That small separation was measured on the controls used to choose the cutoff. The direct measure separated none. The scores are projections, not estimated blend percentages.

We then generated two moving color chips against fixed and scrolling textures. At 30 to 15 fps we tested both temporal directions, 7% and 15% local mixtures and clean controls at H.264 CRF 27 and 35. These 20 new comparisons reuse two sources.

| Temporal warning strictly above 0.072227 | Modified flagged | Correct flagged |
| --- | ---: | ---: |
| Prior recovery and restoration controls | 1 / 21 | 0 / 235 |
| New assisted recovery additions | 1 / 14 | 0 / 21 |
| Every authored position in those same new inputs | 53 / 448 | 10 / 512 |

The final row forces the known correspondence for measurement, including positions the matcher did not add. Its warnings include 52 of 224 stronger blends and only one of 224 weak blends. A broad veto would wrongly reject ten clean positions. The separate direct cutoff of 0.091035 flagged 46 modified positions and zero clean positions on the forced test, but none of the 14 modified additions actually accepted by the matcher. The rows overlap and should be read separately. No rule was enabled and no good pairs were lost.

| Existing assisted maps | Eligible | Correct | Missed | Ineligible / accepted |
| --- | ---: | ---: | ---: | ---: |
| 16 cadence comparisons | 1,040 | 566 | 474 | 231 / 797 |
| 24 fixed comparisons | 1,888 | 1,661 | 227 | 29 / 1,690 |
| 20 new chip comparisons | 512 | 227 | 285 | 199 / 426 |

Of the 199 ineligible acceptances on the new stress inputs, 185 were already in the first pass. The probe targets additions only. The high error count describes deliberately mixed material. It does not estimate error frequency in ordinary programming.

Next test the seven retained-neighbor cases by comparing the same local motion against the actual next delivered picture. Keep skipped and retained contributors separate and test the new rule against the ten clean counterexamples before considering any change to scoring.

## Reproduce

Use the [cadence build instructions](CADENCE-RC.md#reproduce) for NEXT and BRIDGE. From this crate-test directory run with Python 3.11 or later, assertions enabled, NumPy, FFmpeg with libx264 and ffprobe. Encoder versions can affect the results.

```sh
python3 -B test_skipped_probe.py
python3 -B skipped_probe.py "$BRIDGE" "$NEXT/framealign" "$NEXT/ffmpeg" > observed.json
python3 -B skipped_oracle.py "$BRIDGE" observed.json > all-positions.json
diff -u skipped-results.json observed.json
diff -u skipped-oracle.json all-positions.json
```

The [probe](skipped_probe.py) checks both input orders on 60 generated comparisons plus 21 restorations, including 162 FFmpeg graphs. It verifies timestamps, indices, distances, steps, gaps, veto counts, picture bytes and PCM or an explicitly unknown offset. The separate [all-position check](skipped_oracle.py) verifies the generated input digest and never supplies a known path to the matcher. [Unit controls](test_skipped_probe.py) exercise both signs, all nine regions, all three planes, clock offsets, boundaries and missing motion.
