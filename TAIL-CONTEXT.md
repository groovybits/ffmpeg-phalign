# Which frames change an alignment after a blend?

December 20, 2026 · Christi Kennedy · [FrameAlign bridge.7](https://github.com/groovybits/framealign/releases/tag/v0.3.0-alpha.9-bridge.7)

The last 11 frames of two videos were identical before encoding. With ordinary H.264 compression, **all 121 of those pictures** across 11 comparisons differed after decoding. A keyframe at the first clean position made all 121 pairs byte-identical in these encodes. Even with identical decoded pictures, the matcher still gave up three correct pairs when we changed only the earlier part of the clip.

This study extends the earlier [one-scene keyframe check](EXPOSURE.md#when-compression-looks-like-a-blend). The shared matcher and both FFmpeg filters are unchanged. The new controls separate two ways the past affects a decision.

## The comparison

Start with 80 unique pictures. Alter 38 of them by mixing a neighboring exposure into the picture. The final altered picture is 68, counting from zero. Positions 69 through 79 have identical source pixels. Encode both versions with x264, first normally, then with a keyframe at 69 in each. Check every timestamp, the actual keyframe positions and the decoded Y, Cb and Cr bytes.

For each encoding condition, keep a copy of the decoded prefix and the final eleven pictures from both files. Cross them four ways using lossless FFV1. Verify the decoded samples and timestamps of each combination. The unchanged combinations must reproduce the pair sets from the original H.264 inputs. C identifies the control encode. M identifies the encode with earlier mixtures.

| Prefix to 68 | Final pictures from 69 | Test |
| --- | --- | --- |
| C | C | Unaltered control |
| M | C | Change only the decoded prefix |
| C | M | Change only the decoded ending |
| M | M | Both portions from the edited encode |

The Rust CLI and Rust-backed FFmpeg filter process both orders on the actual encodes and all four lossless combinations. We compare pair indices, distances, timestamps and step counts. Each position is counted once per comparison. A change means a correct pair appeared or disappeared when we swapped one portion with the other held constant. The two effects can overlap.

| Cases | Ending positions | Different decoded frames | Affected by prefix | Affected by ending | Both effects |
| --- | ---: | ---: | ---: | ---: | ---: |
| Three earlier cases, ordinary | 33 | 33 | 2 | 2 | 2 |
| Three earlier cases, keyframe | 33 | 0 | 0 | 0 | 0 |
| New motion cases, ordinary | 88 | 88 | 11 | 11 | 6 |
| New motion cases, keyframe | 88 | 0 | 3 | 0 | 0 |

In the new ordinary encodes every prefix effect was within four pictures of the boundary. Differences in the ending affected three positions farther away, including positions 76 and 77 in the high-compression dials test. In the keyframe runs, the remaining prefix effects were at 71 in the dials scene and 71–72 in the slats scene. All three were genuine pairs withheld by the matcher. No wrong pair was accepted in the final eleven positions.

On the new edited encodes, adding that keyframe gained seven valid ending pairs and lost four, going from 39 to 42 of 88. For the unedited encodes it gained two and lost ten, going from 53 to 45. The image content and encoder decisions can also change before the forced keyframe. A keyframe is useful for this experiment and does not guarantee better alignment.

[Full results by position and channel](tail-context.json) · [Control experiment](test_tail_context.py) · [Generated dials and slats](tail_scenes.py)

## Match quality on the 44 generated H.264 encodes

These counts include the control and edited encodes with and without the forced keyframe. They exclude the diagnostic splices. We count forward once and verify the reverse result. Misses use unique source pairs as the denominator. Wrong matches use all accepted pairs. Here every wrong acceptance was a deliberately blended picture.

| Inputs | Matcher | Correct | Missed / eligible | Wrong / accepted |
| --- | --- | ---: | ---: | ---: |
| 12 fixed | Shared Rust | 724 | 8 / 732 | 86 / 810 |
| 12 fixed | Native PHAlign | 728 | 4 / 732 | 212 / 940 |
| 32 new | Shared Rust | 1,185 | 767 / 1,952 | 136 / 1,321 |
| 32 new | Native PHAlign | 498 | 1,454 / 1,952 | 60 / 558 |

On fixed cases Rust found two correct pairs that native missed and gave up six unique to native. On the new cases the same comparison was 777 gained and 90 lost. Rust accepted more blended pictures in absolute numbers on the new cases. Its wrong share was 10.30% versus 10.75% for native. Both need work before these pairs can be trusted for unattended quality measurement.

Native PHAlign uses window 8, distance 10 and SADD enabled. The Rust profile uses relock, texture, blend guard and context. Each video goes through PSNR and SSIM after alignment in both orders. The test checks one score line of each type per match and independently computes the mean squared error of all three planes from the original decoded pictures at those reported indices. That verifies which pictures get scored. It does not make a wrong match correct.

[Metric checks](test_tail_metrics.py) · [Both orders and differences between matchers](paired-tail-metrics.json)

## Reproduce

Use Python 3.10+ with NumPy, ffmpeg with libx264 and FFV1, ffprobe, Rust, Make, a C compiler, curl, patch, tar and xz. Run in this research checkout. The default isolated build contains both FFmpeg filters. Keep the regular FFmpeg on PATH for the encodes. Use new output filenames.

```sh
set -e
git clone --branch v0.3.0-alpha.9-bridge.7 https://github.com/groovybits/framealign.git ../tail-core
git -C ../tail-core rev-parse HEAD
cargo build --manifest-path ../tail-core/Cargo.toml --release --offline --locked
sh build-bridge.sh ../tail-core > build-tail.log
CLI=../tail-core/target/release/framealign
FF=$(sed -n 's/^Research executable: //p' build-tail.log)
test -x "$FF"
python3 -B test_tail_context.py "$CLI" "$FF" run-context.json
python3 -B test_tail_metrics.py "$FF" run-context.json run-metrics.json
```

The source revision is [4d86476](https://github.com/groovybits/framealign/commit/4d86476f08d5eec51bcb75e60a303fe0d1d35a11). The recorded runs used FFmpeg 9.0.1 and NumPy 2.5.2. The earlier cases are courtyard, weave and sorter. The two new generated scenes each have straight and reversing motion. They share the same prefix within each scene. Each variation pairs 15% mixing with CRF 31 and 5% with CRF 39. These settings cannot isolate blend strength from compression. Variations of a scene are correlated. These numbers cannot predict general accuracy on independent programs.

## Decision

Keep bridge.7. Test a change to the matching context right at a suspected edit, using a separate control for the effect of the altered decoded pixels. A decoder keyframe alone cannot tell us when the matcher should forget earlier evidence. The filter still waits for both inputs to end.
