# Can two correct matches prove what happened in between?

Christi Kennedy · Ensomnia Labs · December 20, 2026

A single edited frame and its unmodified control produced **the same 12,613 bytes of H.264 video** in one generated example. The source edit changed 68 samples at frame 22. Both videos had the same 64 decoded pictures and presentation timestamps. Even if we knew the matching positions before and after the gap were correct, this pair of encoded videos gives us no way to tell which history occurred.

The change was a 5% mixture with the following source tick on a small moving shuttle. The encodes used x264 veryfast with one thread. I compared the complete video elementary streams after extracting Annex B, then checked the payload hashes, sizes, flags and reported timing fields for all 64 packets. All agreed at CRF 28. The Matroska containers were outside the comparison.

| Same one-picture edit | Changed decoded frames | Changed 32 × 32 thumbnails | Equal H.264 streams |
| --- | ---: | ---: | --- |
| Lossless | 1 | 1 | No |
| CRF 28 | 0 | 0 | Yes |
| CRF 39 | 45 | 5 | No |

The lossless control retained all 68 changed samples. Eight samples differed after reduction. At CRF 39 the change affected coding decisions beyond that picture. This is one example, with no general visibility threshold implied. The [earlier tail study](TAIL-PROBE.md) found indistinguishable decoded clips. This test also checks the compressed video itself. The clean transcode is an experimental control. The matcher never receives it as extra evidence.

## Checking short gaps in both directions

The [probe](test_gap_orders.py) considers consecutive matches that leave one through sixteen unpaired pictures on both sides. It proposes only positions marked ambiguous in both inputs. It never changes the scored map. There were 241 such intervals by length across 78 of 226 comparisons, before checking ambiguity. Each stage below includes the preceding requirements.

| Screen | Correct proposals | Wrong | Ambiguous copies | Correct / wrong / copies when both endpoints were correct |
| --- | ---: | ---: | ---: | ---: |
| 1. Same offset between anchors | 145 | 144 | 5 | 141 / 26 / 1 |
| 2. Both directions prefer the same picture | 86 | 79 | 2 | 82 / 1 / 0 |
| 3. Both neighboring transitions favor the observed order | 84 | 76 | 2 | 80 / 1 / 0 |
| 4. Small phase shift and bounded residual | 15 | 1 | 0 | 14 / 0 / 0 |
| 5. Every position in the interval passed | 1 | 1 | 0 | 0 / 0 / 0 |

The last column uses the edit map **after** prediction to distinguish bad anchors from changes inside a gap. Those labels are unavailable to a real matcher. At stage 3 the two positions around the shuttle pulse were anchored correctly. The intact clip and its edited twin made the same proposal for frame 22. Only the intact one qualified as a unique original exposure.

Stage 4 made no proposals on the earlier 198 comparisons. The new cases exposed a different failure. On the shuttle with eight consecutive 5% blends at CRF 28, it proposed frames 18 and 19 between accepted positions 17 and 20. Frame 18 was correct. Frame 19 and the right anchor at 20 were modified. The whole interval passed stage 5 together. The decoded frame at 19 differed from its clean transcode in 39 samples. Just one sample differed in the reduced representation. This case leaves a measurable signal for a finer comparison. It also shows why requiring the whole run to agree can preserve an error while discarding useful proposals.

**Decision.** Keep these proposals separate from PSNR, SSIM and VMAF. For future work, check the reliability of the anchors and distinguish remaining fine-scale evidence from changes that vanished during encoding.

## What the screens measure

- Compare all three 32 × 32 planes using squared error. Within 18 frames on either side of the nominated position, require each rival to cost more than 1.05 times the proposed match, in both directions.
- For each neighboring time, let `dx` and `dy` be the changes from the proposed center in the two videos. Swapping the two assignments increases total squared error by `2 dot(dx,dy)`. Require nonzero motion and `4 dot(dx,dy) >= |dx|² + |dy|²` for both steps.
- Project the pair residual onto the average step. Require an absolute coefficient of at most 1/40 in each direction. Bound RMS error by the larger of one level and 1.25 times the worse endpoint RMS. A time step in a subsampled stream may cover multiple source ticks.
- Recheck the entire original interval as a unit without promoting any proposal to an anchor. Keep linear storage for the map and limit each comparison to local windows.

## Measured baseline and scope

The 198 [color timing comparisons](CHROMA-GUARD.md) are followed by 28 new trials, with a new shuttle and an independently seeded orbit. Each has intact, opposite-tick, skip plus hold, copied run, 5% and 25% blended runs, and a single 5% pulse. Source IDs determine eligibility. A mixture has no unique original exposure. Copies are counted separately. The fixtures emphasize hard cases, including intervals with no shared source picture.

| Matcher | Correct | Missed / eligible | Wrong / emitted | Ambiguous copies |
| --- | ---: | ---: | ---: | ---: |
| Shared Rust engine with replay and chroma checks | 4,811 | 3,653 / 8,464 | 2,621 / 7,524 | 92 |
| Native PHAlign, window 32 with SADD | 4,005 | 4,459 / 8,464 | 3,427 / 7,456 | 24 |

No matches were added or removed from either baseline. Among the previous trials, 60 contained intervals of the requested length. The probe regenerated those 60 and all 28 new comparisons. It reused the prior maps for the 138 with no qualifying interval. For the regenerated cases, both input orders agreed on proposals, CLI and filter indices, distances, original timestamps, steps and decoded output bytes. Native PHAlign ran separately in both orders. Each comparison counts once.

## Reproduce

[Source IDs, stored maps and proposal stages](gap-orders.json) · [Counterfactual measurements](gap-visibility.json) · [Independent recount](verify_gap_orders.py) · [Video comparison](test_gap_visibility.py)

Run the recount with Python 3.10 or newer. It checks the schedules and stage membership against the stored records. To regenerate, follow [the paired bridge.10 build](BRIDGE.md#reproduce-the-build), set `CLI` and `FF`, and install NumPy. Use a separate FFmpeg and ffprobe on PATH with libx264 and the H.264 Annex B bitstream filter. The fixtures use 256 × 144 YUV420P at 30000/1001 fps and CRF 22 versus 28 and 39. The visibility test also runs lossless encodes. Encoders and versions can change the exact byte counts, hashes and classifications.

```sh
python3 verify_gap_orders.py
python3 test_gap_orders.py "$CLI" "$FF" new-gaps.json
python3 test_gap_visibility.py "$FF" new-visibility.json
python3 verify_gap_orders.py new-gaps.json --visibility new-visibility.json
```

In `gap-orders.json`, `prior` stores proposals in the order of [the previous maps](chroma-guard.json). Each `fresh` entry includes both source schedules and the two baseline maps. A vote gives the zero-based indices and the highest stage passed. Regeneration, including the direct byte comparison, is the test of the media evidence. The recount needs no media.
