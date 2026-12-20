# Can motion identify the first matching picture?

**Keep the existing matcher unchanged.** A moving pointer is easy to follow across a sequence even when neither stream contains the same exposure. The clearest counterexample uses alternating even and odd source pictures. At 128 × 72, a 13-picture trajectory search produced 54 confident timing candidates across two such inputs at CRF 25. Exactly zero source pictures were shared.

This experiment builds on the [before and after check](CONTEXT.md). It scores new proposals in Python. None of these proposals enter the CLI, the FFmpeg filter, or a downstream quality measurement.

## Seven pictures, with and without existing matches

For each pair of seven-picture windows, [compare six successive changes](motion_windows.py) after removing uniform brightness changes and clipping the remaining differences to ±6. Require reciprocal best scores, a lead over the runner-up and evidence on both sides of the center. Check whether the residual looks like a small shift along the motion, including after subtracting the residual observed on neighboring pairs. Exclude repeats of the same thumbnail, previously flagged mixtures and crossings.

A weakness of this rule is that a neighboring proposal can support a center even if that neighbor later fails a check. The window can also straddle an edit. The [stricter version](check_anchors.py) requires prior accepted pairs with the same offset within three positions on each side and no nearby contradiction in either stream. Both versions retain every existing pair, including every existing error. Each entry below gives **correct / wrong** counts.

| Generated comparisons | Eligible | Shared engine with context | With seven pictures | With stricter rule |
| --- | ---: | ---: | ---: | ---: |
| [96 fixed](motion-fixed.json) | 6,060 | 2,305 / 140 | 2,368 / 141 | 2,308 / 140 |
| [54 additional edits](motion-edits.json) | 3,978 | 2,063 / 0 | 2,199 / 0 | 2,078 / 0 |
| [60 new quiet cases](motion-fresh.json) | 3,936 | 0 / 0 | 0 / 0 | 0 / 0 |

On the fixed cases the miss rate fell from 61.96% to 60.92%. The looser rule introduced one false pair among 64 additions. Total errors went from 140 of 2,445 accepted to 141 of 2,509. The dropped-picture test on the marker at CRF 18 illustrates why counts matter. Candidate 15 came from source 21. The 7-picture rule chose source 19, which had been deleted. The stricter rule removed that proposal and 60 of the 63 genuine additions. The additional edit tests vary the cut location and length on two of the same scenes. They test sensitivity to edits within those scenes.

The [new scenes](quiet_scenes.py) show a thin moving pointer and slow parallax. Ten cases per scene include holds, gaps, a temporary offset change, mixtures made before H.264 encoding and intervals with no shared pictures. Each has three compression levels. All 3,936 eligible pairs went unrecognized, so the error rate among accepted pairs is undefined. Adding more conditions on existing matches cannot start an empty map.

## What survives compression?

The [trajectory diagnostic](test_quiet_timing.py) follows 13 successive samples of each pixel and subtracts that pixel's local mean to suppress the static background. It requires unique center thumbnails, reciprocal best scores of at least 0.80 and a margin of 0.012. It searches all window pairs. These timing hypotheses can conflict with each other. Timing alone never establishes a direct match.

| Representation on the same 60 comparisons | At an eligible pair | At the intended time of a blend | Wrong or ambiguous |
| --- | ---: | ---: | ---: |
| 32 × 32 gray | 298 | 11 | 32 |
| 128 × 72 averaged luma | 703 | 50 | 80 |

On the clean pointer at CRF 25, the larger representation found all 68 interior centers against 30 for the smaller representation. At CRF 36 the larger representation retained 47 distinct pictures out of 80 but found no centers. At CRF 43 it retained **one** distinct luma picture. The source IDs remain in the denominator so the failure stays visible. These counts depend on both the sampling and the gray conversion. They do not prove the original full-resolution color pictures were identical.

A [signed shift check](test_quiet_phase.py) requires five consecutive timing votes and tests the center and the median lag at two time scales. At 32 × 32, 13 correct proposals remained and no false proposals. At 128 × 72, 15 correct and two false proposals remained. Both false proposals were at positions 34 and 35 of the pointer sequence with 15% of the next picture mixed in. See [timing results](quiet-timing.json) and [shift results](quiet-phase.json).

## A stronger test for individual pictures

The [three-picture rule](trend.py) compares changes into and out of each center and the difference between those two changes. It requires a run of at least three proposals passing the shift and change checks. The [isolated results](trend-generated.json) give 610 correct and zero wrong proposals on the fixed cases at 32 × 32, then 262 correct and zero wrong on the additional edits. These counts include overlap with the existing engine. It found nothing in the new quiet comparisons at 32 × 32. At 128 × 72 it found just one true pair and repeated the two blend errors.

A follow-up test uses four other patterns, including a zoom and a spiral. Each H.264 encode at CRF 20, 31 and 39 has either no blends or 38 altered pictures, in runs of 14, one and 23. Each mixture combines the original with the preceding or following picture **before** encoding. The generator verifies that all 38 change at source precision. Post-encode visibility can differ. Count a blend at the right time as a wrong pair.

| Neighbor contribution | Eligible | Original correct | Original wrong / altered | Additional correct | Additional wrong |
| --- | ---: | ---: | ---: | ---: | ---: |
| Clean | 960 | 834 | 0 errors, no blends | 83 | 0 |
| 5% | 504 | 429 | 381 / 456 | 28 | 25 |
| 10% | 504 | 424 | 223 / 456 | 26 | 6 |
| 15% | 504 | 418 | 71 / 456 | 22 | 0 |
| 25% | 504 | 401 | 30 / 456 | 30 | 0 |

[Per-case results](trend-paired.json) report both stand-alone proposals and additions after preserving the original map, mixture exclusions and ordering. Across the four blend levels, the shared engine missed 344 of 2,016 eligible pairs (17.06%) and accepted 705 blends among 2,377 matches (29.66%). The proposed changes would miss 238 of 2,016 (11.81%) and accept 736 blends among 2,514 matches (29.28%). **Thirty-one more wrong matches** would pass despite the slightly lower error percentage. Zero original pairs were removed. The blend frequency is deliberate and high in this stress test. It cannot estimate the error rate of an arbitrary video.

**Decision.** Retain timing estimates as a separate diagnostic. Do not enable either recovery rule. Next compare the center with explicit predictions for an unmixed picture and a 5–10% mixture, using nearby unaltered pictures to estimate uncertainty. Include disjoint samples and unexpected cuts. The Python experiments search full score matrices and have quadratic storage cost. A live implementation would need a limited search range and bounded history.

## Reproduce

Use the [paired build instructions](BRIDGE.md) for the shared Rust core and the patched FFmpeg filter. Set `CLI` and `FF` to those binaries. On PATH use a separate FFmpeg with FFV1, libx264 and the mandelbrot source. These runs used FFmpeg 9.0.1 and NumPy 2.5.2. Use fresh output names and leave Python assertions enabled.

```sh
python3 -B test_motion_windows.py "$CLI" "$FF" run-fixed.json --suite fixed
python3 -B test_motion_windows.py "$CLI" "$FF" run-edits.json --suite edits
python3 -B test_motion_windows.py "$CLI" "$FF" run-fresh.json --suite fresh
python3 -B test_quiet_timing.py run-timing.json
python3 -B test_quiet_phase.py run-timing.json run-phase.json
python3 -B test_trend.py run-trend.json
python3 -B test_trend_blends.py "$CLI" "$FF" run-blends.json
```

For the three window suites and the blend sweep, the [harness](test_motion_windows.py) checked CLI and filter counts, pair indices, distances, steps and original PTS for the same files in each direction. All 270 comparisons agreed. A reversed comparison counts only once. Other scripts run separately on generated frames. The research options include context, texture, relock and the blend guard. Installed defaults and native PHAlign are unchanged.
