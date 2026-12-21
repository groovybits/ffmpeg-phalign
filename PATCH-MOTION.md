# Where does a weak edit survive compression?

Christi Kennedy · Ensomnia Labs · December 20, 2026

A 5% blend on a moving pointer changed 32 decoded samples at CRF 39. All 32 survived in the 128 × 72 grid. The 32 × 32 grids of the entire clean and edited deliveries were identical. At CRF 28 the same edit changed 34 fine-grid samples and **all 34 fell outside the tile with strongest motion**. Choosing one tile discarded the evidence.

These counts compare an edited delivery with a separately encoded clean control. The matcher sees only the two videos being aligned. Seeing a difference with the help of a clean control does not establish that the edit can be identified from those two videos.

## Where the samples went

Each entry counts changed Y, Cb or Cr samples at a zero-based delivery position. The last column includes the selected 8 × 8 tile and its eight neighbors on the fine grid. Counts depend on sampling and encoder settings.

| Subject and 5% edit | CRF | Index | Decoded | 32 × 32 | 128 × 72 | Selected tile | 3 × 3 tiles |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Shuttle, eight frames | 28 | 19 | 39 | 1 | 27 | 0 | 27 |
| Shuttle, eight frames | 28 | 20 | 313 | 21 | 170 | 12 | 170 |
| Shuttle, one frame | 28 | 22 | 0 | 0 | 0 | 0 | 0 |
| Pointer, one frame | 28 | 22 | 86 | 6 | 34 | 0 | 34 |
| Pointer, one frame | 39 | 22 | 32 | 0 | 32 | 32 | 32 |
| Pointer, eight frames | 39 | 19 | 0 | 0 | 0 | 0 | 0 |
| Pointer, eight frames | 39 | 20 | 0 | 0 | 0 | 0 | 0 |

The shuttle at index 19 was a false [gap proposal](GAP-ORDERS.md). Index 20 was already a false anchor in the Rust map. The new patch check withheld both in the inspection test. It also withheld both clean counterparts. That result shows uncertainty. It does not identify either blend. The isolated shuttle pulse at CRF 28 produced the same decoded video as its clean control. No pixel comparison can distinguish that pair of histories.

## What the probe measures

The [Rust diagnostic](https://github.com/groovybits/framealign/blob/f2910342c93cb26876c1af2abe65c03f09bee9c4/patch_motion.rs) reads three consecutive pictures from each side, with no source IDs or clean controls. Each fine comparison needs 165,888 bytes of input. It runs outside both matchers. The test harness buffers clips for verification.

1. Measure change to the previous and next picture on both streams. Require agreement in both directions using the [swap test](test_gap_orders.py). Evaluate the whole grid and a single tile separately. Choose the tile with the strongest weaker step, measured on the mean picture of the two streams.
2. Estimate background error from the upper median squared residual of the quieter half of the tiles, with a floor of one squared level per sample. Require the weaker step energy to reach 16 times that background and the excess residual to stay within 1/16 of the step energy.
3. Project the center residual onto each step. Test phase limits of 1/40 and 1/80 of a step. Independently project onto the direction from the previous picture to the next after removing its component along the local second difference. Require at least a quarter of the direction’s energy to remain and a shift of at most 1/80. The combined rule requires this directional check and both 1/40 limits.

## Recovery and its limits

The 30 comparisons use a shuttle, a new thin striped pointer and a slow color target. They include copied material, opposite source ticks, missing pictures with a hold, and mixtures. H.264 uses CRF 22 against 28 or 39. The slow controls also include lossless pairs. The 14 shuttle comparisons reuse the [earlier schedules](gap-orders.json) and verify their maps. They are repeated measurements.

| Unchanged matcher | Correct | Missed / eligible | Wrong / emitted | Ambiguous copies |
| --- | ---: | ---: | ---: | ---: |
| Rust CLI and Rust-backed FFmpeg | 624 | 1,078 / 1,702 | 25 / 654 | 5 |
| Native PHAlign, window 32 and SADD | 0 | 1,702 / 1,702 | 0 / 0 | 0 |

The figures cover these deliberately difficult subjects only. Native PHAlign emitted no pairs, so its precision is undefined. Both input orders agreed. The Rust filter’s matched indices, distances, steps, source timestamps and decoded pixels were checked against the CLI and the input pictures.

Among 111 reciprocal suggestions inside equal-offset gaps, 93 were correct and 18 were wrong. The motion order check on the fine tile passed 91 correct and all 18 wrong. The background test left ten correct. The combined rule left seven correct and zero wrong. **All seven were the same shuttle position, index 44, across seven edits.** The whole-frame checks and the coarse tile produced no combined passes. The new pointer contributed zero recoveries.

A separate test forced comparison at positions 18 through 27 on every clip, including cases with no anchors. Of 146 correct, 152 wrong and two ambiguous comparisons, the fine tile’s combined rule passed 21 correct and ten wrong. All ten errors involved slow color motion with an effective shift near 1% of a step. These inspection positions overlap the gap test and cannot be added to it. We kept every proposal out of scoring. Both filters and the standalone matcher gained and lost zero pairs.

The next test is to compare a small neighborhood around the motion peak against quiet tiles with similar texture. The four nonzero examples above show where evidence survived. A new test must still distinguish edits from ordinary compression without seeing the clean delivery.

## Reproduce the measurements

The [saved evidence](patch-motion.json) records both maps, edit schedules, gap ranks, changed positions and measurements. Run the [independent recount](verify_patch_motion.py) in this directory with Python 3.10 or newer. Regeneration also needs NumPy, rustc, FFmpeg with libx264, ffprobe and the [paired bridge.10 binaries](BRIDGE.md#reproduce-the-build) in `CLI` and `FF`. Use an empty output path. The [video test](test_patch_motion.py) checks the old shuttle maps, which can vary with encoder versions.

```sh
python3 verify_patch_motion.py
git -C ../framealign-core show f2910342c93cb26876c1af2abe65c03f09bee9c4:patch_motion.rs > probe.rs
rustc --edition=2021 -O -C overflow-checks=yes probe.rs -o probe
python3 test_patch_motion.py "$CLI" "$FF" ./probe new-patch-motion.json
python3 verify_patch_motion.py new-patch-motion.json
python3 patch_coverage.py new-patch-motion.json
```

In each evidence row, the first two numbers are left and right indices. The next two lists hold the 32 × 32 and 128 × 72 results. Each starts with the raster tile number and background error per tile. Six flags follow for the whole grid and six more for the selected tile, in the order printed by the recount. The [coverage test](patch_coverage.py) regenerates the clean controls solely for evaluating the location of the changed samples.
