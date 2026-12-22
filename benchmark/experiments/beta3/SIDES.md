# Beta 3 · Does the blend belong to this frame or its neighbor?

Christi Kennedy · Ensomnia Labs · December 22, 2026 · v50 research

[Shared Rust core](https://github.com/groovybits/framealign/blob/7b6207230ad2f6dbba203319c4c1b9da3780db54/regional/temporal_mix.rs) · [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/blob/913502fd7bfbdaa9c6b26c3ce926b6ca149d1ac2/BRIDGE.md) · [v49 baseline](DISTRIBUTED.md) · [Inputs](README.md#reproduce)

Two more blended frames stayed out of quality scoring. We also found that the previous picture can make a clean frame look mixed. Changing that previous picture made 41 of 44 missed targets pass in a controlled experiment, but it also admitted real blends elsewhere. **No recovery from that experiment is enabled.**

## Fixed benchmark

[Edit maps](maps.jsonl) · [v49](v49.json) · [v50](v50.json) · [Verifier](runcheck.py)

| Split | Correct / eligible | Missed | Correct / accepted | Accepted blends | Wrong times |
| --- | ---: | ---: | ---: | ---: | ---: |
| Evaluation · v49 | 8,310 / 18,936 | 10,626 | 8,310 / 8,341 | 31 | 0 |
| Evaluation · v50 | 8,310 / 18,936 | 10,626 | 8,310 / 8,339 | 29 | 0 |
| Development · both | 8,572 / 15,850 | 7,278 | 8,572 / 8,669 | 79 | 18 |

The standalone Rust program and Rust-backed FFmpeg filter agreed in both input orders across 216 evaluation and 181 development cases. Each comparison counts once. The checks cover coordinates, timestamps, steps, distances of retained pairs and decoded samples from both filter outputs. All 16,882 correct pairs survived. No pairs were added. Evaluation precision rose from 99.63% to **99.65%** at **43.88% coverage**. We exclude 54 of the original 83 evaluation blends. The remaining 29 are Crew 13, News 10, Foreman 2, Landscape Quiet 2 and Portrait Active 2. No pairs were available on 55 evaluation cases. These figures describe recurring tests on known material. Both reserve titles remain sealed. Beta 2 remains the released suite. The native C filter has no changes.

The only differences were two 12% forward blends at zero-based **News 63** and **Crew 88**. The [VMAF check](sided_demo.py) received the following pairs in either order.

| Clip | v49 samples | v50 samples | Correct | Residual blends |
| --- | ---: | ---: | ---: | ---: |
| News | 96 | 95 | 85 | 10 |
| Crew | 110 | 109 | 96 | 13 |

The sample counts verify the inputs to the metric. With blends still present, neither delivery provides a clean quality score.

## Two checks on each center

At a given time let D be the decoded difference B − A and M the average of A and B. We project the difference onto motion M(next) − M(previous) over 2×2 luma cells. The usual residual is D(center) − [D(previous) + D(next)] / 2. An error on the previous frame can supply much of that signal. We therefore also project D(center) − D(previous) / 2 and D(center) − D(next) / 2. The extra exclusions require the same direction in both tests and agreement between the whole picture and spatially separated 16×16 tiles.

* During a recurring rise in motion, two tiles with at least eight levels of RMS motion can rely on a third with at least six. Together they must span at least two rows and two columns. Seven observations in at most ten slots and two strong observations remain necessary.
* Within an established regular pattern, three full-motion tiles can confirm a weaker interior picture. Strong observations on either side must agree at the measured spacing. This additional check cannot establish the pattern or fill a gap on timing alone.

The code still examines at most 85 centers at once. No additional frame window, interface option or ABI change is needed. A preliminary two-tile rule failed the single-row regression. The final test keeps the spatial spread requirement and limits the slope of the two full-motion tiles.

## Changing the previous frame

[Measurement](side_residuals.py) · [Observations](side-residuals.jsonl)

We selected the 44 previously rejected clean targets on Mobile. These are **19 distinct frame numbers across three AVC settings** with no B-frames. Every target follows a real 12% forward blend in the original experiment. We held its source pixels fixed and changed the edits before encoding. The four conditions below use 94 encodes and 176 target observations. The diagnostic counts luma projections at or below −0.03, the direction expected of a backward blend when the edited stream is second. Swapping inputs reverses each sign.

| Source edits | Both neighbors | Center only | Omit previous term | Omit following term |
| --- | ---: | ---: | ---: | ---: |
| All 22 edits | 44 | 40 | 23 | 44 |
| Only the preceding edit | 42 | 39 | 26 | 44 |
| All except the preceding edit | 7 | 29 | 8 | 21 |
| None | 5 | 32 | 10 | 21 |

The preceding edit alone often reproduces the misleading sign. Dropping one term leaves 23 of 44 over the threshold. The motion estimate itself still contains the previous picture. Center-only chroma crossed the threshold even on all 44 controls with no edits. None of these counts represents a recovery by the matcher.

At the same 44 positions we separately inserted a 1% mix with the frame one or two positions earlier or later. Relative to a matched control with the donor direction known, the center luma measurement moved in the expected direction in 167/176 trials. Chroma did so in 113/176. For the 20 positions without a known [identical alternative](RISING.md), luma moved as expected in 78/80. The matcher lacks the control encode and the donor labels. The [actual decisions](isolated-v48.jsonl) were unchanged across v48, v49 and v50. Nine variants still passed incorrectly and all 44 original clean targets were still withheld. The two counts of 167 measure different things.

## Swapping one picture

[Experiment](adjacent_swap.py) · [All 176 comparisons](adjacent-swap.jsonl)

For each target, we encoded an alternative with only the preceding edit omitted. Then we replaced one decoded picture from the original delivery with its counterpart in that alternative, keeping all other pictures bit-identical. We also tested the complete alternative. Both interfaces ran in both orders after a lossless transfer. One following picture was identical and reused the verified map for those exact pixels.

| Replacement | Target accepted / 44 | Target withheld | Target absent | Other newly accepted blends | Other correct pairs lost |
| --- | ---: | ---: | ---: | ---: | ---: |
| Previous only | 41 | 3 | 0 | 95 | 8 |
| Center only | 20 | 24 | 0 | 10 | 0 |
| Following only | 5 | 39 | 0 | 0 | 2 |
| Complete alternative | 38 | 5 | 1 | 104 | 23 |

The last two columns count decision changes across repeated trials, excluding the target and its predecessor. They can count the same coordinate on several deliveries. Among the 41 successful previous-picture substitutions, **21 also admitted at least one other blend** and six lost at least one other clean pair. We cannot use that substitution as a recovery rule. The original decoded target was unchanged throughout the previous-only trials.

## Can we restore just the center?

[Decision test](center_only.py) · [Checks](test_center_only.py)

We froze every other decision and tested a hypothetical override at the disputed position only. For each original clean target and its four one-percent variants we used the same absolute threshold of 0.03 in either deck order. The ordinary luma projection must reach the threshold. Each additional condition below must fall strictly below it. The 9 variants already admitted cannot count as new errors.

| Conditions, cumulative | Clean restored / 44 | New errors / 167 withheld edits |
| --- | ---: | ---: |
| Luma with the previous term omitted | 21 | 58 |
| Also center-only luma | 4 | 13 |
| Also chroma with the previous term omitted | 2 | 7 |
| Also center-only chroma | 0 | 0 |

On the 20 clean targets without a known byte-identical alternative, even the first rule would restore 15 while admitting 40 of the 74 withheld edits. The extra chroma check that leaves two clean targets would still admit seven real edits in that subset. These are hypothetical changes to recorded decisions on selected positions, with no new search or map changes. The tests have different class counts and cannot predict error rates on ordinary video. We kept all four overrides disabled.

## Extra controls

[178 control maps](v50-probes.jsonl) · [News](news-v50.jsonl) · [Later Mobile and Crew](fresh-v50.jsonl) · [AVC recipes](sided_trials.py) · [96 AVC comparisons](sided-trials.jsonl)

| Comparison | Previously correct kept / eligible | Accepted blends v49 → v50 |
| --- | ---: | ---: |
| News · 24 deliveries | 2,086 / 2,438 | 248 → 238 |
| Later Mobile and Crew · 24 deliveries | 1,955 / 2,088 | 513 → 512 |
| News · 48 deliveries, eight earlier AVC settings | 4,056 / 4,880 | 410 → 408 |
| Crew · 24 deliveries, four additional settings | 2,365 / 2,432 | 375 → 375 |
| News · 24 deliveries, four additional settings | 1,802 / 2,432 | 239 → 238 |

The additional GOP, CRF and B-frame limits were (28, 22, 3), (45, 26, 2), (32, 25, 1) and (60, 27, 0). All 16 deliberate skips in the new settings remained matched. Seven clean interruptions in the later Mobile test remain withheld. The earlier 178 controls changed only at Crew 88 on two interruption variants. No correct pair was lost and no new false match appeared. These groups share footage and sometimes deliveries. Keep their results separate.

The [44 quiet controls and eight Crew comparisons](controls.jsonl), [24 repeat cases](v43-edges.jsonl), [176 individual edits](isolated_donors.py) and [26 prefix comparisons](suffix.jsonl) reproduced their earlier maps. In the eight Crew cases at A33/B28, two clean targets and two edited targets are handled correctly. Two clean targets are missed and two blends pass. Each case retains the other 38 correct pairs.

## Separating prediction from the edit

[32 Crew delivery maps](crew-rate.jsonl) · [Generation and verification](crew_rate.py)

We crossed the presence of a 1% forward blend at A33/B28 with three earlier 1% edits enabled or disabled, four prediction settings and two rate controls. The delivery drops reference frames 21–25, changes the ticker and crops the picture. The reference stays fixed. We compared CRF 23 and QP 23 with I/P and P/B quantizer ratios set to one and adaptive quantization off for QP. Each row below includes two clean targets and two blended targets. The saved maps cover both builds, both interfaces and both deck orders.

| AVC setting | Delivered frame type at 28 | Clean accepted / 2 | Edits accepted / 2 | All correct / eligible | Other errors |
| --- | --- | ---: | ---: | ---: | ---: |
| CRF · adaptive B | B | 1 | 1 | 153 / 164 | 0 |
| CRF · no B | P | 2 | 2 | 156 / 164 | 0 |
| CRF · all intra | I | 2 | 2 | 156 / 164 | 4 |
| CRF · fixed B schedule | B | 2 | 2 | 146 / 164 | 0 |
| QP · adaptive B | P | 2 | 2 | 156 / 164 | 0 |
| QP · no B | P | 2 | 2 | 158 / 164 | 2 |
| QP · all intra | I | 2 | 2 | 160 / 164 | 0 |
| QP · fixed B schedule | B | 2 | 2 | 152 / 164 | 0 |

The adaptive rule changed frame 28 from B to P between CRF and QP. Forcing a fixed B schedule kept the same picture types in all eight deliveries. The earlier edits flipped both target decisions only under adaptive B at CRF 23. Even with all-intra QP, where the decoded change was confined to frame 28, both edited targets passed. Prediction alone cannot explain these errors.

The target changed pixels in all 16 clean versus blended comparisons. Both v49 and v50 kept 1,237 of 1,312 eligible observations. Both admitted 15 of 16 target edits and six earlier edits, and missed one clean target. These results stress one difficult position on one source. The design includes four of the eight original controls. The two rate settings do not imply equal quality or bitrate. Neither the frame type nor earlier edits alone can determine whether the center is clean.

Next we will measure the center against motion from outside the suspect pair, keeping all other decisions fixed. A recovery has to reject the single-edit controls without relying on a known donor or a second encode of the same material.

## Reproduce

From this directory, check the saved ledgers without processing any video. Python with NumPy is required.

```sh
set -eu
python3 -B -m unittest test_sides test_center_only
for check in runcheck side_residuals adjacent_swap center_only sided_trials crew_rate; do
  python3 -IB "$check.py"
done
for group in news fresh; do
  python3 -IB "${group}_neighbors.py" --check "$group-v50.jsonl" --baseline "$group-v49.jsonl"
done
```

Use the pinned builds above and in the [v49 report](DISTRIBUTED.md). Each build directory needs framealign and ffmpeg. Use the same FFmpeg and libx264 builds for the encoder, the [verified non-reserve inputs](README.md#reproduce) in CACHE and a fresh output directory. The default free space floor is 16 GiB. These runs used `--floor-gib 10`.

```sh
set -eu
out=$(mktemp -d)
python3 -IB replay.py --build "$V50" --cache "$CACHE" --out "$out/run"
python3 -IB runcheck.py --run "$out/run"
python3 -IB runcheck.py --build "$V50" --cache "$CACHE" --out "$out/probes.jsonl"
for group in news fresh; do
  python3 -IB "${group}_neighbors.py" --build "$V50" --cache "$CACHE" --out "$out/$group.jsonl" --baseline "$group-v49.jsonl"
  cmp "$out/$group.jsonl" "$group-v50.jsonl"
done
for experiment in sided_trials crew_rate; do
  python3 -IB "$experiment.py" --v49 "$V49" --v50 "$V50" --cache "$CACHE" --out "$out/$experiment.jsonl"
done
for experiment in side_residuals adjacent_swap suffix; do
  python3 -IB "$experiment.py" --build "$V50" --cache "$CACHE" --out "$out/$experiment.jsonl"
done
python3 -IB isolated_donors.py --build "$V50" --cache "$CACHE" --out "$out/edits.jsonl" --impact "$out/impact.jsonl"
python3 -IB sided_demo.py --build "$V50" --cache "$CACHE" --out "$out/demo"
python3 -IB controls.py --v41 "$V41" --v42 "$V50" --cache "$CACHE" --out "$out/quiet.jsonl"
cmp "$out/quiet.jsonl" controls.jsonl
python3 -IB replay_edges.py --build "$V50" --cache "$CACHE" --out "$out/edges.jsonl"
cmp "$out/edges.jsonl" v43-edges.jsonl
```

The quiet controls retain the [v41 baseline](README.md) and the older option names. The verifier prints the earlier v49 changes before the v50 comparison.
