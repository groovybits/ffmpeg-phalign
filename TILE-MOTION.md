# When motion agrees across the picture

December 20, 2026 · Christi Kennedy · [FrameAlign bridge.7](https://github.com/groovybits/framealign/releases/tag/v0.3.0-alpha.9-bridge.7)

A [single motion score](RESIDUAL.md) failed to separate compression from a blend. We tried a narrower question. Among pairs already accepted by the matcher, can motion in several parts of the picture warn us that two exposures may be mixed?

## What changed

Split each 256 × 144 luma plane into 16 equal rectangles. In each rectangle, compare the residual between the two center pictures with the previous minus next picture in each input. Use the signed version of the projection from the preceding study. Require at least 8 luma levels RMS of motion, a projection magnitude of at least 6% and the same sign in both streams. At least ten rectangles must agree on one sign. Reversing the streams reverses the sign and preserves the decision.

Start with one center. Then require three or five consecutive centers to agree on the sign, stepping by one in both inputs. Neighboring centers need no accepted match. A five-center check needs seven pictures from each side, with three frames of lookahead. Skip edges that lack those pictures. This is a bounded local calculation on already proposed pairs. Finding those pairs still uses the batch matcher.

## How many warnings were useful?

The 120 comparisons contain 6,560 eligible clean positions. The released matcher accepted 4,501 correct and 1,319 wrong pairs. Each comparison counts once, even though we run both input orders. The totals below are the pairs that would be removed by each rule.

| Consecutive centers | Wrong pairs flagged | Correct pairs flagged |
| ---: | ---: | ---: |
| 1 | 131 | 86 |
| 3 | 59 | 6 |
| 5 | 44 | 0 |

Only 44 of 1,319 errors (3.34%) triggered the five-center warning. Of those, 43 came from the 15% mixture tests and one from the 5% tests. All 44 came from two scene families. A missing warning gives very little evidence that a match is safe.

| Source group | Comparisons | Correct / eligible | Wrong accepted | Wrong flagged at five |
| --- | ---: | ---: | ---: | ---: |
| [Existing grid](BLEND-GRID.md) with one lossless input | 48 | 1,624 / 2,624 | 402 | 34, all Slats |
| Four scenes with both sides compressed, CRF 23 vs 26 or 36 | 24 | 742 / 1,312 | 294 | 10, all Courtyard |
| Eight more scenes with both sides compressed, CRF 22 vs 25 or 37 | 48 | 2,135 / 2,624 | 623 | 0 |

The first two groups informed the decision to try consecutive centers. The eight additional scenes exposed how little coverage carried over. Each group contains clean controls and 5% and 15% mixture tests. All scenes are generated and related settings reuse pictures. The 48 comparisons in the grid overlap earlier studies.

## Clean controls and changes in cadence

On 60 further comparisons with no blends, bridge.7 accepted 2,577 correct out of 4,800 eligible and zero wrong pairs. The five-center warning triggered on none of those matches. Two of six encoder combinations per scene use a lossless reference. The others compress both inputs with different x264 settings.

We also changed which pictures were retained from ten scenes. The left input used CRF 23 and the right used CRF 27 or 36. Each pair has two independently encoded H.264 streams at 30 fps with freshly assigned timestamps. These are sampling and gap tests. They cannot establish how the matcher handles clock drift or preserved timestamps at different frame rates.

| Right stream | Comparisons | Correct / eligible | Wrong accepted | Correct flagged at five |
| --- | ---: | ---: | ---: | ---: |
| Omit every fifth picture | 20 | 786 / 1,280 | 0 | 0 |
| Keep even positions only | 20 | 135 / 800 | 0 | 0 |
| Remove 28 pictures starting at index 19 | 20 | 876 / 1,040 | 0 | 0 |

**Keep the warning experimental.** The five-center test caught only one weak blend, missed every wrong match in eight additional scenes and added no new pairs. Its assumption of consecutive positions on both sides can break around drops. More importantly, the baseline recovered just 16.88% of the even-position pairs. Try both sampling phases during search and keep separate checks for whether a candidate actually represents the same exposure.

## Reproduce

Use the [grid build instructions](BLEND-GRID.md#reproduce) at this revision and the resulting CLI and FF variables. Both the CLI and Rust-backed FFmpeg filter ran each input order. Pair indices, distances, timestamps and steps agreed. The Python diagnostic uses decoded pictures at the full fixture resolution. The shared matcher and its defaults are unchanged.

```sh
set -eu
out=$(mktemp -d)
python3 -B test_tile_motion.py "$CLI" "$FF" "$out/tile-motion.json"
python3 -B test_tile_controls.py "$CLI" "$FF" "$out/tile-controls.json"
python3 -B test_tile_cadence.py "$CLI" "$FF" "$out/tile-cadence.json"
for name in tile-motion tile-controls tile-cadence; do
    cmp "residual-results/$name.json" "$out/$name.json"
done
```

[Motion results](residual-results/tile-motion.json) · [Unaltered controls](residual-results/tile-controls.json) · [Sampling and gap results](residual-results/tile-cadence.json) · [Warning calculation](test_tile_motion.py)
