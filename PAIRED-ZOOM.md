# A clean control for the 15% blend

How often does the matcher accept a blend when it can also find the clean picture at that position?

This regression test uses the 80-picture zoom from [test_detail.py](test_detail.py). The reference is lossless. One H.264 encoder run gets the clean sequence. A separate run gets the same sequence with 15% of the next picture mixed into positions 29 through 51, inclusive. Indices start at zero. The script checks both input orders and counts the forward result once. The Rust CLI and the patched FFmpeg filter agreed on each pair, distance and timing step for all three modes in both directions. Each encode uses the veryfast preset and one encoder thread.

| H.264 | Clean matches in 29–51 | Blends accepted in 29–51 | Blends withheld by the motion check | Clean matches outside 29–51 in each run |
| --- | ---: | ---: | ---: | ---: |
| CRF 27 | 23/23 | 2/23 | 21 | 57/57 |
| CRF 39 | 23/23 | 22/23 | 0 | 47/57 |

With texture recovery and the blend guard on, the matcher accepted both the clean and the blended versions of 22 pictures at CRF 39. It left position 49 ambiguous. The ten misses outside the edited interval occurred at indices 70–79 in both runs. At CRF 27, only the last two blends at 50 and 51 passed as matches. All accepted pairs in this test used the same reference and candidate index.

This example shows how an otherwise correct frame map can include the wrong picture for quality scoring. All blended pictures count as false accepts if paired. The other 57 pictures are the only eligible pairs in the edited clip. Inter-frame compression can affect neighboring pictures too. The two runs share a source scene and do not measure performance on unseen footage.

## Reproduce

Use the [research build](BRIDGE.md), NumPy and FFmpeg with mandelbrot, FFV1 and libx264. From the directory containing both test scripts, run the following with a new output filename.

```sh
python3 -B test_paired_zoom.py "$CLI" new-paired-zoom.json --filter "$FF"
```

[Recorded measurements](paired-zoom.json) include the baseline, texture recovery alone and both checks together. The file records the binary and generator hashes, configuration and gap reasons.

## Does a larger thumbnail help?

The next diagnostic assumes the correct positions are known. It deliberately skips the matcher and checks only whether a seven-frame window shows a consistent time shift. It compares 16 × 16 averaged brightness grids with all 32 × 32 samples. It discounts brightness, contrast and translation. The same thresholds apply at both sizes. The center needs three neighbors on either side, each with one additional frame for the derivative. The outer four frames on each end are excluded.

The inputs use zoom, weave, shapes and spiral at CRF 27, 34, 39 and 41. Each of the 16 conditions has 23 mixed positions and 121 clean positions across the two encodes. The 121 come from 72 testable positions in the clean encode plus 49 outside the edited part of the other encode. These are repeated observations on four synthetic scenes.

| Brightness samples | Blends flagged out of 368 | Clean pictures flagged out of 1,936 |
| --- | ---: | ---: |
| 16 × 16 | 265 | 105 |
| 32 × 32 | 274 | 118 |

Doubling each dimension caught nine more blends overall and flagged 13 more genuine pictures. At CRF 39 in the zoom, the larger grid caught 18 of 23 blends but also flagged 11 positions in the untouched control. These are signal measurements at known positions. The matcher may already leave some positions unpaired. Do not subtract these counts from the filter's error totals. This rule remains outside the engine.

A better next test would measure how the time shift changes from a nearby clean stretch, with separate controls for slow pans and encoder drift. Do not carry evidence through a cut or cadence change. Run the [study](study_blend_context.py) with the same Python and FFmpeg setup to compare against the [recorded rows](blend-context.csv).

```sh
python3 -B study_blend_context.py new-context.csv
```
