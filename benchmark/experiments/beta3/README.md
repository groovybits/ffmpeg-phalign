# Beta 3 · Testing exact matches before scoring

[Current release benchmark · 386 fixed comparisons](FIELDS.md) · Field timing, Beta 2 comparison, remaining coverage and replay commands. Earlier benchmark reports retain their original scope.

[v50 · Two more blends excluded and a controlled check of missed clean neighbors](SIDES.md)

[v49 · Three moving tiles reveal two blends and changing one frame affects 13 decisions](DISTRIBUTED.md)

[v48 · Three more News blends excluded and 24 clean positions with indistinguishable AVC alternatives](RISING.md)

[v47 · Pooling four cells kept eight more Crew blends out of quality scoring](POOLING.md)

[v46 · Prediction tests exposed 96 lost matches. The correction restored 78.](CURVATURE.md)

[v45 · Motion in part of the picture and the seven clean frames it almost cost](TILES.md)

Christi Kennedy · Ensomnia Labs · December 21, 2026 · Opt-in research

[Next result · Testing recurring blends against skipped clean frames in v44](BLENDS.md)

**Three wrong-time matches were removed. All 16,882 previously correct pairs survived across the two splits.** The newly empty Container AVC result has no pictures to score. This is an archived result from the Beta 2 period. Use the [386 fixed comparisons](FIELDS.md) for Beta 3 and later releases.

[Next experiment · Compiled repeat screening in v43](REPEATS.md) · [Accepted coordinates and clocks](maps.jsonl) · [Per-source and recipe totals, changes and unresolved accepts](summary.json) · [Quiet and Crew controls](controls.jsonl) · [Benchmark 1.0](../../README.md) · [Release checks](https://github.com/groovybits/videobench/blob/main/RELEASE.md#beta-3-work-order)

## B3.1 · Full replay

The Rust CLI and the Rust-backed FFmpeg framealign filter agreed on 397 cases in each order on v41 and again on v42. Each comparison counts once. Neither reserved source was selected. These short regression cases have informed development. The numbers do not predict broadcast prevalence, live performance, HDR fidelity or unseen-source accuracy.

| Evaluation, 216 comparisons | Unique pairs found / eligible | Missed | Unique / accepted | Blends | Nonunique repeats | Wrong time | Empty with targets |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Beta 2 | 7,932 / 18,936 (41.89%) | 11,004 | 7,932 / 8,068 (98.31%) | 83 | 50 | 3 | 60 / 178 |
| v28 and v41 | 8,310 / 18,936 (43.88%) | 10,626 | 8,310 / 8,446 (98.39%) | 83 | 50 | 3 | 54 / 178 |
| v42 | 8,310 / 18,936 (43.88%) | 10,626 | 8,310 / 8,443 (98.42%) | 83 | 50 | 0 | 55 / 178 |

| Development, 181 comparisons | Unique pairs found / eligible | Missed | Unique / accepted | Blends | Nonunique repeats | Wrong time | Empty with targets |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Beta 2 | 8,085 / 15,850 | 7,765 | 8,085 / 8,242 | 97 | 42 | 18 | 42 / 149 |
| v28, v41 and v42 | 8,572 / 15,850 | 7,278 | 8,572 / 8,729 | 97 | 42 | 18 | 34 / 149 |

Beta 2 and v28 use the archived [original](../../RESULTS.md) and [geometry](../geometry/) runs. Identical decoded SHA-256 values, authored edits and clocks were required case by case. The 378 evaluation and 487 development gains over Beta 2 were already present in v28. Every v28 coordinate survived in v41. No new non-unique or incorrect match appeared. Counts for individual sources and conditions are under `totals` in the summary. Each split includes its separate core and crowd totals.

The [transport check for the MKV fixtures](../../compare.py) compares indices, Hamming distances, cadence steps, elapsed presentation timestamps, unscored hints and the bytes of both output streams against the original input samples. The variable-rate fixture starts 83 ms late. We preserve the original clocks and subtract each origin for elapsed-time checks. The public ledger stores each ordered map once after requiring exact equality with the reversed run in A/B order. Each v41 and v42 trace stores both pin digests, steps, distances, two hint counts and CPU microseconds in forward then reverse order, each as CLI then graph. Only verified unique coordinates in `unique` earn exact credit. Set subtraction gives the missing coordinates for each version. No footage is included.

| Child CPU seconds, both orders | Evaluation CLI | Evaluation graph | Development CLI | Development graph |
| --- | ---: | ---: | ---: | ---: |
| v41 | 103.23 | 83.89 | 88.12 | 72.38 |
| v42 | 103.54 | 85.30 | 88.66 | 73.27 |

One local run per build. This includes subprocess and decoder costs and excludes fixture preparation. Other tasks were running. Small timing differences do not establish an overhead or throughput guarantee.

## B3.2 · Where the decision comes from

On Container AVC, A69→B70, A70→B71 and A71→B72 all had zero hash distance. All were one picture late. The [shared Rust check](https://github.com/groovybits/framealign/blob/7ee52f6727594f80b23a12f251096c3f4763325b/regional/quiet.rs) looks for a unanimous preference for one adjacent time in two directions. It applies the [seven-picture motion test](../quiet/) only to isolated runs of three to seven initial locks with regular clocks. It can remove a match, never supply a new time. Withholding the three wrong pairs left zero PSNR samples in a direct FFmpeg check in each order.

All 44 quiet controls preserved 3,458 of 4,897 eligible pairs. Wrong times fell from three to zero and 71 mixtures remained. The 18 development wrong times in the broad replay occur with deliberately incorrect field order. They remain unresolved.

The [eight Crew controls](../brackets/paired/) retained the same 38 other pairs each. At A33/B28 there are still two correct accepts, two correct rejections, two false accepts and two misses. An equal-length ticker fixture in Benchmark 1.0 cannot exercise this deletion path.

### Exchanging the decoded picture

Hold the reference constant. Encode Crew with and without earlier edits at 11, 13 and 15. Take the decoded B28 from each clean or blended version and exchange only that picture between two otherwise fixed contexts. The synthetic deliveries use raw video with verified 90 kHz clocks and lossless sample checks. The real encoder and the matcher see separate inputs.

| GOP | Swaps | Distinct decoded deliveries | Target decision |
| --- | ---: | ---: | --- |
| [15](g15.jsonl) | 8 | 8 | Follows which earlier edits were present when B28 was encoded, even after exchanging the surrounding frames |
| [10](g10.jsonl) | 8 | 4 | Always accepted, including the blend |
| [20](g20.jsonl) | 8 | 4 | Always accepted, including the blend |

For GOP 15, once the decoded center is fixed, changing the surrounding frames leaves the target decision unchanged. This narrows the search to the compressed picture. It does not identify an encoder mechanism. For GOP 10, altering the target also changed B23–27 and B29 in the actual encode. Its real maps are recorded separately from the isolated swaps. Repeated pixels and shared content make these dependent controls.

## B3.3 · Screening the remaining accepts

The [offline replay diagnostic](repeats.py) checks the longer unmatched interval for a second moving occurrence of a matched run. A gap imbalance of at least six pictures triggers a search within 96 pictures on the same deck. Compare 4×4 luma averages, six pictures of appearance and five motion vectors in time. Each picture must stay within four luma levels RMS, mean temporal cosine must reach 0.70, and the first and last transitions must reach 0.40. Both windows must show motion. The chosen offset must beat adjacent offsets in both directions. The variation in relative timestamps cannot exceed two milliseconds.

An early motion-only variant also removed a correct Mobile picture. Checking against the two adjacent offsets protected it. The final proposal identified [50 evaluation and 42 development repeats](repeats.json), with no correct pair lost. It examined 69 eligible maps out of 397. On [24 further edits](extra.jsonl), it flagged 104 of 128 nonunique accepts and preserved 1,900 correct pairs. The other 24 remained. The new edits share three development sources. Thresholds were informed by the original benchmark. These diagnostic exclusions are separate from the v42 results.

The remaining 83 evaluation mixtures come from the 12% weak-mix recipe. The 1% Crew test uses separate inputs. No ground-truth exclusion is fed into the matcher. Neither general blend rejection nor automatic safe quality scoring is complete.

## Reproduce

Use Python 3.11+, NumPy and the [assembly environment and media terms](../../README.md). From this directory run the following without media.

```sh
python3 -IB test_audit.py
python3 -IB audit.py
python3 -IB verify.py
```

For the media replay use the [v41 core](https://github.com/groovybits/framealign/tree/b2a2136c838bfcadbda6071c263409b31dfb4699) and [adapter](https://github.com/groovybits/ffmpeg-phalign/tree/33834de16a455d82a127c59ea723f2081c3dac7c), then the [v42 core](https://github.com/groovybits/framealign/tree/7ee52f6727594f80b23a12f251096c3f4763325b) and [adapter](https://github.com/groovybits/ffmpeg-phalign/tree/ff53a51b8cef78feb4423ba26c4f9b0363eef6be). Each build directory must contain framealign and ffmpeg. Use FFmpeg 9.0.1 for assembly. Supply a read-only CACHE with the 13 permitted development and evaluation files from the [manifest](../../sources.json). Keep both reserve files out. A different encoder can change decoded pixels and fail the replay.

```sh
set -eu
out=$(mktemp -d)
for v in v41 v42
do
  build="$V41"
  if test "$v" = v42; then build="$V42"; fi
  python3 -IB replay.py --build "$build" --cache "$CACHE" --out "$out/$v"
  python3 -IB audit.py --version "$v" --check-run "$out/$v"
done
python3 -IB controls.py --v41 "$V41" --v42 "$V42" --cache "$CACHE" --out "$out/controls.jsonl"
python3 -IB repeats.py --reference "$out/v41" --cache "$CACHE" --out "$out/repeats.json"
python3 -IB replay_edges.py --build "$V42" --cache "$CACHE" --out "$out/extra.jsonl"
for g in 10 15 20
do
  python3 -IB exchange.py --gop "$g" --build "$V42" --cache "$CACHE" --out "$out/g$g.jsonl"
done
for f in controls.jsonl repeats.json extra.jsonl g10.jsonl g15.jsonl g20.jsonl
do
  cmp "$f" "$out/$f"
done
```

The default free-space floor is 16 GiB plus scratch space. The recorded runs used `--floor-gib 10`. Resume the same replay command after an interruption. Only complete cases get checkpointed. Use `--source` to process one source per invocation. The audit requires all 397 cases. Fresh builds compare all deterministic fields while allowing different CPU costs and binary digests. To rebuild the ledger from all four archived run roots use `audit.py --collect BETA2_ROOT V28_ROOT V41_ROOT V42_ROOT --dir NEW_DIR`. Each root has core, crowd, dev and cdev subdirectories. CPU totals and run-specific digests will change.
