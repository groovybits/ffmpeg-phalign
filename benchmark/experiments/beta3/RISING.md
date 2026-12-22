# Beta 3 · When movement starts and when compression erases an edit

[v49 · Three moving tiles reveal two blends and changing one frame affects 13 decisions](DISTRIBUTED.md)

Christi Kennedy · Ensomnia Labs · December 22, 2026 · v48 research

[Shared Rust core](https://github.com/groovybits/framealign/blob/86b720d8fa7951bf92822a0c3466ec6a7ad77565/regional/temporal_mix.rs) · [FFmpeg adapter and options](https://github.com/groovybits/ffmpeg-phalign/blob/fd151e5296cbf305dd9c88089c7914b246f6c232/BRIDGE.md) · [v47 results](POOLING.md) · [Benchmark instructions](README.md)

**Three more News blends stayed out of quality scoring.** Both interfaces kept every previously correct pair across 397 comparisons. We also found a limit to clean-frame recovery. In 24 of 44 disputed positions on Mobile, a faintly edited source and its clean counterpart could produce exactly the same video and presentation times. All 44 still count as missed clean pairs in that separate test.

## Fixed benchmark

| Split | Correct / eligible | Missed | Correct / accepted | Accepted blends | Wrong times |
| --- | ---: | ---: | ---: | ---: | ---: |
| Evaluation · v47 | 8,310 / 18,936 | 10,626 | 8,310 / 8,346 | 36 | 0 |
| Evaluation · v48 | 8,310 / 18,936 | 10,626 | 8,310 / 8,343 | 33 | 0 |
| Development · both | 8,572 / 15,850 | 7,278 | 8,572 / 8,669 | 79 | 18 |

Precision on 216 evaluation comparisons went from **99.57% to 99.60%**. Coverage remained **43.88%**. The 33 accepted blends left from the original 83 are Crew 14, News 13, Foreman 2, Landscape Quiet 2 and Portrait Active 2. Across both splits all 16,882 correct pairs survived. The 181 development comparisons still include 18 wrong field times. All these clips have informed development. Both reserve sources remain sealed.

[Saved run](v48.json) · [Coordinate checker](joint.py) · [Edit maps](maps.jsonl). Rust standalone and the Rust-backed FFmpeg filter ran in both input orders. The replay checks timestamps, coordinates, distances, steps and both decoded filter outputs. A comparison counts once. The checker rejects a new false match, any lost correct pair, any removal outside known blends and any distance change at a retained pair. Native PHAlign is unchanged. The default release remains Beta 2.

### What changed in the matcher

A quiet picture immediately before motion can provide evidence of a recurring blend. For the additional whole-picture test the outgoing motion must carry at least twice the incoming energy. The residual direction must agree with the loss of fine detail. Seven observations must agree in up to ten slots spaced three to twelve frames apart, with at least two independently strong centers. The search still spans at most 85 centers. A low-motion observation can help establish timing. Only a center that also passes the existing strong motion and residual check can be excluded. A gap in the pattern never supplies its own evidence.

For News, the test mixes 12% of the following picture into every fifth frame starting at zero-based frame 8. Only **93, 98 and 103** changed decisions in the full benchmark. The [VMAF example](rise_demo.py) verified 98 samples in either order, down from 101 accepted pairs. These include 85 correct matches and **13 residual blends**. Twelve eligible pictures remain unmatched. The sample count checks which frames reached the metric. It cannot establish the quality of a mismatched pair.

## Additional controls

* [178 earlier deliveries](v48-probes.jsonl) had unchanged accepted maps. The [control checker](joint_probes.py) compares exact coordinates against v47. The 44 quiet controls and 24 repeat controls were unchanged. At frame A33/B28 in eight separate Crew ticker and deletion controls there are still two wrong accepts, two misses, two correct accepts and two correct exclusions. Each retained its other 38 pairs.
* [News](news_neighbors.py) · [v47](news-v47.jsonl) · [v48](news-v48.jsonl). Across 24 AVC deliveries, 2,086 of 2,438 eligible pairs stayed matched. Accepted blends fell from 294 to 263. The 31 additional exclusions came from the original forward delivery (3), a three-position interruption (2) and eleven single omissions (26). Fourteen of the 17 deliberately skipped positions remained matched. None of the three other skips was vetoed. There was no gain on the later window or with B-frames disabled.
* [Later Mobile and Crew](fresh_neighbors.py) · [v47](fresh-v47.jsonl) · [v48](fresh-v48.jsonl). Across 24 deliveries of frames 180–299, both builds kept 1,955 of 2,088 eligible pairs and accepted 513 blends. Seven clean pictures at positions 64 or 65 were still excluded around the intentional interruption. These examples vary B-frame allowance at GOP 32 and CRF 26.

No new false acceptance or lost correct pair occurred in these comparisons. Some deliveries and many source frames recur across these tests. Keep their counts separate from the fixed benchmark and from each other.

## Clean neighbors

In three AVC versions of Mobile frames 120–239, 18 clean pictures were withheld at GOP 36 and 13 each at GOP 24 and 40. These 44 positions count encoding-specific decisions. The delivery mixes 12% of the next picture at local position 4 and every fifth picture thereafter except 64. The following pictures should be clean. The tests below deliberately change that assumption. They use a known reference and known timing. None of the proposed overrides runs in the matcher.

1. [Rounding and contrast](follower_stress.py) · [51 deliveries](v48-followers.jsonl). Measure the nonlinear rounding left by a 1% mix after subtracting the linear motion component. Also measure projections on luma changes of at least 48 and 64 levels. Subtract responses two and three frames away on both sides. Requiring a rounding response below −1 and both projections below zero would restore six of 44 but also accept a single reverse edit. Tightening both projections to below −0.005 offered two of 44. It passed the nine pilot deliveries, then would have admitted two real 1% edits at frame 90 on 42 more deliveries.
2. [Nearby evidence](nearby.py) · [270 trials](nearby-v48.jsonl). Also require the mean and median rounding responses at seven or more other positions within 40 frames to be nonpositive. Of 53 proposed positions across 30 deliveries, 24 were edited. We ran both interfaces in both orders on those 30 deliveries. Only three proposals intersected actual vetoes. All were clean, including two of the original 44. None of the other 240 deliveries had a proposal. This selected test did not establish safety.
3. [Donor direction and strength](weak_donors.py) · [63 controls](v48-donors.jsonl). At those three positions, vary the donor by one or two pictures either way and the mix from 0.25% to 2%. Both interfaces checked all 63 deliveries. Ten of the 60 attempted edits rounded away completely in the 8-bit source. Of 50 with changed samples, **21 would have passed the proposed override**. Even a 2% contribution from the following frame could pass. We rejected the override. The three clean baselines remain unscored.

## Indistinguishable deliveries

[Five examples](same-delivery.jsonl) · [Byte comparison](same_delivery.py). At Mobile frame 55, GOP 36 and CRF 26, adding 0.5% of frame 56 changed 17 source samples. Both histories produced identical H.264 elementary streams, all 120 decoded pictures and every presentation timestamp. The same result held for four other edited deliveries. We checked the video payload after extraction to Annex B, excluding unrelated container metadata. Both front ends made the same decisions on each pair of histories.

[All 44 targets](neighbor_limits.py) · [528 edit attempts](neighbor-limits.jsonl). For each withheld clean position we tried four donors at three strengths. Count an alternative only when the source samples changed. For every identical elementary stream we regenerated the container recipe and directly compared the extracted video bytes, decoded pixels, time base and all presentation timestamps with the clean control.

| Contribution | Attempts | Changed before encoding | Identical video after a real change |
| --- | ---: | ---: | ---: |
| 1% | 176 | 176 | 0 |
| 0.5% | 176 | 176 | 23 |
| 0.25% | 176 | 26 | 23 |

The 46 indistinguishable alternatives cover **24 of 44 positions**. There were 10 of 18 at GOP 36, eight of 13 at GOP 24 and six of 13 at GOP 40. At 0.5% alone there were 17 distinct positions. More lookahead, a different fingerprint or access to the same compressed video cannot resolve different source histories that yield identical inputs. These are specific examples with one encoder and recipe. There was no such example among the 176 one-percent trials. The other 20 positions merit investigation. Absence of an observed alternative does not prove a match.

[Decoded differences](neighbor_visibility.py) · [332 remaining variants](neighbor-visibility.jsonl). All 332 changed deliveries with different AVC payloads also changed luma at the target frame. Differences extended to earlier pictures in 83 and later pictures in 324. The sets overlap. At 1% the corresponding counts were 67 earlier and 172 later out of 176. Even with B-frames disabled, neighbors can change when the encoder sees a different center. This experiment observes a difference between two controlled encodes. The clean counterpart is generally unavailable in the field.

The 528 alternatives and the 332 decodes are encoder diagnostics. They confer no credit on either implementation. The next test will compare regions that become visible at the center with regions carried through it, including known edits on either side. A timing suggestion stays separate from an exact pair for scoring.

## Reproduce

Use the [benchmark setup and source manifest](README.md#reproduce) and the pinned [adapter build](https://github.com/groovybits/ffmpeg-phalign/blob/fd151e5296cbf305dd9c88089c7914b246f6c232/BRIDGE.md). Set V48 to the folder containing the paired framealign and ffmpeg binaries and CACHE to the verified non-reserve inputs. Run from this directory. The saved evidence can be checked offline without footage.

```sh
set -eu
python3 -B -m unittest test_audit test_blends test_tiles test_prediction test_pooled test_joint test_fresh_neighbors test_news_neighbors test_followers test_limits
for name in joint joint_probes follower_stress nearby weak_donors same_delivery neighbor_limits neighbor_visibility; do
  python3 -IB "$name.py"
done
for group in news fresh; do
  python3 -IB "${group}_neighbors.py" --check "$group-v48.jsonl" --baseline "$group-v47.jsonl"
done
```

The full replay below uses a new directory. The default free-space floor is 16 GiB. The recorded runs used `--floor-gib 10`. Encoding settings, implementations and sample normalization can affect the recorded hashes. Keep the reference before mixing, the edited source before encoding and the actual decoded delivery distinct.

```sh
set -eu
out=$(mktemp -d)
python3 -IB replay.py --build "$V48" --cache "$CACHE" --out "$out/run"
python3 -IB joint.py --run "$out/run"
python3 -IB joint_probes.py --v48 "$V48" --cache "$CACHE" --out "$out/probes.jsonl"
for group in news fresh; do
  python3 -IB "${group}_neighbors.py" --build "$V48" --cache "$CACHE" --out "$out/$group.jsonl" --baseline "$group-v47.jsonl"
done
python3 -IB rise_demo.py --build "$V48" --cache "$CACHE" --out "$out/demo"
for name in follower_stress nearby weak_donors; do
  python3 -IB "$name.py" --cache "$CACHE" --build "$V48" --out "$out/$name.jsonl"
done
python3 -IB same_delivery.py --cache "$CACHE" --donors "$out/weak_donors.jsonl" --out "$out/twins.jsonl"
python3 -IB neighbor_limits.py --cache "$CACHE" --out "$out/limits.jsonl"
python3 -IB neighbor_visibility.py --cache "$CACHE" --out "$out/visibility.jsonl"
```

To regenerate the v47 baselines, substitute the [v47 pair](POOLING.md) in the news and fresh commands and omit the baseline argument. The [earlier check instructions](TILES.md#reproduce) also cover the separate Crew, quiet and repeat controls.
