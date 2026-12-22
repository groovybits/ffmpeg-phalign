# Beta 6 · Same-clock recovery

[FrameAlign](https://github.com/groovybits/framealign/tree/26c4d359c6f228cec0539eafc472d73630e3e8db) · [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/2442306b5dff2970d1e633453662194e479d0568)

Rust and FFmpeg agreed on **10,675 of 18,354 evaluation pairs (58.16%)**. They retained all 8,884 Beta 5 pairs, recovered 1,791 and left 7,679 unanswered. The fixed replay found zero incorrect, extra or lost pairs. These are picture-only results on the pinned inputs. Browser previews use a different sampling path. The two reserve sources remain unopened.

The largest gains came from graphics, changes in brightness and contrast, and resizing. The new pass also found correspondences on some deinterlaced material and around interruptions. Rate-conversion coverage stayed unchanged. See the [method and separate controls](README.md).

## Release comparison

| Scope | Cases | Eligible | Beta 5 | Beta 6 | Coverage | Gained | Lost | Wrong | Extra | Empty before → after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 176 | 15,365 | 8,761 | 9,737 | 63.37% | 976 | 0 | 0 | 0 | 26 → 23 of 144 |
| Evaluation | 210 | 18,354 | 8,884 | 10,675 | 58.16% | 1,791 | 0 | 0 | 0 | 39 → 35 of 172 |
| Two low-motion sources in evaluation | 68 | 5,978 | 651 | 1,663 | 27.82% | 1,012 | 0 | 0 | 0 | 28 → 26 of 56 |

An empty comparison has eligible targets but no returned pairs. Wrong means an incorrect answer at an eligible position. Extra means an answer at a position with no unique target. Each lost coordinate fails verification, even if a different new match replaces it in the totals.

## Evaluation by issue

| Scope | Cases | Eligible | Beta 5 | Beta 6 | Coverage | Gained | Lost | Wrong | Extra | Empty before → after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Fields and deinterlacing | 78 | 5,460 | 2,179 | 2,601 | 47.64% | 422 | 0 | 0 | 0 | 16 → 16 of 52 |
| Frame rate and timing | 42 | 3,660 | 1,537 | 1,537 | 41.99% | 0 | 0 | 0 | 0 | 11 → 11 of 36 |
| Edits and gaps | 42 | 4,194 | 2,680 | 2,890 | 68.91% | 210 | 0 | 0 | 0 | 2 → 2 of 42 |
| Picture changes | 18 | 2,160 | 791 | 1,686 | 78.06% | 895 | 0 | 0 | 0 | 5 → 1 of 18 |
| Compression | 18 | 2,160 | 977 | 1,241 | 57.45% | 264 | 0 | 0 | 0 | 5 → 5 of 18 |
| Unchanged | 6 | 720 | 720 | 720 | 100.00% | 0 | 0 | 0 | 0 | 0 → 0 of 6 |
| Unrelated | 6 | 0 | 0 | 0 | — | 0 | 0 | 0 | 0 | — |

## Development by source

| Scope | Cases | Eligible | Beta 5 | Beta 6 | Coverage | Gained | Lost | Wrong | Extra | Empty before → after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| akiyo | 34 | 2,989 | 565 | 823 | 27.53% | 258 | 0 | 0 | 0 | 10 → 8 of 28 |
| bus | 34 | 2,989 | 2,656 | 2,666 | 89.19% | 10 | 0 | 0 | 0 | 2 → 2 of 28 |
| dv-pal | 6 | 420 | 201 | 201 | 47.86% | 0 | 0 | 0 | 0 | 0 → 0 of 4 |
| landscape-active | 34 | 2,989 | 1,928 | 2,152 | 72.00% | 224 | 0 | 0 | 0 | 4 → 4 of 28 |
| mobile | 34 | 2,989 | 1,612 | 1,987 | 66.48% | 375 | 0 | 0 | 0 | 5 → 4 of 28 |
| portrait-quiet | 34 | 2,989 | 1,799 | 1,908 | 63.83% | 109 | 0 | 0 | 0 | 5 → 5 of 28 |

## Evaluation by source

| Scope | Cases | Eligible | Beta 5 | Beta 6 | Coverage | Gained | Lost | Wrong | Extra | Empty before → after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| container | 34 | 2,989 | 160 | 207 | 6.93% | 47 | 0 | 0 | 0 | 20 → 19 of 28 |
| crew | 34 | 2,989 | 2,257 | 2,471 | 82.67% | 214 | 0 | 0 | 0 | 1 → 1 of 28 |
| field-football | 6 | 420 | 4 | 4 | 0.95% | 0 | 0 | 0 | 0 | 3 → 3 of 4 |
| foreman | 34 | 2,989 | 2,054 | 2,331 | 77.99% | 277 | 0 | 0 | 0 | 1 → 1 of 28 |
| landscape-quiet | 34 | 2,989 | 491 | 1,456 | 48.71% | 965 | 0 | 0 | 0 | 8 → 7 of 28 |
| news | 34 | 2,989 | 1,461 | 1,629 | 54.50% | 168 | 0 | 0 | 0 | 6 → 4 of 28 |
| portrait-active | 34 | 2,989 | 2,457 | 2,577 | 86.22% | 120 | 0 | 0 | 0 | 0 → 0 of 28 |

## Reproduce

The [ledger](audit-both.json) records every case digest, timing observations, changed traces relative to the [shared maps](../beta3/maps.jsonl), and exact zero-based changes relative to [Beta 5](../beta5/audit-both.json). The [fixed manifest](../beta3/release-scope.json) pins the inputs, timestamps and eligible pairs. The audit reconstructs the saved observations and checks the counts without opening any video. Use Python and NumPy as in [the benchmark](../../README.md#reproduce-a-case). Run from this directory.

```sh
python3 -IB picture.py
python3 -IB test_picture.py
```

For a video replay, follow [the cache instructions](../../RUNS.md) for the 13 non-reserve sources. Use the matching Rust CLI and patched FFmpeg executables named framealign and ffmpeg in BUILD. Set CACHE and choose a fresh OUT directory. Keep the same encoder settings and versions. A different decode or edit map invalidates the comparison.

```sh
mkdir -p "$OUT"
python3 -IB ../beta3/release_replay.py --build "$BUILD" --cache "$CACHE" --out "$OUT" --split development
python3 -IB ../beta3/release_replay.py --build "$BUILD" --cache "$CACHE" --out "$OUT" --split evaluation
python3 -IB picture.py --run "$OUT"
```

The runner checks both FFmpeg outputs against the decoded pictures, as well as the indices, timestamps, distances, step sizes and gap hints. The audit compares the deterministic trace of every case with the saved result. CPU timings and executable hashes may differ on another build.
