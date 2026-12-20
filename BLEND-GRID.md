# When compression changes which blends slip through

December 20, 2026 · Christi Kennedy · [FrameAlign bridge.7](https://github.com/groovybits/framealign/releases/tag/v0.3.0-alpha.9-bridge.7)

In the [first experiment](TAIL-CONTEXT.md), we paired a 5% blend with one compression setting and a 15% blend with another. That left a question open. Which change made the match fail?

We tried both blends and an unaltered control at **each** compression setting. On these two scenes the answer switched with compression. At CRF 31 the matcher let through more of the 5% blends. At CRF 39 it let through more of the 15% blends. Both scenes showed the reversal under both motion paths when pooling the two keyframe settings. It also appeared when we pooled the scenes and split by keyframe setting.

## The same pictures at two compression levels

Each row covers eight 80-frame H.264 clips. Two generated scenes, dials and slats, each play straight through or reverse direction at frame 69. Encode each with the normal x264 keyframe decisions and with an extra keyframe at 69. At 38 positions, the edited inputs contain 5% or 15% of a neighboring picture. For the control, leave those positions untouched.

| x264 CRF | Neighbor contribution | Correct at the 336 common clean positions | Blends accepted / 304 blended positions | Wrong / all accepted |
| --- | ---: | ---: | ---: | ---: |
| 31 | None | 298 | No blends | 0 / 556 |
| 31 | 5% | 323 | 181 / 304 | 181 / 504 |
| 31 | 15% | 284 | 92 / 304 | 92 / 376 |
| 39 | None | 115 | No blends | 0 / 236 |
| 39 | 5% | 109 | 44 / 304 | 44 / 153 |
| 39 | 15% | 116 | 85 / 304 | 85 / 201 |

The clean-position column counts the same 42 positions per clip across all three versions. The controls have 640 eligible positions in total. Every wrong pair involved a blend. A blend can retain convincing timing while failing to represent one original picture. Even without any blends, raising CRF from 31 to 39 reduced correct matches from 556 to 236 out of 640. A lower count of false matches can simply mean the matcher is accepting fewer pictures overall.

## What the test establishes

The standalone Rust matcher and FFmpeg’s Rust-backed filter agreed on all 48 encodes in both orders, including frame indices, timestamps, distances and step counts. We count each pair once. The test reuses 32 encodes from the earlier experiment and adds 16 combinations. It checks the common measurements against the saved results. The generated scenes share many frames, and this is a development test. It does not estimate performance on arbitrary video or compare the native phalign filter.

Keep the released matcher unchanged. Before accepting a change that recovers frames after an edit, compare newly accepted pairs with known blends at both compression levels. Check individual positions so a recovered frame cannot hide a lost one.

[Per-position results](blend-grid.json) · [Test code](test_blend_grid.py) · [Scene generator](tail_scenes.py)

## Reproduce

Use this research revision with Python 3.10 or newer, NumPy, a standard FFmpeg with FFV1 and libx264, ffprobe and the [bridge build prerequisites](BRIDGE.md#reproduce-the-build). The comparison used FFmpeg 9.0.1 and NumPy 2.5.2. Encoder and library versions may change individual decoded pictures. Use a clean checkout and a fresh sibling directory for the Rust source.

```sh
set -e
git clone --branch v0.3.0-alpha.9-bridge.7 https://github.com/groovybits/framealign.git ../grid-core
cargo build --manifest-path ../grid-core/Cargo.toml --release --offline --locked
sh build-bridge.sh ../grid-core > build-grid.log
CLI=../grid-core/target/release/framealign
FF=$(sed -n 's/^Research executable: //p' build-grid.log)
test -x "$FF"
python3 -B test_blend_grid.py "$CLI" "$FF" blend-grid.json --check
```

To record another build, replace the last two arguments with a fresh JSON filename. The test never overwrites an existing report.
