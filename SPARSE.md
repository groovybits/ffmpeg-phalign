# Can a small moving region reveal a blend?

A stationary background can hide the only part of an image that changes. The [Rust matcher](https://github.com/groovybits/framealign/blob/c46df51146070f40aafa4dcf42965feb8c00ad83/sparse.rs) now keeps the strongest 32 changes from each 32 × 32 gray thumbnail before averaging it down to 16 × 16. The CLI and the two-output FFmpeg filter use the same check in context mode. It can only withhold a proposed pair. The CLI records the reason as `sparse_motion`.

## How the check works

1. Rank positions by their largest change toward either adjacent picture, after subtracting the average brightness change. Choose positions independently on each input. A candidate needs at least 16 shared positions.
2. Fit the difference between inputs to their shared motion. Check that enough evidence remains after accounting for contrast and the motion common to both directions. Require similar signed shifts at the center, both immediate neighbors and at least one more observation within three positions.
3. A picture translated in space can look late on a moving edge. Keep the original decision if an image gradient indicates a plausible displacement. An early version without this precaution lost correct pairs on a spatial shift.
4. A large moving pattern can also trigger a local test. If either input's selected positions account for less than two thirds of its squared activity, require the fitted signal to exceed the pooled picture's RMS difference by a factor of 1.5. This restored an unmodified CRF 42 picture in the reference suite. It also gave up seven detections on the four fixed patterns.

The check uses at most four earlier and four later pictures. Its input record is at most 176 bytes per interior picture in this build. The current adapter still retains the input frames until EOF. The test does not recover missing pairs or prove a specific blend percentage. It is intentionally conservative near edits, at clip ends and for isolated changes.

## Results

The [same source edits](test_exposure.py) are applied before H.264 encoding at CRF 20, 31 and 39. Each edited comparison contains 42 eligible pictures and 38 mixtures. Contributions are 5%, 10%, 15% and 25% of the adjacent picture. The earlier build is [bridge.4](https://github.com/groovybits/framealign/releases/tag/v0.3.0-alpha.9-bridge.4). Both builds used context mode. Count each comparison once after checking both input orders.

| Edited comparisons | Missed / eligible in both builds | Wrong / accepted before | Wrong / accepted after | Wrong removed | Correct lost |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Four fixed patterns](sparse-final-fixed.json) | 344 / 2,016 | 580 / 2,252 | 570 / 2,242 | 10 | 0 |
| [Courtyard and glider](sparse-final-fresh.json) | 283 / 1,008 | 515 / 1,240 | 491 / 1,216 | 24 | 0 |
| [Sorter and canopy](sparse-final-confirm.json) | 356 / 1,008 | 279 / 931 | 203 / 855 | 76 | 0 |
| [Fish and drafting wheel](sparse-final-patches.json) | 494 / 1,008 | 466 / 980 | 412 / 926 | 54 | 0 |
| [Held-out window and circuit board](sparse-final-verify.json) | 685 / 1,008 | 110 / 433 | 108 / 431 | 2 | 0 |

The 144 edited comparisons removed **166** additional false accepts with no correct pairs lost. One detection came from the 5% cases, 48 from 10%, 71 from 15% and 46 from 25%. All 36 clean comparisons together kept 1,978 of 2,880 eligible pairs with zero wrong matches. The scenes are reused at different settings. These are stress tests with deliberately frequent blends.

The final two scenes were held back until the rule was fixed. They show the limit of the gain. The circuit board supplied both newly detected blends. The matcher found **zero** eligible pairs in the edited frosted window clips. A check that can only exclude pairs cannot help a scene with no starting match.

[Thirty additional controls](sparse-final-edits.json) cover cuts, holds, alternating disjoint samples, a temporary offset change and a whole-picture translation. The translation controls yielded no matches in either version. Both versions made the same error when a repeat and a deletion restored the old offset. In the fish scene at CRF 20, candidate 42 contains source 41. Both chose source 42. The later [short edit study](EXCURSION.md) revisits this failure. The spatial control uses shared source IDs for eligibility even though the images are translated.

The [54-case reference](parity-context.json) and native PHAlign comparisons retained the earlier counts. The Rust path found 3,248 of 3,359 eligible pairs and one false match. The 11 gap and cadence cases still found 870 of 870. All 119 PSNR and SSIM rows from the short demonstration were unchanged.

## Matching gray conversion in FFmpeg

A separate adapter correction affects distance measurements even when the selected indices already agree. The legacy gray scaler did not receive the source frame's color matrix. [The adapter](vf_framealign.c) now scales through the frame API using the same gray output range and progressive settings as the CLI. It operates on a temporary frame reference. The original frames remain the filter outputs.

In a [generated color test](test_matrix.py) using the same Rust code, the previous adapter disagreed on 11 of the 48 BT.709 hash distances. The updated adapter agreed on all 48. Both agreed on all 48 in each of the unspecified and SMPTE 170M cases. The test checks both orders, timestamps, cadence and distances, and compares each selected output with the source's decoded YUV bytes.

## Reproduce

Use the [bridge.5 instructions](https://github.com/groovybits/ffmpeg-phalign/blob/f34b1c6a36cdf40c12db9820516f5b7e918d6871/BRIDGE.md) with the adapter checked out at `f34b1c6a36cdf40c12db9820516f5b7e918d6871`. The historical test below expects every new rejection to be a mixture. Set `CLI` and `FF` to its binaries. These commands assume a fresh output directory for each checkout and no custom Cargo target path. A separate FFmpeg with FFV1, libx264, mandelbrot and testsrc2 is needed on PATH. The recorded runs used FFmpeg 9.0.1 and NumPy 2.5.2.

```sh
git -C ../framealign-core worktree add --detach ../framealign-bridge4 e60505e6440f8f7fab278726466e25d9b87f99ba
cargo build --manifest-path ../framealign-bridge4/Cargo.toml --locked --offline --release
OLD=../framealign-bridge4/target/release/framealign
for suite in fixed fresh confirm patches verify
do
    python3 -B test_exposure.py "$OLD" "$CLI" "$FF" "run-$suite.json" --suite "$suite"
done
python3 -B test_sparse_edits.py "$OLD" "$CLI" "$FF" run-edits.json
python3 -B test_matrix.py "$CLI" "$FF"
python3 -B test_exposure_tail.py "$CLI" "$FF" run-tail.json
python3 -B test_bridge.py "$FF" "$CLI" --enhanced --context
```

For the old color-path comparison, check out the [previous adapter](https://github.com/groovybits/ffmpeg-phalign/tree/05ab6fb820fe2d04331a8bdc9d56bc983020feab) in a separate directory, build it against the **current** Rust core, and supply that executable via `--previous-filter` to `test_matrix.py`. The original native PHAlign filter stays available independently.
