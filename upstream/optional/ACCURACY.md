# Recovery and repeated scenes

**Decision.** Keep recovery and replay detection optional. The filter cannot tell whether its caller supplied complete files. The ordinary one-to-one prototype and its registration patch are unchanged. The experiment adds three switches only when explicitly prepared with `--with-recovery`. All three default to off.

- `relock=1` looks for distant corresponding sequences.
- `file_recovery=1` uses the caller's declaration that both sequences are complete. Do not combine it with relock.
- `guard_replays=1` withholds suspected repeated runs. Use it on its own or with one recovery mode. The mode and replay tags identify requested checks. They cannot establish why any individual pair was selected.

All modes need both inputs at EOF and retain the existing frame and pixel limits. These are bounded tests of correspondence. A score on the returned pairs alone excludes gaps and can hide missing content.

## Reproduce

Use FFmpeg `5545e6cd2054927c0e8d2c91860907c42902fac8`, FrameAlign `cd10b603706536cca8f2e6e011bab8a9878f3ba1` and the [library staging steps](../README.md#reproduce-locally). Keep a second installed prefix for the preceding core `270c98f09296b5ddedf60e5a98b92bb1d1852daa`. Use a clean checkout for FFmpeg. This command replaces the ordinary preparation step.

```sh
sh "$here/prepare.sh" "$src" --with-recovery
```

Use the [sanitizer configuration and CLI build](../VALIDATION.md#ffmpeg-and-c-instrumentation). The first two scripts also require the combined filter on PATH. The third compares the same flag combination using two installations. Substitute the appropriate shared library suffix for the platform.

```sh
core_cli="$core/target/release/framealign"
library="$work/core/lib/libframealign.dylib"
python3 -B "$here/optional/check_recovery.py" ./ffmpeg ffmpeg-phalign "$core_cli" "$library"
python3 -B "$here/optional/accuracy.py" --guard ./ffmpeg ffmpeg-phalign "$core_cli" "$library" > accuracy.csv
python3 -B "$here/optional/replays.py" "$previous/lib/libframealign.dylib" "$library" > replays.csv
```

The [queue check](../queue.c) uses the [same compiler flags and archives](../VALIDATION.md#ffmpeg-and-c-instrumentation) as the independent consumer on macOS arm64. Run it as a separate process because it temporarily lowers libavutil's per-allocation limit.

```sh
clang -std=c11 $flags -I. -I"$src" "$here/queue.c" $libs \
    "$work/archive/lib/libframealign.a" $system -o queue
./queue
```

It queues all 48 pictures from one input while the other stalls, expects EAGAIN until both inputs close, then drains each output separately. It also releases a graph while waiting and forces ENOMEM before the first 6 MiB feature allocation. Every test checks that the queued source buffers have no remaining graph references after teardown. Both input orders passed under Apple Clang ASan and UBSan. This covers one allocation failure and cancellation during collection. The external Rust library was built normally.

## How the counts work

[accuracy.py](accuracy.py) assigns picture identities before encoding, with 25 generated cases in both directions. The reference uses FFV1. The candidate uses FFV1 or H.264 at CRF 22. The cases include long and opposing edits, a three-picture tail, holds, replays, loops, hard cuts, disjoint material, interleaved samples, five rate conversions, a rate change with an insert, and variable timestamps with a two-second jump and a drop.

A correct pair requires exactly one occurrence of the identity per side. A wrong pair joins different identities. An ambiguous pair joins the same identity when either side has several occurrences. Ambiguous rows contribute neither hits nor errors against the unique denominator. The CSV reports them separately. Divide returned rows by each input count for raw coverage, which includes ambiguous and wrong rows. Neither index nor exact equality of decoded microsecond timestamps models general FFmpeg framesync behavior.

For ordinary, relock and file recovery, compare ordered index and distance triples from the CLI, installed C API, combined filter and optional prototype. The guarded file profile compares the updated CLI, C API and optional prototype only. The installed combined executable predates the replay change. Both prototype outputs must carry identical fields, correct source clocks, counts, strictly increasing indexes and requested mode flags.

## Local results

Apple Silicon, FFmpeg 9.0.1 fixture generator, FFmpeg master prototype built with Clang ASan and UBSan. Each row uses the same 3,586 unique correspondences across 50 ordered inputs. The 150 unguarded maps agreed across all four clients. The 50 guarded maps agreed across the three updated clients. No source timestamp mismatch was observed. All 403 tests enabled in this sanitizer build without an external FATE sample directory passed, including the two filter tests. A separate normal FFmpeg build with autodetection, the original ABI package and the minimal filter passed the two filter tests and generated integration checks.

| Pairing | Correct | Missed | Wrong | Ambiguous |
| --- | ---: | ---: | ---: | ---: |
| Equal index | 1,186 | 2,400 | 3,762 | 234 |
| Equal source time | 1,340 | 2,246 | 2,872 | 334 |
| Ordinary | 2,170 | 1,416 | 0 | 128 |
| Relock | 3,460 | 126 | 0 | 128 |
| File recovery | 3,586 | 0 | 0 | 128 |
| File recovery with replay check | 3,586 | 0 | 0 | 0 |

Relock missed a three-picture tail and 60 matches after an insert at a different rate, in each direction. A partial replay of 32 pictures in both the lossless and H.264 candidates accounted for all 128 ambiguous matches across both orders. The new replay check uses the preceding equal non-flat hash to nominate a distant span. It still requires six consecutive pictures with matching color, detail and motion. It cannot establish uniqueness.

[replays.py](replays.py) separately tested eight other edits with FFV1 and H.264 in both directions using the installed C ABI. Both revisions used file recovery and replay screening. Both found all 2,776 unique pairs with no wrong identities. Ambiguous selections fell from 400 to 20. All 20 remaining selections came from a five-picture replay, shorter than the required run. The fixture at lag 96 exercised the local search, and the one at 97 exercised the extension. These synthetic results do not establish general accuracy. Review repeated content and report gaps before using the selected pairs for scoring.
