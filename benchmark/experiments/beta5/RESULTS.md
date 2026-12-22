# Beta 5 research · Three timing anchors and nine picture regions

[FrameAlign](https://github.com/groovybits/framealign/tree/b261b170b2db47cb1d34d7b62c27ce4df12a5386) · [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/c01ac501faa3f85bde788491c482490a512263cd)

The native candidate recovered **580 of 808 proposals (71.78%)**. It kept all 8,304 previous evaluation pairs. That brings coverage to **8,884 of 18,354 (48.40%)**. 9,470 remain unanswered. No incorrect or extra pairs were emitted on the fixed replay.

The Rust CLI and the Rust-backed FFmpeg framealign filter must agree, including both input orders. Each eligible target counts once. Audio and transport controls are separate. These short clips informed development. These results describe familiar examples and cannot establish accuracy on new footage.

## Timing proposals from the Beta 4 maps

A proposal is an unfilled integer position between two accepted pairs with 2:1 or 1:2 spacing. The next interval on at least one side must have the same ratio. Compute these positions from the previous picture maps alone, before looking at truth or the new output. On these tests all 808 evaluation proposals happen to be correct. Timing alone cannot be trusted across an edit.

| Evaluation | Proposed | Recovered | Remaining |
|---|---:|---:|---:|
| rate | 530 | 398 | 132 |
| field | 278 | 182 | 96 |
| all | 808 | 580 | 228 |
| crew | 359 | 283 | 76 |
| foreman | 110 | 110 | 0 |
| landscape-quiet | 57 | 3 | 54 |
| news | 83 | 5 | 78 |
| portrait-active | 199 | 179 | 20 |

The first three rows give the two categories and their total. The remaining rows break the same proposals down by source. The [transport controls](TRANSPORT.md) use known edits.

## Release comparison

| Scope | Cases | Eligible | Beta 4 | Candidate | Coverage | Gained | Lost | Wrong | Extra | Empty before → after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 176 | 15,365 | 8,499 | 8,761 | 57.02% | 262 | 0 | 0 | 0 | 26 → 26 of 144 |
| Evaluation | 210 | 18,354 | 8,304 | 8,884 | 48.40% | 580 | 0 | 0 | 0 | 39 → 39 of 172 |
| Two low-motion sources in evaluation | 68 | 5,978 | 648 | 651 | 10.89% | 3 | 0 | 0 | 0 | 28 → 28 of 56 |

An empty comparison has eligible targets but no returned pairs. Wrong means an incorrect answer at an eligible position. Extra means an answer at a position with no unique target. Each lost coordinate fails verification, even if a different new match replaces it in the totals.

## Evaluation by issue

| Scope | Cases | Eligible | Beta 4 | Candidate | Coverage | Gained | Lost | Wrong | Extra | Empty before → after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Fields and deinterlacing | 78 | 5,460 | 1,997 | 2,179 | 39.91% | 182 | 0 | 0 | 0 | 16 → 16 of 52 |
| Frame rate and timing | 42 | 3,660 | 1,139 | 1,537 | 41.99% | 398 | 0 | 0 | 0 | 11 → 11 of 36 |
| Edits and gaps | 42 | 4,194 | 2,680 | 2,680 | 63.90% | 0 | 0 | 0 | 0 | 2 → 2 of 42 |
| Picture changes | 18 | 2,160 | 791 | 791 | 36.62% | 0 | 0 | 0 | 0 | 5 → 5 of 18 |
| Compression | 18 | 2,160 | 977 | 977 | 45.23% | 0 | 0 | 0 | 0 | 5 → 5 of 18 |
| Unchanged | 6 | 720 | 720 | 720 | 100.00% | 0 | 0 | 0 | 0 | 0 → 0 of 6 |
| Unrelated | 6 | 0 | 0 | 0 | — | 0 | 0 | 0 | 0 | — |

## Development by source

| Scope | Cases | Eligible | Beta 4 | Candidate | Coverage | Gained | Lost | Wrong | Extra | Empty before → after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| akiyo | 34 | 2,989 | 565 | 565 | 18.90% | 0 | 0 | 0 | 0 | 10 → 10 of 28 |
| bus | 34 | 2,989 | 2,511 | 2,656 | 88.86% | 145 | 0 | 0 | 0 | 2 → 2 of 28 |
| dv-pal | 6 | 420 | 201 | 201 | 47.86% | 0 | 0 | 0 | 0 | 0 → 0 of 4 |
| landscape-active | 34 | 2,989 | 1,891 | 1,928 | 64.50% | 37 | 0 | 0 | 0 | 4 → 4 of 28 |
| mobile | 34 | 2,989 | 1,549 | 1,612 | 53.93% | 63 | 0 | 0 | 0 | 5 → 5 of 28 |
| portrait-quiet | 34 | 2,989 | 1,782 | 1,799 | 60.19% | 17 | 0 | 0 | 0 | 5 → 5 of 28 |

## Evaluation by source

| Scope | Cases | Eligible | Beta 4 | Candidate | Coverage | Gained | Lost | Wrong | Extra | Empty before → after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| container | 34 | 2,989 | 160 | 160 | 5.35% | 0 | 0 | 0 | 0 | 20 → 20 of 28 |
| crew | 34 | 2,989 | 1,974 | 2,257 | 75.51% | 283 | 0 | 0 | 0 | 1 → 1 of 28 |
| field-football | 6 | 420 | 4 | 4 | 0.95% | 0 | 0 | 0 | 0 | 3 → 3 of 4 |
| foreman | 34 | 2,989 | 1,944 | 2,054 | 68.72% | 110 | 0 | 0 | 0 | 1 → 1 of 28 |
| landscape-quiet | 34 | 2,989 | 488 | 491 | 16.43% | 3 | 0 | 0 | 0 | 8 → 8 of 28 |
| news | 34 | 2,989 | 1,456 | 1,461 | 48.88% | 5 | 0 | 0 | 0 | 6 → 6 of 28 |
| portrait-active | 34 | 2,989 | 2,278 | 2,457 | 82.20% | 179 | 0 | 0 | 0 | 0 → 0 of 28 |

## Reproduce

The [ledger](audit-both.json) records every case digest, timing observations, changed traces relative to the [shared maps](../beta3/maps.jsonl), and exact zero-based changes relative to [Beta 4](../beta4/audit-both.json). The [fixed manifest](../beta3/release-scope.json) pins the inputs, timestamps and eligible pairs. The audit reconstructs the saved observations and checks the counts without opening any video. Use Python and NumPy as in [the benchmark](../../README.md#reproduce-a-case). Run from this directory.

```sh
python3 -IB anchors.py
python3 -IB test_anchors.py
```

For a video replay, follow [the cache instructions](../../RUNS.md) for the 13 non-reserve sources. Use the matching Rust CLI and patched FFmpeg executables named framealign and ffmpeg in BUILD. Set CACHE and choose a fresh OUT directory. Keep the same encoder settings and versions. A different decode or edit map invalidates the comparison.

```sh
mkdir -p "$OUT"
python3 -IB ../beta3/release_replay.py --build "$BUILD" --cache "$CACHE" --out "$OUT" --split development
python3 -IB ../beta3/release_replay.py --build "$BUILD" --cache "$CACHE" --out "$OUT" --split evaluation
python3 -IB anchors.py --run "$OUT"
```

The runner checks both FFmpeg outputs against the decoded pictures, as well as the indices, timestamps, distances, step sizes and gap hints. The audit compares the deterministic trace of every case with the saved result. CPU timings and executable hashes may differ on another build.
