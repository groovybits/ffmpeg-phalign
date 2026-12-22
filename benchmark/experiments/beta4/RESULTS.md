# Beta 4 research · Native picture recovery

[FrameAlign](https://github.com/groovybits/framealign/tree/e87955ed70d0819f07a535cfd66a8c4d354370ef) · [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/620dba1e631a4a4fcead2bc9ae59ed32ce0c5963)

The candidate recovered **8,304 of 18,354 evaluation pairs (45.24%)**. It kept all 7,934 correct pairs from [Beta 3](../beta3/FIELDS.md), added 370 and accepted no incorrect pairs. Container and Landscape Quiet accounted for 5,611 misses in Beta 3. The candidate recovered 281 of them, leaving 5,330. The two sources overlap the issue categories below.

The 386 comparisons use picture evidence only. Both input orders must agree in the Rust CLI and the Rust-backed FFmpeg framealign filter. Count each target once. Separate audio controls are outside these percentages. The evaluation footage has been examined before. Results describe these short tests only.

## Release comparison

| Scope | Cases | Eligible | Beta 3 | Candidate | Coverage | Gained | Lost | Wrong | Extra | Empty before → after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 176 | 15,365 | 8,165 | 8,499 | 55.31% | 334 | 0 | 0 | 0 | 37 → 26 of 144 |
| Evaluation | 210 | 18,354 | 7,934 | 8,304 | 45.24% | 370 | 0 | 0 | 0 | 54 → 39 of 172 |
| Two low-motion sources in evaluation | 68 | 5,978 | 367 | 648 | 10.84% | 281 | 0 | 0 | 0 | 40 → 28 of 56 |

An empty comparison has eligible targets but no returned pairs. Wrong means an incorrect answer at an eligible position. Extra means an answer at a position with no unique target. Each lost coordinate fails verification, even if a different new match replaces it in the totals.

## Evaluation by issue

| Scope | Cases | Eligible | Beta 3 | Candidate | Coverage | Gained | Lost | Wrong | Extra | Empty before → after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Fields and deinterlacing | 78 | 5,460 | 1,843 | 1,997 | 36.58% | 154 | 0 | 0 | 0 | 21 → 16 of 52 |
| Frame rate and timing | 42 | 3,660 | 1,074 | 1,139 | 31.12% | 65 | 0 | 0 | 0 | 13 → 11 of 36 |
| Edits and gaps | 42 | 4,194 | 2,600 | 2,680 | 63.90% | 80 | 0 | 0 | 0 | 8 → 2 of 42 |
| Picture changes | 18 | 2,160 | 720 | 791 | 36.62% | 71 | 0 | 0 | 0 | 7 → 5 of 18 |
| Compression | 18 | 2,160 | 977 | 977 | 45.23% | 0 | 0 | 0 | 0 | 5 → 5 of 18 |
| Unchanged | 6 | 720 | 720 | 720 | 100.00% | 0 | 0 | 0 | 0 | 0 → 0 of 6 |
| Unrelated | 6 | 0 | 0 | 0 | — | 0 | 0 | 0 | 0 | — |

## Development by source

| Scope | Cases | Eligible | Beta 3 | Candidate | Coverage | Gained | Lost | Wrong | Extra | Empty before → after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| akiyo | 34 | 2,989 | 552 | 565 | 18.90% | 13 | 0 | 0 | 0 | 11 → 10 of 28 |
| bus | 34 | 2,989 | 2,395 | 2,511 | 84.01% | 116 | 0 | 0 | 0 | 4 → 2 of 28 |
| dv-pal | 6 | 420 | 164 | 201 | 47.86% | 37 | 0 | 0 | 0 | 1 → 0 of 4 |
| landscape-active | 34 | 2,989 | 1,855 | 1,891 | 63.27% | 36 | 0 | 0 | 0 | 5 → 4 of 28 |
| mobile | 34 | 2,989 | 1,492 | 1,549 | 51.82% | 57 | 0 | 0 | 0 | 8 → 5 of 28 |
| portrait-quiet | 34 | 2,989 | 1,707 | 1,782 | 59.62% | 75 | 0 | 0 | 0 | 8 → 5 of 28 |

## Evaluation by source

| Scope | Cases | Eligible | Beta 3 | Candidate | Coverage | Gained | Lost | Wrong | Extra | Empty before → after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| container | 34 | 2,989 | 123 | 160 | 5.35% | 37 | 0 | 0 | 0 | 26 → 20 of 28 |
| crew | 34 | 2,989 | 1,974 | 1,974 | 66.04% | 0 | 0 | 0 | 0 | 1 → 1 of 28 |
| field-football | 6 | 420 | 4 | 4 | 0.95% | 0 | 0 | 0 | 0 | 3 → 3 of 4 |
| foreman | 34 | 2,989 | 1,944 | 1,944 | 65.04% | 0 | 0 | 0 | 0 | 1 → 1 of 28 |
| landscape-quiet | 34 | 2,989 | 244 | 488 | 16.33% | 244 | 0 | 0 | 0 | 14 → 8 of 28 |
| news | 34 | 2,989 | 1,367 | 1,456 | 48.71% | 89 | 0 | 0 | 0 | 9 → 6 of 28 |
| portrait-active | 34 | 2,989 | 2,278 | 2,278 | 76.21% | 0 | 0 | 0 | 0 | 0 → 0 of 28 |

## Reproduce

The [ledger](audit-both.json) records every case digest, timing observations, changed traces relative to the [shared maps](../beta3/maps.jsonl), and exact zero-based changes relative to [Beta 3](../beta3/fields2.json). The [fixed manifest](../beta3/release-scope.json) pins the inputs, timestamps and eligible pairs. The audit reconstructs the saved observations and checks the counts without opening any video. Use Python and NumPy as in [the benchmark](../../README.md#reproduce-a-case). Run from this directory.

```sh
python3 -IB recovery.py
python3 -IB test_recovery.py
```

For a video replay, follow [the cache instructions](../../RUNS.md) for the 13 non-reserve sources. Use the matching Rust CLI and patched FFmpeg executables named framealign and ffmpeg in BUILD. Set CACHE and choose a fresh OUT directory. Keep the same encoder settings and versions. A different decode or edit map invalidates the comparison.

```sh
mkdir -p "$OUT"
python3 -IB ../beta3/release_replay.py --build "$BUILD" --cache "$CACHE" --out "$OUT" --split development
python3 -IB ../beta3/release_replay.py --build "$BUILD" --cache "$CACHE" --out "$OUT" --split evaluation
python3 -IB recovery.py --run "$OUT"
```

The runner checks both FFmpeg outputs against the decoded pictures, as well as the indices, timestamps, distances, step sizes and gap hints. The audit compares the deterministic trace of every case with the saved result. CPU timings and executable hashes may differ on another build.
