# Beta 3 · Small areas of motion and distant changes in a match

[v50 · Two more blends excluded and a controlled check of missed clean neighbors](SIDES.md)

Christi Kennedy · Ensomnia Labs · December 22, 2026 · v49 research

[Shared Rust core](https://github.com/groovybits/framealign/blob/9d56113c364a1c575b76cca98df92100c98666da/regional/temporal_mix.rs) · [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/blob/1f0607d084d40e1ef8a4e540ddf0f5fc8c01e367/BRIDGE.md) · [v48 baseline](RISING.md) · [Test setup](README.md#reproduce)

**Two more News blends stayed out of scoring.** Motion in at least three separated tiles confirmed an edit that was faint when averaged over the entire picture. We also isolated a case in which changing one decoded picture affected 13 decisions, even one 69 frames later. Recovery remains experimental.

## Fixed benchmark

| Split | Correct / eligible | Missed | Correct / accepted | Accepted blends | Wrong times |
| --- | ---: | ---: | ---: | ---: | ---: |
| Evaluation · v48 | 8,310 / 18,936 | 10,626 | 8,310 / 8,343 | 33 | 0 |
| Evaluation · v49 | 8,310 / 18,936 | 10,626 | 8,310 / 8,341 | 31 | 0 |
| Development · both | 8,572 / 15,850 | 7,278 | 8,572 / 8,669 | 79 | 18 |

Across the 216 evaluation and 181 development comparisons, all 16,882 previously correct matches survived and no false match was added. Evaluation precision rose from 99.60% to **99.63%** at **43.88% coverage**. We now withhold 52 of the original 83 evaluation blends. The 31 that remain are Crew 14, News 11, Foreman 2, Landscape Quiet 2 and Portrait Active 2. Both reserve sources remain sealed. This is a regression benchmark on known sources. These numbers do not estimate accuracy on unseen video.

[Run data](v49.json) · [Verifier](distributed.py) · [Edit maps](maps.jsonl). Each case counts once. The Rust CLI and the Rust-backed FFmpeg filter ran in both input orders. The checks cover coordinates, timestamps, steps, retained distances and decoded samples on both filter outputs. The native C filter is unchanged. Beta 2 remains the current suite.

On News the 12% forward blend at zero-based frames **78 and 88** had enough support in three and four moving tiles respectively. The [VMAF test](distributed_demo.py) received 96 samples in either order, down from 98. Of these 85 are correct and **11 are still blends**. The clip also has 12 missed eligible pictures.

## When a quiet picture can be withheld

The [rising-motion check](RISING.md) still needs seven observations in up to ten slots and two independently strong centers. A quiet observation cannot count as one of those two. Within an established sequence, a picture with two to four luma levels of whole-picture RMS motion can now be withheld if all of these conditions hold.

* At least three complete 16×16 tiles agree with the whole picture on direction. They span at least two tile rows and two tile columns.
* Each tile has at least eight levels of RMS motion, a direct projection of at least 6% and correlation of at least 0.40 between excess difference and motion.
* The whole-picture correlation is at least 0.30, the projected excess is between 3% and 11%, and the curvature and detail observations do not conflict.

The extra check uses the same pixel pass and the same 85-center limit. It changes only which previously matched pairs can be withheld. It never admits a new pair. The bridge still operates on bounded completed inputs.

## Extra compression controls

| Group | Deliveries | Correct / eligible on both | Accepted blends v48 → v49 |
| --- | ---: | ---: | ---: |
| [News](news-v49.jsonl) | 24 | 2,086 / 2,438 | 263 → 248 |
| [Later Mobile and Crew](fresh-v49.jsonl) | 24 | 1,955 / 2,088 | 513 → 513 |
| [Eight AVC settings on News](quiet-tiles.jsonl) | 48 | 4,056 / 4,880 | 419 → 410 |

The first group includes the original forward delivery. The last [experiment](quiet_tiles.py) tests clean, forward, reverse and three interruption recipes. The first four settings informed the check. The next four accounted for six of the nine additional exclusions. Of 40 deliberately skipped positions, 35 remained matched and none was vetoed. Five were already absent. These groups share pictures and must remain separate from the full benchmark. All seven clean Mobile interruptions at 64 or 65 are still incorrectly withheld.

The [178 existing controls](v49-probes.jsonl) retained the same accepted maps. There was no change in 44 quiet and 24 repeat controls. In eight Crew deletion controls, A33/B28 still has two correct accepts, two correct rejections, two wrong accepts and two misses. Each control retains its other 38 correct pairs.

## One-percent edits

[Generator](isolated_donors.py) · [176 matched deliveries](isolated-v48.jsonl) · [Changes elsewhere in the sequence](isolated-impact.jsonl). Each of the 44 previously withheld clean Mobile positions was edited in turn. These are encoding-specific positions across three AVC deliveries. We added 1% of a donor one or two frames before or after the center. All 176 edits changed the decoded target. The two builds reproduced the same decisions and the same changed coordinates in both orders on both interfaces. One shared ledger records those observations.

| Donor | Withheld / 44 | Wrong accepts |
| --- | ---: | ---: |
| Previous frame | 43 | 1 |
| Next frame | 42 | 2 |
| Two frames earlier | 43 | 1 |
| Two frames later | 39 | 5 |

The screen withheld 167 of 176 edited centers. It also withheld **all 44 clean controls**. This is a sensitivity check on deliberately selected examples. The 20 positions without a [known identical AVC alternative](RISING.md#indistinguishable-deliveries) accounted for six of the nine false accepts in 80 attempts. Across all positions in the 176 deliveries the matcher kept 12,938 of 17,072 eligible pairs and accepted 1,716 mixed frames among 14,654 pairs. Every delivery also contains a recurring 12% mix. None of these totals enters the 397-case benchmark.

## How far a decision can move

[Follow-up · Why changing frame 36 affected frame 105](VOTES.md)

In 76 of the 176 deliveries a different position also changed its decision. An earlier decision changed in 31 deliveries and a later one in 70. The groups overlap. Relative to the corresponding clean-center delivery, 50 other clean pairs appeared and 76 disappeared. There were also 81 newly accepted and 22 newly withheld blends elsewhere. These changes compare **two different inputs to the same matcher**. They are not regressions between builds.

[Locality measurements](context-radius.jsonl) · [Check](context_radius.py). In 105 of 229 changed decisions, the center and both adjacent decoded pictures were byte-identical across deliveries. The center was present in both maps before temporal screening. In 53 instances the luma and reviewed positions stayed unchanged within ten frames on either side. In ten instances that held for a radius of 40. No instance exceeded the 84-frame reach of the check.

[Controlled prefix experiment](suffix.py) · [26 v49 comparisons](suffix.jsonl). Trial 124 mixes 1% of frame 4 into frame 5 at GOP 40 and CRF 25. The two encodes differed only at decoded frames 5–39. We spliced those decoded prefixes into the control, transferred them losslessly and checked the map again in both input orders. All 26 comparisons presented the same 110 coordinates to the temporal screen.

The two trials ending at 35 and 36 differ only at frame 36. That change allowed 13 more pairs through, including clean frame 105 and the actual blend at frame 5. Inserting frame 36 alone, inserting only frames 5 and 36, or replacing the whole differing span except 36 did not change the control decisions. The interaction depends on the surrounding sequence. The splices isolate matcher behavior. They are synthetic controls and receive no quality credit. A recovery rule based on that switch alone would introduce an error.

## Can edge direction separate the frames?

[Projections](directional_edges.py) · [Measurements](directional-edges.jsonl). We estimated the more detailed deck from five frames, then measured the difference along each of four possible donor directions. We split high-contrast changes into pixels with little change on the opposite side and pixels changing on both sides. The threshold was 50 luma levels, with the opposite change at most half as large for the one-sided group. We checked both input orders.

With the true donor direction and a matched control encode, the center projection increased in all 176 edits across high-contrast pixels. Without those advantages, the maximum of four projections ranked the edit above a clean control only **57.30%** of the time across 176 × 44 comparisons, counting ties as half. Selecting one-sided pixels yielded 57.12% and the other pixels yielded 55.55%. These are ranking measurements, not matcher precision. The signals do not justify restoring a pair.

[Other contexts](context_edges.py) · [Twelve Crew comparisons and seven Mobile interruptions](context-edges.jsonl). At Crew A33/B28 we aligned the upper 360 lines across the crop and excluded the ticker. With GOP 15, a 1% blend shifted the one-sided projection by −0.0007 without earlier edits and +0.0095 with them. On the seven clean Mobile interruptions the largest high-contrast projection ranged from about 0.032 to 0.200. No projection overrides a decision. Next test whether the same center retains its evidence when the most influential neighboring observation is removed.

## Reproduce

Use the [benchmark inputs and tools](README.md#reproduce) and the pinned [v48](RISING.md) and [v49](https://github.com/groovybits/ffmpeg-phalign/blob/1f0607d084d40e1ef8a4e540ddf0f5fc8c01e367/BRIDGE.md) matched build folders. The following commands use saved ledgers only.

```sh
set -eu
python3 -B -m unittest test_distributed
for name in distributed isolated_donors context_radius suffix directional_edges context_edges quiet_tiles; do
  python3 -IB "$name.py"
done
for group in news fresh; do
  python3 -IB "${group}_neighbors.py" --check "$group-v49.jsonl" --baseline "$group-v48.jsonl"
done
```

To regenerate the evidence offline, use a fresh output directory. Set CACHE to the verified non-reserve inputs and V48 and V49 to the respective build folders containing framealign and ffmpeg. The default space floor is 16 GiB. The measured runs used `--floor-gib 10`. Use matching encoder builds and settings to reproduce the hashes.

```sh
set -eu
out=$(mktemp -d)
python3 -IB replay.py --build "$V49" --cache "$CACHE" --out "$out/run"
python3 -IB distributed.py --run "$out/run"
python3 -IB distributed.py --build "$V49" --cache "$CACHE" --out "$out/probes.jsonl"
for group in news fresh; do
  python3 -IB "${group}_neighbors.py" --build "$V49" --cache "$CACHE" --out "$out/$group.jsonl" --baseline "$group-v48.jsonl"
done
python3 -IB distributed_demo.py --build "$V49" --cache "$CACHE" --out "$out/demo"
python3 -IB quiet_tiles.py --v48 "$V48" --v49 "$V49" --cache "$CACHE" --out "$out/tiles.jsonl"
for version in v48 v49; do
  build=$V48
  if [ "$version" = v49 ]; then build=$V49; fi
  python3 -IB isolated_donors.py --build "$build" --cache "$CACHE" --out "$out/$version.jsonl" --impact "$out/$version-impact.jsonl"
done
python3 -IB context_radius.py --cache "$CACHE" --out "$out/radius.jsonl"
python3 -IB suffix.py --build "$V49" --cache "$CACHE" --out "$out/suffix.jsonl"
python3 -IB directional_edges.py --cache "$CACHE" --out "$out/edges.jsonl"
python3 -IB context_edges.py --build "$V48" --cache "$CACHE" --out "$out/other.jsonl"
```

The [earlier check instructions](TILES.md#reproduce) cover the separate Crew, quiet and repeat controls. Keep the earlier option names.
