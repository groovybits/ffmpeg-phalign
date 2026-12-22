# Beta 3 · Looking for a recurring blend at a second scale

[v48 · Three more News blends excluded and 24 clean positions with indistinguishable AVC alternatives](RISING.md)

Christi Kennedy · Ensomnia Labs · December 22, 2026 · v47 research

[Shared Rust implementation](https://github.com/groovybits/framealign/blob/5ece1ac4f97e4f9c6c1a5eaf8075c0f040c4e980/regional/temporal_mix.rs) · [FFmpeg integration](https://github.com/groovybits/ffmpeg-phalign/blob/2447aed4c76a8f05c8dd993494ca50a412ea6fd2/BRIDGE.md) · [v46 baseline](CURVATURE.md) · [Benchmark instructions](README.md)

**Eight more blended pictures stayed out of quality scoring.** All eight came from one Crew clip. The standalone and the Rust-backed FFmpeg filter kept every previously correct match on the 397 fixed comparisons. Beta 2 remains the published suite.

## Fixed benchmark

| Split | Correct / eligible | Missed | Correct / accepted | Blends accepted | Wrong times |
| --- | ---: | ---: | ---: | ---: | ---: |
| Evaluation · v46 | 8,310 / 18,936 | 10,626 | 8,310 / 8,354 | 44 | 0 |
| Evaluation · v47 | 8,310 / 18,936 | 10,626 | 8,310 / 8,346 | 36 | 0 |
| Development · both | 8,572 / 15,850 | 7,278 | 8,572 / 8,669 | 79 | 18 |

The evaluation set contains 216 comparisons. Precision rose from 99.47% to **99.57%**. Coverage stayed at **43.88%**. Of the 83 blends accepted at the start, 47 are now withheld. Crew still has 14, News 16, Foreman 2, Landscape Quiet 2 and Portrait Active 2. All 181 development results were unchanged, including the field timing errors. These clips have informed development. Both reserve sources remain sealed.

The [replay](v47.json) checks both input orders, coordinates, timestamps, distances, steps and both decoded FFmpeg outputs. Each comparison counts once. The [checker](pooled.py) rejects a new coordinate, loss of a previously correct pair or removal of anything except a known blend. It also checks retained distances. The native C filter is outside this comparison.

In the weakest regular mix recipe, every fifth frame from position 8 takes 12% of the next picture. The extra exclusions were at zero-based positions 78, 83, 93, 98, 103, 108, 113 and 118. On this Crew clip, both directions of the v47 graph sent 110 samples to libvmaf, down from 118 accepted pairs in v46. All 96 correct pairs survived, one eligible pair was still missed and 14 blends still reached the metric. The controls count samples and check their coordinates. VMAF itself can change with input order.

## Why pool cells

An encoder can leave adjacent light and dark errors that obscure a weak motion signal. The matcher already checks the whole picture in 2×2 luma cells and separately examines moving 16×16 regions. A third measurement sums the motion, center difference and excess residual in four adjacent cells **before** computing their products. Opposing fine errors can cancel without weakening the fine-scale test.

Only complete 4×4 blocks count toward the third measurement. It needs at least 16 blocks. Its motion floor accounts for the fourfold sum. The full picture must independently support the center, motion and direction. Each view needs its own seven consistent observations. Votes from different views cannot be combined. The [texture check](CURVATURE.md#how-the-check-works) still applies. All three views use the same pixel pass and temporal window of at most 85 centers plus the immediate neighbors. This research option operates on bounded files.

## Additional controls

The [178 control records](v47-probes.jsonl) use both input orders and both interfaces. The [comparison script](pool_probes.py) checks the accepted positions against the edit maps. All previously correct positions survived and no new position was accepted. These trials reuse source pictures. Keep their totals separate from the fixed benchmark.

| Group | Cases | Correct / eligible on both | Blends accepted v46 → v47 |
| --- | ---: | ---: | ---: |
| First Mobile encodes | 20 | 1,808 / 2,180 | 142 → 142 |
| Later encodes | 16 | 1,569 / 1,744 | 129 → 129 |
| [Two-way mixtures](ADJACENT.md) | 16 | 1,078 / 1,216 | 464 → 456 |
| New AVC comparisons | 36 | 2,986 / 3,132 | 757 → 736 |
| Clean interruptions | 30 | 2,541 / 2,925 | 341 → 302 |
| Later motion | 32 | 2,625 / 3,388 | 306 → 306 |
| Different spacings | 28 | 2,708 / 2,956 | 315 → 308 |

For the last three groups v46 reproduced the v45 records, so those verified maps supply the baseline. In total 75 more blended positions stayed out across these controls. The separate eight Crew ticker and deletion controls still have two false accepts and two misses at A33/B28, alongside two correct accepts and two correct rejections. All 38 other pairs per control survived. The 44 quiet and 24 repeat controls did not change.

The new AVC comparisons use Mobile and Crew frames 120–239. Each source has three encoder settings, listed as maximum GOP, CRF and B-frames (24, 27, 0), (40, 25, 0) and (18, 23, 2). Each setting has one untouched delivery and five with a 12% forward blend at local frame 4 and every fifth frame thereafter, skipping 64. In those five deliveries the following frame takes 0%, 1%, 3%, 6% or 12% from its predecessor. The 21 additional exclusions all came from Crew with 6% reverse mixing, 12 at GOP 24 and nine at GOP 40. Several encoder parameters vary together.

## Clean followers

In the earlier [Mobile GOP 36 case](CURVATURE.md#correct-pairs-protected), 18 previously correct neighbors are still missing. In the new tests, both builds also excluded 13 clean followers at GOP 24 and 13 at GOP 40. Each of these 26 positions was correctly excluded when the same delivery had a real 1% reverse blend. Reinstating them by position alone would let through modified pictures.

The [diagnostic](uncertainty.py) removes the component of the previous-to-current change explained by the next frame's residual. It then measures the center residual along the remaining direction, relative to nearby transitions two and three pictures away on both sides.

| Mobile setting | Clean luma response, min / median / max | 1% luma response, min / median / max |
| --- | --- | --- |
| GOP 24 · 13 positions | 0.01678 / 0.03084 / 0.05268 | −0.00574 / 0.03782 / 0.05489 |
| GOP 40 · 13 positions | 0.00434 / 0.02388 / 0.05489 | 0.01196 / 0.02823 / 0.06501 |

Both luma and chroma ranges overlap. In this 8-bit mixing recipe, rounding left chroma completely unchanged **before compression** at 17 of the 26 positions. Across the two groups the 1% change altered 19,718 luma samples but only 12 chroma samples. These counts include repeated source positions across encodes. An absence of color change cannot establish a clean match here.

## Rounding and encoder settings

A [second diagnostic](rounding.py) measures the staircase left by rounding a 1% contribution to 8-bit samples. It removes the linear component of the expected rounding error, measures the residual response and subtracts nearby off-phase responses. This experiment assumes a known reference and averages over the known 22 follower positions. Neither assumption is available for arbitrary footage.

A midpoint of 0.5 separated the two deliveries at each of five initial Mobile settings. The same rule failed on three of 24 additional deliveries across six encoder settings on Mobile and Crew. It called two clean follower sequences mixed and missed one genuine reverse mix on Mobile at GOP 60, CRF 32 and four B-frames. These are sequence classifications from an experiment, separate from matcher results. Neither diagnostic changes the matched pairs.

## Reproduce

Use the [benchmark setup](README.md) and a verified non-reserve source cache. V46 and V47 each contain the corresponding framealign and ffmpeg executables. The first three checks use saved data. The remaining commands reconstruct the media and run the checks. The default disk floor is 16 GiB. This run used `--floor-gib 10`.

```sh
python3 -B -m unittest test_audit test_blends test_tiles test_prediction test_pooled
python3 -IB pooled.py
python3 -IB pool_probes.py

out=$(mktemp -d)
python3 -IB replay.py --build "$V47" --cache "$CACHE" --out "$out/run"
python3 -IB pooled.py --run "$out/run" --build "$V47" --cache "$CACHE" --demo "$out/demo"
python3 -IB pool_probes.py --v46 "$V46" --v47 "$V47" --cache "$CACHE" --out "$out/probes.jsonl"
python3 -IB uncertainty.py --cache "$CACHE" --out "$out/diagnostic"
python3 -IB rounding.py --cache "$CACHE" --out "$out/rounding"
```

The [earlier controls](TILES.md#reproduce) can also be repeated with the v47 build path. Keep the original option names. The 62 motion and 28 spacing comparisons have new accepted maps and are checked by pool_probes.py above.
