# Local follow-up experiment for long gaps

**Follow-up.** The [expanded study](ACCURACY.md) found additional misses for relock and ambiguous replay pairs in both modes. It documents the opt-in build and replay check. Results below refer to the first, smaller experiment.

**Recommendation from the initial study.** Ask whether reviewers would want a separate, default-off `relock` option after reviewing the bounded filter. It recovered the distant runs here without requiring the caller to declare completed inputs. Keep `file_recovery` available for comparison in this experiment. It had the same result on this set, and a filter cannot establish that its caller supplied complete files. Neither option solves the batch memory or EOF requirement. More tests on ambiguous content are needed before recommending either as a default.

## Scope

[recovery.patch](recovery.patch) is a separate change to the prepared FFmpeg C source. The ordinary preparation command leaves this patch out. The later `--with-recovery` switch also applies the replay option. The [minimal proposal](../vf_framealign.c), its tests and the matching library are unchanged.

- Both Boolean options default to false. The filter rejects enabling both, in either option order, at initialization.
- `relock=1` selects `FRAMEALIGN_RELOCK`. `file_recovery=1` declares both inputs complete and selects `FRAMEALIGN_FILE_RECOVERY`. The user is responsible for this declaration. Both paths operate on the retained inputs only after both reach EOF.
- The existing batch call keeps capacity at the smaller count. The filter still validates both indexes for bounds and strict increase before dispatch. Neither option enables repeated indexes or rate mapping.
- When enabled, each output carries `lavfi.framealign.recovery_mode` with the selected option name. This identifies the requested mode. It cannot say which individual pairs were recovered. Ordinary mode adds no new field.

## Observed results

[check_recovery.py](check_recovery.py) exercised seven generated cases in both directions and three modes, for 42 checks. It checked the complete ordered triples against the CLI, the combined filter and the installed C library, as well as metadata on both prototype outputs. The control with both options explicitly off also matched the omitted options. The graph rejected both conflicting option orders.

| Generated long gaps, both directions | Expected | Correct | Missed | Wrong |
| --- | ---: | ---: | ---: | ---: |
| Ordinary | 960 | 240 | 720 | 0 |
| Relock | 960 | 960 | 0 | 0 |
| File recovery | 960 | 960 | 0 | 0 |

These are the 144- and 1,200-picture inserts, an H.264 variant of the latter, and a 600-picture lead-in from the [original controls](../RECOVERY.md). Each option recovered 720 additional correspondences. The unrelated pair stayed empty in both directions. The 60000/1001 to 30000/1001 drop and 24 to 30 repeat controls yielded 264 of 264 unique correspondences across both directions in every mode. No reused indexes or wrong pairs appeared. The controls do not establish general accuracy or comparative performance.

The separate FFmpeg build used Apple Clang ASan and UBSan on macOS arm64, with the ordinary external Rust archive. No sanitizer diagnostics occurred. The original 32 default-mode parity runs reproduced the original counts and ordered maps. The two filter FATE tests, generated integration checks and the independent consumer's early teardown and asymmetric drain checks also passed. The minimal prototype and the Rust core retain their own previously recorded results.

## Reproduction

Use a fresh checkout at FFmpeg `5545e6cd2054927c0e8d2c91860907c42902fac8` and the core at `270c98f09296b5ddedf60e5a98b92bb1d1852daa`. Use the [existing staging steps](../README.md#reproduce-locally) to install both the shared package and the archive-only prefix. Set `here` to the absolute upstream directory and `src` to the fresh checkout. Run the following in a new build directory.

```sh
sh "$here/prepare.sh" "$src"
git -C "$src" apply --check "$here/optional/recovery.patch"
git -C "$src" apply "$here/optional/recovery.patch"
export PKG_CONFIG_PATH="$work/archive/lib/pkgconfig"
export ASAN_OPTIONS=halt_on_error=1:abort_on_error=1
export UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1
sh "$here/configure-minimal.sh" "$src" --enable-static --disable-shared \
    --pkg-config-flags=--static --toolchain=clang-asan-ubsan --disable-asm \
    --extra-cflags=-fno-omit-frame-pointer --enable-decoder=ffv1,h264 \
    --enable-parser=h264 --enable-demuxer=matroska
make -j4 ffmpeg
make -j4 fate-filter-framealign-drop fate-filter-framealign-flat
python3 -B "$here/check.py" ./ffmpeg
python3 -B "$here/parity.py" ./ffmpeg ffmpeg-phalign "$core/target/release/framealign"
python3 -B "$here/optional/check_recovery.py" ./ffmpeg ffmpeg-phalign \
    "$core/target/release/framealign" "$work/core/lib/libframealign.dylib"
```

Use the CLI build and direct consumer commands from the [sanitizer checks](../VALIDATION.md), and the appropriate shared library suffix on other platforms. The fixture generator needs NumPy and FFmpeg with FFV1 and libx264.
