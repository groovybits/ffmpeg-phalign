# Is the blend over, or did it pause?

December 20, 2026 · Christi Kennedy · [Shared matcher](https://github.com/groovybits/framealign/tree/4d86476f08d5eec51bcb75e60a303fe0d1d35a11)

FrameAlign found the [three missing pairs](TAIL-CONTEXT.md) at dials 71 and slats 71–72, then removed them. The [motion check](https://github.com/groovybits/framealign/blob/4d86476f08d5eec51bcb75e60a303fe0d1d35a11/consensus.rs#L144-L195) looks up to six positions in each direction. Strong votes from earlier blends survived two weak observations. The central estimate stayed the same when we swapped the earlier pictures. The number of strong neighboring votes went from 1 to 4, 2 to 5 and 1 to 3, respectively. Those votes caused the [mixture screen](https://github.com/groovybits/framealign/blob/4d86476f08d5eec51bcb75e60a303fe0d1d35a11/mixture.rs#L107-L130) to withhold the pairs.

We tried discounting a run of three or more strong votes separated from the center by two weak observations. The experiment passed 111 Rust unit tests and recovered all three pairs in the [48-encode comparison](BLEND-GRID.md). That looked promising until we changed the question.

## A second blend after a pause

Keep the earlier edit through picture 68 and force a keyframe at 69. At position 71 or 72 add 5%, 10% or 15% of the preceding picture for either one frame or four. The two straight-motion scenes give 24 encodes with 60 deliberately blended restart positions. A single 5% blend at dials 71 is enough to expose the problem.

| Tests | Build | Correct / eligible | Wrong / accepted | Wrong at restarted blends |
| --- | --- | ---: | ---: | ---: |
| 48 encodes | bridge.7 | 1,624 / 2,624 | 402 / 2,026 | — |
| Same 48 | Experiment | 1,627 / 2,624 | 402 / 2,029 | — |
| 24 restarts | bridge.7 | 803 / 948 | 276 / 1,079 | 22 / 60 |
| Same 24 | Experiment | 806 / 948 | 287 / 1,093 | 33 / 60 |

**Reject the change.** Every extra wrong pair occurred on a restarted blend. All prior correct pairs were retained. Next, check the candidate picture itself for compression residue versus a small contribution from a neighboring exposure. An interruption in motion evidence alone gives too little information.

## Can sequence timing prove picture identity?

A separate control splits each of five generated clips into even and odd frames. Both halves play at 30 fps and follow the same motion. They share no source picture. We try both phases, with no edit and with 5% or 15% mixing applied before selecting the opposite half. Every opposite-phase input is checked for an empty intersection of source pictures. The positive control encodes the same half twice, losslessly and in H.264.

The released research matcher returned zero matches on all 30 opposite-phase comparisons. It recovered all 400 pairs in ten same-phase comparisons. This test keeps a timing estimate from being mistaken for a match during future sequence work.

All comparisons check the Rust CLI and in-process FFmpeg filter in both orders, including indices, distances, timestamps and step counts. Count each comparison once. These related generated clips deliberately exercise specific failure modes. Their error rates cannot estimate general video accuracy.

## Reproduce

Run the [build and 48-encode instructions](BLEND-GRID.md#reproduce) at this revision. Keep the same shell variables.

```sh
python3 -B test_even_odd.py "$CLI" "$FF"
python3 -B test_blend_restart.py "$CLI" "$FF" blend-restart.json --check
```

[Restart test](test_blend_restart.py) · [Released pair lists](blend-restart.json) · [Even and odd test](test_even_odd.py)

The [rejected experiment](rejected-motion-pause.diff) is a text record outside the build. To reproduce the regression in a separate checkout, use a fresh directory and fresh output names.

```sh
set -e
git clone --branch v0.3.0-alpha.9-bridge.7 https://github.com/groovybits/framealign.git ../pause-core
git -C ../pause-core apply "$PWD/rejected-motion-pause.diff"
cargo test --manifest-path ../pause-core/Cargo.toml --locked --offline
cargo build --manifest-path ../pause-core/Cargo.toml --release --offline --locked
sh build-bridge.sh ../pause-core > build-pause.log
PAUSE_CLI=../pause-core/target/release/framealign
PAUSE_FF=$(sed -n 's/^Research executable: //p' build-pause.log)
test -x "$PAUSE_FF"
python3 -B test_blend_grid.py "$PAUSE_CLI" "$PAUSE_FF" pause-grid.json
python3 -B test_blend_restart.py "$PAUSE_CLI" "$PAUSE_FF" pause-restart.json
```
