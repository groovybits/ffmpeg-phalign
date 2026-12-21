# Can parts of the picture resolve a frame tie?

Christi Kennedy · Ensomnia Labs · December 20, 2026

On 102 generated comparisons, choosing small regions by motion identified 274 correct pairs the shared matcher had left open. A 256-bit fingerprint of the entire picture found 193. Motion selection also proposed 420 wrong pairs and two repeats. It is useful for finding candidates, but insufficient for scoring. The standalone application and both filters keep their existing decisions and defaults.

## Where to look

A fixed box helps when the action stays inside it. With a small moving graphic on a still background, the broadcast layout proposed 82 correct pairs and 125 wrong ones. Motion selection proposed 71 correct and 84 wrong. When a subject crossed the center lines, fixed boxes found just three correct pairs. Motion selection found 109 correct, 157 wrong and one repeat.

The [Rust probe](https://github.com/groovybits/framealign/blob/6e242b4b6c9d9c277009b563738a4117262a961d/region_probe.rs) runs the shared matcher with context and replay screening. Only endpoints marked ambiguous in both streams may form a proposal. Each direction independently ranks all nonflat rivals within 96 positions and eight bits of the query's 64-bit whole-picture hash. A winner must be unique and reciprocal, and fit between the existing matches in both streams. Rival proposals can still cross one another. These counts describe separate experiments and cannot be added together.

| Candidate ranking | Correct | Wrong | Repeated |
| --- | ---: | ---: | ---: |
| Whole frame, 64 bits | 34 | 312 | 0 |
| Whole frame, 256 bits | 193 | 609 | 1 |
| Top, bottom, left and right halves | 136 | 544 | 1 |
| Four quadrants | 161 | 550 | 1 |
| Two upper corners and two halves of the bottom quarter | 90 | 301 | 0 |
| Whole frame, then halves on ties, then quadrants on remaining ties | 124 | 592 | 1 |
| Up to four motion-selected regions | 274 | 420 | 2 |

The hierarchy added 90 correct, 280 wrong and one repeated proposal relative to the 64-bit ranking. It preserves any strict whole-frame winner, including incorrect ones. Each fixed layout has four 64-bit hashes. The larger whole-frame control thresholds the first 16 × 16 DCT coefficients around their mean with DC cleared. All use the same 32 × 32 luma samples. Expanding a crop by repeating samples adds no detail.

Each motion query ranks a 4 × 4 grid of regions by the stronger of two changes, to the previous and next picture. Each change has its regional mean removed. Keep up to four regions with at least four levels RMS of change, breaking tied scores in raster order. The other stream chooses independently. Require at least one common selected region. This uses up to 256 bits **per direction** for ranking. Selecting the regions and preparing the other frame's corresponding hashes cost extra work. The offline experiment precomputes all layouts and has no live performance claim.

Two flat patches abstain. A flat patch opposite a textured one costs 32 bits. Except for the tie breakers, reject average distances above eight changed bits per 64. A solid hold can establish a duration while leaving individual copies indistinguishable. No proposal appeared in the solid controls or between unrelated programs with a shared score box and crawl.

## Testing neighboring pictures

The shared CLI and Rust-backed FFmpeg filter agreed in both orders. They returned 1,617 unique correct pairs out of 2,212 eligible, missing 595. Of 3,458 accepted, 1,779 were wrong and 62 were ambiguous copies. These deliberately difficult inputs include entire sequences with no possible exact match. They measure a failure mode, not its frequency in a broadcast.

| Additional requirements on motion proposals | Correct | Wrong | Repeated |
| --- | ---: | ---: | ---: |
| Center of three consecutive motion proposals at the same offset | 107 | 111 | 0 |
| Also require compatible change on each side of the center | 78 | 45 | 0 |
| Also require an existing pair at the same offset within 12 positions | 51 | 36 | 0 |

For the second check, use all blocks changing by at least four levels RMS on both sides. Remove each block's mean change. Require four times the dot product to exceed the sum of the two squared norms. Project the centered error onto the mean change and require an absolute shift no greater than 1/8 frame. Check incoming and outgoing changes separately.

The last rule selected 0 correct and 0 wrong among the 56 [earlier comparisons](TWO-CLOCKS.md), 29 correct and 25 wrong among the 28 new crossing and score-box trials, and no pairs on four negative controls. After choosing those checks, I added 14 comparisons on a rotating sweep. It produced 22 correct and 11 wrong proposals. **All 36 wrong proposals involved a blend.** Fourteen were 5% blends, 14 were 15%, four were 25%, and four followed a cut. Motion was sufficient to suggest timing in these cases. The center picture still needs an independent check before quality measurement.

## Reproduce

[Generator and parity checks](test_regions.py) · [Maps, votes and source IDs](regions.json) · [Independent recount](verify_regions.py)

Use Python 3.10 or newer for the recount. For full reproduction follow the [bridge build](BRIDGE.md#reproduce-the-build) with CLI and FF set as shown there. The revision below adds standalone diagnostics to the same scoring code.

```sh
python3 verify_regions.py
git -C ../framealign-core switch --detach 6e242b4b6c9d9c277009b563738a4117262a961d
rustc --edition 2021 --test ../framealign-core/region_probe.rs -o region-tests
./region-tests
rustc --edition 2021 -O ../framealign-core/region_probe.rs -o region-probe
python3 test_regions.py "$CLI" "$FF" ./region-probe new-regions.json
cmp new-regions.json regions.json
```

The generator uses 256 × 144 limited-range YUV420P at 30000/1001 fps, x264 veryfast, one encoding thread, reference CRF 22 and comparison CRF 28 or 39. Tested on Apple silicon with FFmpeg 9.0.1, Rust 1.100.1 and NumPy 2.5.2. Different codec builds may yield different bytes. Both input orders check shared indices, distances, timestamps, steps and full output bytes. Proposals use only thumbnails and the shared decisions. Source IDs are reserved for scoring.

Each vote stores two zero-based indices and a bit mask. The weights are 1 for whole 64, 2 for whole 256, 4 for halves, 8 for quadrants, 16 for broadcast boxes, 32 for motion, 64 for the hierarchy, 128 for the three-frame change check and 256 for the additional anchor. The recount rebuilds each edit list, checks ordering against existing anchors, and scores unique, wrong and repeated proposals separately. Regenerate the inputs to verify the pixel calculations.
