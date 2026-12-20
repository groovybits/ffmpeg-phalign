# Recovering a sequence after a gap

These [generated comparisons](sequence-summary.json) measure the same Rust matcher in two programs. The [shared code](https://github.com/groovybits/framealign/blob/4d86476f08d5eec51bcb75e60a303fe0d1d35a11/FFMPEG.md#sequence-recovery) uses four consecutive reciprocal choices to steer a distant search. A separate check extends a confirmed offset only when at least two adjacent pictures pass independently.

## What changed

Each row covers 48 comparisons with 3,068 unique pair opportunities. Both input orders were checked, then the forward pairs counted once. The baseline is bridge.6. All new pairs in these runs were correct. No correct pair was lost. The wrong pairs and accepted copies in the last columns were present in both builds.

| Candidate | Before | After | Added | Wrong | Copies |
| --- | ---: | ---: | ---: | ---: | ---: |
| H.264 | 1,712 | 1,759 | +47 | 122 | 36 |
| HEVC | 2,043 | 2,067 | +24 | 128 | 42 |
| VP9 | 2,428 | 2,549 | +121 | 127 | 48 |
| AV1 | 2,461 | 2,530 | +69 | 126 | 48 |
| **All** | **8,644** | **8,905** | **+261** | **503** | **174** |

The 600-frame lead followed by a 30-frame interruption supplied 119 of the 261 gains. At H.264 CRF 38, the bindery comparison went from zero to 17 correct pairs out of 80. Several interrupted sequences still have little or no support. Across this suite, 499 of 503 wrong matches involved a blended picture. The same test patterns recur across encodes. Equal CRF values do not imply equal quality across codecs. These counts do not estimate precision for an arbitrary program.

## Why a clear winner can still be a copy

In the reedbed scene a second copy of pictures 38 through 43 appears at positions 44 through 49, with a one-code luma perturbation before encoding. The first version of this change accepted 42 → 48 and 43 → 49 after HEVC and VP9 compression. There was a large enough error difference to win the ordinary comparison. Each picture still had two possible occurrences.

The extension now checks for a separated alternative inside its local search. If that alternative is within the error ceiling and fits at least as well as both immediate neighbors of the winner, the pair is withheld. This removes both new copies in both tests. It can also suppress a good match when motion reverses. The search remains local, so a later replay outside it can still be a problem.

## Reproduce the checks

Use an FFmpeg on PATH with FFV1, libx264, libx265, libvpx-vp9 and libsvtav1 to encode the [procedural scenes](sequence_scenes.py). Use Python 3.10 or later, NumPy, Rust, and the [bridge build tools](BRIDGE.md#reproduce-the-build). Run from this checkout. Install libdav1d and pkg-config for AV1 decoding in the isolated filter build. For H.264 alone use the standard bridge build and run only the h264 test.

```sh
git clone --branch research/ffmpeg-bridge https://github.com/groovybits/framealign.git ../sequence-core
git -C ../sequence-core switch --detach 4d86476f08d5eec51bcb75e60a303fe0d1d35a11
git -C ../sequence-core worktree add --detach ../sequence-old ad7ccc64f85477c69cb983ea6348d89f459e7707
cargo build --manifest-path ../sequence-old/Cargo.toml --locked --offline --release --target-dir ../sequence-old/target
cargo build --manifest-path ../sequence-core/Cargo.toml --locked --offline --release --target-dir ../sequence-core/target
sh build-bridge.sh ../sequence-core --enable-parser=hevc,vp9,av1 --enable-decoder=hevc,vp9,libdav1d --enable-libdav1d
```

Set `FF` to the printed research executable. The [test runner](test_sequence.py) writes a new JSON file per codec and requires fresh output paths.

```sh
OLD=../sequence-old/target/release/framealign
CLI=../sequence-core/target/release/framealign
for codec in h264 hevc vp9 av1
do
    python3 -B test_sequence.py "$OLD" "$CLI" "$FF" "$codec.json" --codec "$codec" --check || exit 1
done
```

Each 80-frame pattern is tested at CRF 24 and 38 with 12 arrangements. They include holds, a perturbed replay, edits in both orders, 5% and 15% blends, even versus odd sampling, disjoint interiors and a long interruption. Source labels are set before encoding. Nonunique occurrences are reported separately from wrong identities and never credited as unique matches. The check fails on any new wrong pair, any newly accepted copy or any lost correct pair. It compares the new CLI with the filter on counts, frame IDs, distances, source timestamps and cadence steps in both directions.

## Live constraints

The filter still waits for both inputs to end. The four-picture hint is a minimum run length. It does not establish a four-frame delay. Reciprocal choices, later duplicates and decisions from earlier passes can still change an apparent match. A streaming version should keep a provisional map, retain only a bounded queue of original pictures and emit a gap if a decision is still uncertain at its deadline. Keep that output separate from batch measurements.

### A late replay changes all 80 earlier decisions

Run the [late replay check](test_late_replay.py) with the paired build. It uses FFV1 on both sides.

```sh
python3 -B test_late_replay.py "$CLI" "$FF"
```

Both inputs begin with the same 80 pictures. They then diverge for 80 pictures. At position 160 the candidate replays the entire opening, while the reference continues with unrelated material. Both programs gave the same result in both input orders.

| Available pictures per input | Accepted pairs |
| ---: | ---: |
| 80 | 80 |
| 144 | 80 |
| 240 | 0 |

At 144 pictures, even the last match has 64 pictures of future context. The full replay makes every occurrence nonunique under the batch rule. A fixed delay alone cannot guarantee that a source identity will never reappear. A live mode needs to distinguish a match unique within the retained history from one proven unique across a completed file.
