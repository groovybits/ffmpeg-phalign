# Can a neighboring picture explain the error?

An encoded copy and a blend can point to exactly the same time. The previous [motion study](MOTION-WINDOWS.md) found that even a convincing trajectory could admit a blend. This experiment keeps the timing search intact. It asks one final question about each accepted pair. Does a specific neighboring exposure explain the difference better than the normal error nearby?

## What changed

The [shared Rust check](https://github.com/groovybits/framealign/blob/e60505e6440f8f7fab278726466e25d9b87f99ba/exposure.rs) runs under `--context` in the CLI and `context=1` in FFmpeg. Both remain optional. There is no extra C matcher.

1. Start with the difference between two 16 × 16 luma grids. Remove the mean and the part predictable from the average image to reduce brightness and contrast effects.
2. Average the two inputs' changes toward the preceding picture. Repeat toward the following picture. Fit the observed difference to each direction separately. Check that the weight remains consistent after removing movement shared by both directions. Swapping the inputs reverses its sign.
3. Measure how strongly the same pattern appears in the four surrounding errors on each side. Exclude the center from this estimate. Insist on a strong fit, a clear advantage over the other direction, and a signal above the local background. Missing neighbors and known offset changes stop this check.

The check uses a fixed snapshot after recovery and can only withhold pairs. A withheld pair appears as `neighbor_exposure` in the CLI's `possible_mixtures` list. This is a warning about identity. It cannot establish the original mixing percentage. Each check uses nine positions, but the whole FFmpeg adapter still waits for both inputs to finish.

## Results on generated pictures

Each source has 80 distinct pictures. In an edited copy, mix 14 pictures with their successors, then one and 23 with their predecessors. Change every target before H.264 encoding at CRF 20, 31 or 39. Repeat with contributions of 5%, 10%, 15% and 25%. Count only the untouched 42 pictures per edited comparison as eligible. A blend at the right time counts as wrong. Each row below combines correlated versions of the same scenes.

| Edited comparisons | Missed / eligible, both builds | Earlier wrong / accepted | New wrong / accepted | Wrong removed | Correct lost |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Four fixed patterns](exposure-v5-fixed.json) | 344 / 2,016 (17.06%) | 705 / 2,377 (29.66%) | 580 / 2,252 (25.75%) | 125 | 0 |
| [Courtyard and glider](exposure-v5-fresh.json) | 283 / 1,008 (28.08%) | 528 / 1,253 (42.14%) | 515 / 1,240 (41.53%) | 13 | 0 |
| [Held-out sorter and canopy](exposure-v5-confirm.json) | 356 / 1,008 (35.32%) | 320 / 972 (32.92%) | 279 / 931 (29.97%) | 41 | 0 |

The first two new scenes informed refinement. The sorter and canopy were reserved until the final rule was fixed. Across 24 separate clean comparisons, both builds recovered 834/960, 362/480 and 319/480 correct pairs in the same group order. All accepted pairs there were correct. Both input orders were verified on all 120 comparisons. The new CLI and the patched filter agreed on indices, distances, steps and original presentation timestamps. The test also verifies that every removed pair is listed with its prior distance, and that no new pair enters the map.

Weak mixtures remain the largest obstacle on the fixed patterns. Of 456 deliberately altered positions per level, errors fell from 381 to 312 at 5%, 223 to 180 at 10%, 71 to 61 at 15% and 30 to 27 at 25%. The mix frequency is deliberately high. These error rates describe this test set only.

## When compression looks like a blend

In the courtyard clip at CRF 20 the final 15% mixture is at zero-based position 68. Positions 69–79 are identical at the encoder input in both copies. A first version of the rule treated position 69 as a blend. In the [controlled re-encode](test_exposure_tail.py), all 11 decoded gray thumbnails in the unmodified tail differed between the two encodes. Forcing a keyframe at 69 in both files reduced that count to **zero**. See the [per-position differences](exposure-tail-v5.json). The experiment measures the effect of changing the encoding history. It does not identify one specific encoder mechanism.

We raised the required share of residual energy explained by the neighboring picture to at least one third, with additional evidence required below half. The revised check keeps position 69 in both encodes. On the fixed patterns it gives up nine detections compared with the first version. On courtyard and glider it gives up nine more and retains the genuine picture.

**Decision.** Keep the stricter rule under the experimental context option. The [54-case comparison](parity-context.json) including native PHAlign reproduced its earlier counts, and the [11 gap and cadence checks](test_bridge.py) still recovered 870 of 870 pairs. All 119 per-pair PSNR and SSIM results in the five-second demo were unchanged. The next difficult case is a small moving object whose contribution is diluted by averaging the full picture.

## Reproduce

For these recorded results use [the bridge.4 instructions and adapter](https://github.com/groovybits/ffmpeg-phalign/blob/05ab6fb820fe2d04331a8bdc9d56bc983020feab/BRIDGE.md) pinned to Rust revision `e60505e6440f8f7fab278726466e25d9b87f99ba`. The [newer study](SPARSE.md) adds another screening step. Set `CLI` and `FF` to those binaries. Use another FFmpeg with FFV1, libx264 and mandelbrot on PATH, plus ffprobe and Python with NumPy. The comparison CLI uses the prior context revision. Use new destinations for the worktree and outputs.

```sh
git -C ../framealign-core worktree add --detach ../framealign-before e794deb38888f806d0c6c35a91402205421cfd00
cargo build --manifest-path ../framealign-before/Cargo.toml --locked --offline --release
OLD=../framealign-before/target/release/framealign
python3 -B test_exposure.py "$OLD" "$CLI" "$FF" result-fixed.json --suite fixed
python3 -B test_exposure.py "$OLD" "$CLI" "$FF" result-fresh.json --suite fresh
python3 -B test_exposure.py "$OLD" "$CLI" "$FF" result-confirm.json --suite confirm
python3 -B test_exposure_tail.py "$CLI" "$FF" result-tail.json
python3 -B test_bridge.py "$FF" "$CLI" --enhanced --context
```

The [paired harness](test_exposure.py) and the [first](hidden_motion.py) and [second](confirm_motion.py) sets of generated scenes contain no downloaded footage. Exact counts can depend on the encoder and decoder versions. These runs used FFmpeg 9.0.1 and NumPy 2.5.2.
