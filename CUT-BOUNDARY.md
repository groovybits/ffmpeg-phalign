# Did one frame disappear?

December 20, 2026 · [Rust timing probe](cut_boundary.rs) · [Generated experiment](test_cut_boundary.py) · [200 measured maps](cut-boundary.jsonl) · [Totals](cut-totals.json)

A clip can be one frame shorter because three pictures disappeared and another picture played three times. A search that assumes a single cut can agree on the first missing picture and still get the length wrong.

In our generated Plotter example, output followed source 39 with 43, 44, 44, 44, 45. The first estimate reported just frame 40 missing. Comparing the next two output pictures to an alternative two steps ahead contradicted that estimate. The final probe withheld the answer. The [subsequent two-edit experiment](COMPOUND.md) recovered all three skips and the hold together in this example.

## Measure events separately from matching pictures

An event needs the correct side, first absent source index and entire run length. We count only absent runs inside the covered source interval. Copies and reordering alone have no unique deletion. Every comparison runs both ways and contributes once.

| Set | Clips | Known events | Direct | Initial extra right / wrong | Final extra right / wrong | Still open |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Existing scenes | 64 | 48 | 17 | 10 / 3 | 10 / 0 | 21 |
| New motion scenes | 32 | 24 | 7 | 2 / 2 | 2 / 0 | 15 |
| Rate changes | 24 | 840 | 79 | 0 / 13 | 0 / 0 | 761 |
| Multiple edits and controls | 56 | 56 | 4 | 3 / 4 | 2 / 0 | 50 |
| Shifted cuts and holds | 24 | 24 | 1 | 0 / 10 | 0 / 0 | 23 |
| All | 200 | 992 | 108 | 15 / 32 | 14 / 0 | 870 |

An adjacent pair of matches on the shorter side can identify a gap directly. The probe examines the other gaps using the same maps. The first check discarded 24 errors. The second discarded the remaining eight and **one correct proposal** in a reversed section. Combined with the direct observations the final result is 122 correct, zero wrong and 870 open. Only one of the 24 shifted cases had a direct answer. The probe supplied no additional answers on those or on the rate conversions. The low coverage matters.

The rate tests encode known selection schedules at 60000/1001 → 30000/1001 or 24000/1001 with actual Matroska timestamps. They account for most of the open events. Use the [clock and bit depth experiment](SAMPLE-RELATIONS.md) for independent FFmpeg fps conversions. The shifted cases vary the event position or size after the second check was designed and reuse scene families. They are a challenge set, not an estimate of generalization.

## How the diagnostic works

1. Start with adjacent anchors from the Rust matcher. Consider unequal spans of at most 32 intervals, including both endpoints. Compare every location for one contiguous deletion of the observed length difference. Costs update incrementally. Luma, combined chroma and change in luma must have the same unique minimum. Residuals are clipped at 12.
2. Compare each boundary neighbor with every proposed skipped picture on samples where the alternatives differ by at least three code values. Require at least eight such samples and a distance advantage of at least a quarter of the difference between alternatives. This lets a small moving region contribute even when the background dominates the picture.
3. Test shifts of one, two and three positions in both directions. Withhold the proposal if two consecutive interior pictures support the same alternative shift by that margin.

The probe reads at most 33 thumbnails per side for one decision. Both anchors must already exist. The Python test and the Rust-backed FFmpeg filter still process full clips. There is no live latency claim or new runtime dependency.

## Exact frame maps

| Set | Missed / eligible | Wrong / accepted |
| --- | ---: | ---: |
| Existing scenes | 1,345 / 4,864 | 51 / 3,570 |
| New motion scenes | 947 / 2,432 | 11 / 1,496 |
| Rate changes | 762 / 864 | 0 / 102 |
| Multiple edits and controls | 2,932 / 4,344 | 18 / 1,430 |
| Shifted cuts and holds | 695 / 1,808 | 0 / 1,113 |
| Total | 6,681 / 14,312 | 80 / 7,711 |

Only unique, unmodified source positions qualify. The Rust CLI and the FFmpeg filter agreed in both orders on indices, distances, step counts and timestamps. The 80 wrong accepted pairs remain in those existing outputs. The timing experiment added and lost zero exact pairs. It never sends a timing estimate into the quality filters. The next test should allow a deletion and a hold inside one interval, with separate controls for genuine single cuts.

## Reproduce

Check the stored evidence with Python 3.10 or later from this adapter revision.

```sh
set -eu
out=$(mktemp -d)
python3 -B verify_cut_boundary.py cut-boundary.jsonl > "$out/totals.json"
cmp cut-totals.json "$out/totals.json"
```

For the full run use a fresh checkout, [bridge build prerequisites](BRIDGE.md#reproduce-the-build), Rust 2021 with rustc 1.70 or newer for the probe, the toolchain required by the pinned core, Python 3.10+, NumPy, FFmpeg with libx264 and ffprobe. Our test used rustc 1.100.1, FFmpeg 9.0.1 and NumPy 2.5.2. Different encoders may change individual counts.

```sh
set -eu
out=$(mktemp -d)
git clone --branch v0.3.0-alpha.9-bridge.7 https://github.com/groovybits/framealign.git ../cut-core
git -C ../cut-core switch --detach 4d86476f08d5eec51bcb75e60a303fe0d1d35a11
cargo build --manifest-path ../cut-core/Cargo.toml --release --locked --offline
sh build-bridge.sh ../cut-core > "$out/build.log"
CLI=../cut-core/target/release/framealign
FF=$(sed -n 's/^Research executable: //p' "$out/build.log")
test -x "$FF"
rustc --edition 2021 --test cut_boundary.rs -o "$out/test"
"$out/test"
rustc --edition 2021 -O cut_boundary.rs -o "$out/boundary"
python3 -B test_cut_boundary.py "$CLI" "$FF" "$out/boundary" "$out/result.jsonl"
python3 -B verify_cut_boundary.py "$out/result.jsonl" > "$out/actual.json"
cmp cut-totals.json "$out/actual.json"
cmp cut-boundary.jsonl "$out/result.jsonl"
```

Each row stores the source IDs, altered positions, original timestamps in milliseconds, exact pairs and timing events. Each event is a triple of side (zero for source, one for output), zero-based first index and run length. The fields `raw`, `guarded` and `kept` correspond to steps one through three. [Check the scoring code](verify_cut_boundary.py).
