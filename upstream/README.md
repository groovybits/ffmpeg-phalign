# Optional FrameAlign filter for FFmpeg

This local prototype targets [FFmpeg 5545e6c](https://github.com/FFmpeg/FFmpeg/commit/5545e6cd2054927c0e8d2c91860907c42902fac8) and [FrameAlign 270c98f](https://github.com/groovybits/framealign) with C ABI 1.0. The [review checklist](REVIEW.md) records the measured limits and remaining work. See the [sanitizer and parity results](VALIDATION.md) for missed matches and coverage. This work has not been submitted upstream. The [combined build](../build-bridge.sh) remains separate.

The [C filter](vf_framealign.c) takes reference and candidate inputs. It uses the ordinary one-to-one library profile and returns the corresponding decoded pictures on two outputs. Either output can finish first. A caller can score those pictures independently. Scores say nothing about omitted frames, so inspect coverage too. No audio, recovery options, alternate matchers, CLI calls or Rust sources are added to FFmpeg.

The separate [recovery experiment](optional/ACCURACY.md) requires an explicit build option. Its broader trials found ambiguous replay pairs even when the selected pictures had the same content. Keep the first proposal small and decide the recovery interface after review.

## Reproduce locally

Use dedicated source trees at the two revisions above. Start in this repository with an unused working directory and absolute source paths without whitespace. The standalone library uses Rust. Once installed, the FFmpeg build needs a C toolchain, Make and pkg-config. The supplemental checks use Python 3.10 or newer. The scripts do not fetch sources.

```sh
here="$PWD/upstream"
core=/path/to/framealign
src=/path/to/FFmpeg
work=$(mktemp -d)
make -C "$core/c-api" check
make -C "$core/c-api" install PREFIX="$work/core"
export PKG_CONFIG_PATH="$work/core/lib/pkgconfig${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}"
pkg-config --modversion libframealign
sh "$here/prepare.sh" "$src"
mkdir "$work/shared"
cd "$work/shared"
sh "$here/configure-minimal.sh" "$src" --disable-static --enable-shared \
    --prefix="$work/ff" --extra-ldflags="-Wl,-rpath,$work/core/lib"
make -j4 install
"$work/ff/bin/ffmpeg" -hide_banner -filters | grep framealign
python3 "$here/check.py" "$work/ff/bin/ffmpeg"
export PKG_CONFIG_PATH="$work/ff/lib/pkgconfig:$PKG_CONFIG_PATH"
cc -std=c11 "$here/consumer.c" $(pkg-config --cflags --libs libavfilter libavutil) \
    -Wl,-rpath,"$work/ff/lib" -o consumer
./consumer
```

The [patch](registration.patch) registers the filter, declares its dependencies, adds the manual and Changelog entry, and supplies two FATE tests. The configure check requires `libframealign >= 1.0.0`, its installed header, the ABI version symbol and the batch function. The filter checks the runtime ABI major. Normal FFmpeg dependency wiring links the matcher to libavfilter. The rpath above locates a non-system shared library at runtime.

For a static test, stage the same package with only its archive available to the linker. This forces static resolution even if the linker prefers shared objects. The following commands continue in the same shell.

```sh
mkdir -p "$work/archive/lib/pkgconfig" "$work/static"
cp -R "$work/core/include" "$work/archive/"
cp "$work/core/lib/libframealign.a" "$work/archive/lib/"
sed "s|$work/core|$work/archive|g" "$work/core/lib/pkgconfig/libframealign.pc" \
    > "$work/archive/lib/pkgconfig/libframealign.pc"
export PKG_CONFIG_PATH="$work/archive/lib/pkgconfig"
cd "$work/static"
sh "$here/configure-minimal.sh" "$src" --enable-static --disable-shared \
    --pkg-config-flags=--static
make -j4 ffmpeg
make -j4 fate-filter-framealign-drop fate-filter-framealign-flat
make -j4 fate
python3 "$here/check.py" ./ffmpeg
python3 "$here/measure.py" ./ffmpeg
```

The minimal configuration includes the PCM encoder required by FFmpeg's FATE frame-CRC helper. It supports the generated tests, with a limited set of formats. For ordinary media files configure the prepared source with `--enable-libframealign` and your required codecs. To disable the feature use `--disable-libframealign` or omit the enable switch in a fresh build directory.

## Inspect the map

```sh
./ffmpeg -v error -filter_complex \
  "testsrc2=s=128x96:r=4:d=3,split[a][b];[b]select='not(eq(n,5))',setpts=N[c];[a][c]framealign[x][y];[x]metadata=print:file=-[out]" \
  -map '[out]' -map '[y]' -f null -
```

Both branches carry `lavfi.framealign.*` metadata. Output row 5 pairs reference 6 with candidate 5. Their presentation times are 1.5 and 1.25 seconds. Both outputs use PTS 5 on the analysis timeline. The map covers 11/12 reference pictures and 11/11 candidates. The total number of planned pairs remains 11 even if a downstream consumer stops early.

The filter accepts fixed-size 8-bit planar YUV 4:2:0. Unspecified range is treated as limited. Full range is rejected. FFmpeg may negotiate conversions before the filter. Use `-noauto_conversion_filters` where implicit conversion is unacceptable. The dense timeline follows the reference rate with a 25 fps fallback and is unsuitable for reconstructing wall-clock gaps. Source PTS, durations, time bases and microseconds are included for that reason. A zero distance alone cannot establish equality.

The namespaced metadata in this prototype is independent of the combined build's existing log and metadata contract. Do not substitute this binary for a combined build in a client expecting those reports or options.
