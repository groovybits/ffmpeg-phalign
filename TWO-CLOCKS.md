# When a graphic moves faster than the background

Christi Kennedy · Ensomnia Labs · December 20, 2026

A background can update once for every two ticks of a ticker or clock. Select even ticks in one stream and odd ticks in the other. The backgrounds line up perfectly, yet the streams share no source frame. I tested whether one small area could expose that error.

This is a diagnostic experiment. It has no effect on the standalone program, either FFmpeg filter or the frames sent to quality measurements.

## One example

On the small badge at CRF 28, the search nominated frame 20 on each side. These correspond to ticks 40 and 41. The full luma motion correlation was 0.968 and its estimated offset was only 0.049 frames. Detail and color agreed with the center too. The lower left tile disagreed. That tile contains the fast graphic.

A local disagreement is worth investigating. Agreement alone is weak evidence of identity. In the three blend tests the graphic changes by a fraction of one tick while the rest of the frame stays the same. The local check let all 15 nominated blends through.

## What the shipped research builds did

These 56 comparisons deliberately concentrate on differences affecting only a small area. They do not estimate average broadcast accuracy. Both versions use the identical compressed files. Count each pair once after checking both input orders.

| Path | Unique correct / eligible | Missed | Wrong / accepted | Ambiguous copies |
| --- | ---: | ---: | ---: | ---: |
| Native PHAlign, window 32, distance 10, SADD | 882 / 1,264 (69.78%) | 382 | 1,391 / 2,284 (60.90%) | 11 |
| FrameAlign bridge.9 with context and replay screening, CLI and FFmpeg | 945 / 1,264 (74.76%) | 319 | 1,055 / 2,027 (52.05%) | 27 |

An eligible pair has the same source ID exactly once in each input. A repeated ID is ambiguous. Every blend has a null target ID, even at 5%. A wrong pair has mismatched IDs or includes a modified picture. The accepted count includes ambiguous copies, which are reported separately from wrong pairs. A case with no eligible pairs can still produce errors.

Of the 1,055 wrong pairs in the shared engine, 938 came from full sequences of blends, 93 from opposite ticks and 24 from the restart tests. The static background with a small moving badge accounts for 316 of the 319 misses. On the four-frame offset alone the shared engine found 360 of 480 pairs with no errors. Its CLI and FFmpeg filter agreed in both directions. The test checks original timestamps, hash distances, cadence and every YUV output byte against the selected decoded inputs.

## Two ways to use a local disagreement

**Find one starting pair.** Search up to 96 pictures per side using 11-picture windows of 16 × 16 luma. Remove spatial and temporal averages. Require five consecutive reciprocal best matches with correlation at least 0.60 and a lead of 0.02. Score a run by its lowest product of correlation and lead, then pick the highest scoring run. Abstain on a tie. Test only the center.

Compare signed temporal changes over 15 pictures at shifts of −1, 0 and +1. Check luma, detail left after subtracting each 2 × 2 mean, and both chroma channels together. Then check 16 separate tiles of luma for a competing shift. The script records the center correlation, lead and estimated offset in that order for each band. A curved peak is an estimate of timing, with no guarantee of source identity.

| Screening step | Correct proposals | Wrong proposals | No proposal |
| --- | ---: | ---: | ---: |
| Motion search | 17 | 19 | 20 |
| Also check luma, detail and chroma | 17 | 19 | 20 |
| Also check local motion | 17 | 17 | 22 |

In the 16 comparisons where the shared matcher returned an empty map, the last check proposed two correct and three wrong starts. None entered scoring.

**Review existing pairs.** In a separate experiment, withhold a pair if the same tile disagrees at three consecutive matched centers and the whole-picture checks pass at all three. This uses 17 pictures per side. The test removed 38 of 93 wrong opposite-tick pairs and left all 945 correct pairs and all 27 ambiguous copies in this set. It still left 1,017 wrong pairs. The effect varied sharply by scene. It caught 37 of 69 opposite-tick errors on the badge and just one of 24 on the new rotating dial. It caught no blend errors. This is insufficient to enable the check.

## Reproduce

Use the [bridge.9 build](BRIDGE.md#reproduce-the-build), Python 3.10 or later, NumPy and a separate FFmpeg with libx264 and ffprobe. Set FF to the isolated build. The independent recount only needs Python.

```sh
python3 -B verify_two_clocks.py two-clocks.json
python3 -B test_two_clocks.py ../framealign-core/target/release/framealign "$FF" rerun.json
python3 -B verify_two_clocks.py rerun.json
cmp two-clocks.json rerun.json
```

The [generator](test_two_clocks.py) builds a strip, a badge, a badge over a still background and a rotating dial. The dial was added after defining the local screen. Each scene has a four-frame offset, opposite ticks, a replay, three mixtures (5%, 15% and 25% of the next tick), and a four-frame cut with six altered pictures at restart. The inputs use H.264 at CRF 22 against 28 and 39, 256 × 144 at 30000/1001 fps. The test reads actual Matroska timestamps and requires them to match the rounded clock. Encoder versions and numerical differences can affect the results.

[Input IDs, proposals and output maps](two-clocks.json) · [Independent edit and count checks](verify_two_clocks.py) · [Earlier replay study](REPLAYS.md)
