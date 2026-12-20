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
