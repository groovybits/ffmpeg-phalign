# Can the whole picture and its regions vote together?

Christi Kennedy · Ensomnia Labs · December 20, 2026

**Yes, with a tradeoff.** Adding motion-selected distances to a 256-bit whole-picture distance found 133 more correct proposals and 24 fewer wrong ones on the [102 regional comparisons](REGIONS.md). Requiring the two rankings to independently agree selected fewer pairs and made fewer errors. Adding color to the absolute differences helped most when a moving graphic changed color without changing brightness.

These are candidates on unresolved endpoints. No results enter the CLI or FFmpeg frame map.

## How we combined the signals

The [Rust probe](https://github.com/groovybits/framealign/blob/4d8515864ef739c074c7f9066bf50973ac3336e2/region_probe.rs) keeps the same whole-frame 64-bit shortlist, upper limit of 96 positions in either direction and two-way uniqueness checks. A sum gives equal weight to the whole-frame and average regional Hamming distances, normalized per 64 bits. The average must be at most eight. Agreement requires both independent rankings to choose the same pair. The summed score has access to more bits than either constituent. This comparison measures the value of using them together, without controlling for total compute.

| Ranking on the earlier 102 comparisons | Correct | Wrong | Repeated |
| --- | ---: | ---: | ---: |
| Whole picture, 256 bits | 193 | 609 | 1 |
| Motion-selected areas | 274 | 420 | 2 |
| Whole plus halves | 229 | 666 | 1 |
| Whole plus quadrants | 245 | 666 | 1 |
| Whole plus broadcast boxes | 245 | 640 | 0 |
| Whole plus motion-selected areas | 326 | 585 | 2 |
| Whole and motion both pick the same pair | 153 | 173 | 0 |

The matcher had missed 595 of 2,212 eligible pairs here. A second test asks what happens when a fingerprint proposal also has to win using absolute pixel differences.

## When does color help?

The existing SADD routine compares separate Y, Cb and Cr planes. I used its absolute sums on the usual 8 × 8 whole-picture summary and separately on up to four moving 8 × 8 patches from each 32 × 32 plane. The combined spatial score averages the global and mean regional scores. For each layout I compared Y with a weighted average of Y, Cb and Cr in the ratio 2:1:1. Require at most two levels of mean absolute error. The same luma motion picks the regions in both tests. A color-only graphic can fall outside them.

The new source has a moving colored marker over a strip of constant luma. Consecutive ticks share the entire pre-encode Y plane in pairs. The marker moves three chroma samples each tick. In two full-length comparisons at CRF 28 and 39, the shared engine missed all 256 eligible pairs. Those **two comparisons** are shown separately from the preceding suite.

| Absolute differences | Earlier 102, correct / wrong / repeated | Two color tests, correct / wrong / repeated |
| --- | ---: | ---: |
| Whole Y | 202 / 540 / 0 | 0 / 2 / 0 |
| Whole YUV | 213 / 645 / 1 | 202 / 9 / 0 |
| Regional Y | 84 / 34 / 0 | 0 / 0 / 0 |
| Regional YUV | 106 / 58 / 0 | 36 / 0 / 0 |
| Whole and regional Y | 135 / 126 / 0 | 1 / 1 / 0 |
| Whole and regional YUV | 134 / 162 / 0 | 157 / 6 / 0 |
| Whole YUV, center of three consecutive proposals | 67 / 282 / 0 | 128 / 0 / 0 |

The three-position check is an exploratory recount on the same proposals. Its success on one color pattern did not carry over. In the earlier 102 comparisons, requiring the whole-plus-motion hash winner to agree with the combined spatial Y score selected 122 correct and 102 wrong pairs. Using YUV instead selected 121 correct and 128 wrong. On the two color tests the hash condition blocked all proposals. Color can carry evidence that a luma hash cannot supply.

Fourteen more comparisons on the new source test offsets, opposite ticks, replays, blends and restarts. In the two opposite-tick cases the existing shared map accepted 128 wrong pairs. The new rankings cannot remove an existing pair. All 16 color comparisons together had 572 eligible, 312 correct, 260 missed, 499 wrong and five ambiguous pairs in the existing map. These are deliberate stress tests. No universal ranking or confidence threshold follows from this sample.

## Reproduce

[Generator](test_region_fusion.py) · [Source IDs and votes](region-fusion.json) · [Independent recount](verify_region_fusion.py)

Start with the [bridge build](BRIDGE.md#reproduce-the-build) and the same setup as [the regional experiment](REGIONS.md#reproduce). The Rust revision below adds diagnostics only. The new generator checks both input orders against the CLI and Rust-backed FFmpeg, including distances, steps, original PTS and output pixels. It also compares every existing decision and original vote with the earlier 102 trials.

```sh
python3 verify_region_fusion.py
git -C ../framealign-core switch --detach 4d8515864ef739c074c7f9066bf50973ac3336e2
rustc --edition 2021 --test ../framealign-core/region_probe.rs -o fusion-tests
./fusion-tests
rustc --edition 2021 -O ../framealign-core/region_probe.rs -o fusion-probe
python3 test_region_fusion.py "$CLI" "$FF" ./fusion-probe new-fusion.json
cmp new-fusion.json region-fusion.json
```

The generator passes `--combine` to the diagnostic. The previous nine vote bits retain their meaning. Higher bits store the combined and per-channel rankings, listed in the recount. The recount uses the recorded votes for intersections and run centers. Regenerate to verify the picture calculations.
