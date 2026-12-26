# Local sanitizer and parity checks

Run from the [prepared checkout](README.md#reproduce-locally) using the same shell variables and archive-only prefix. The additional fixture generator needs NumPy and a normal FFmpeg with FFV1 and libx264 on PATH. Supply the combined `ffmpeg-phalign` executable separately. The prototype never invokes either program.

## FFmpeg and C instrumentation

```sh
export PKG_CONFIG_PATH="$work/archive/lib/pkgconfig"
export ASAN_OPTIONS=halt_on_error=1:abort_on_error=1
export UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1
mkdir "$work/sanitize"
cd "$work/sanitize"
sh "$here/configure-minimal.sh" "$src" --enable-static --disable-shared \
    --pkg-config-flags=--static --toolchain=clang-asan-ubsan --disable-asm \
    --extra-cflags=-fno-omit-frame-pointer --enable-decoder=ffv1,h264 \
    --enable-parser=h264 --enable-demuxer=matroska
make -j4 ffmpeg
make -j4 fate-filter-framealign-drop fate-filter-framealign-flat
python3 -B "$here/check.py" ./ffmpeg
python3 -B "$here/measure.py" ./ffmpeg
cargo build --manifest-path "$core/Cargo.toml" --release --bin framealign --locked --offline
python3 -B "$here/parity.py" ./ffmpeg ffmpeg-phalign "$core/target/release/framealign"
```

On macOS arm64, the following commands also link the direct client with the instrumented FFmpeg archives. The mismatch test supplies a deliberate ABI 2 stub instead of linking the real library.

```sh
libs="libavfilter/libavfilter.a libswscale/libswscale.a libavformat/libavformat.a"
libs="$libs libavcodec/libavcodec.a libswresample/libswresample.a libavutil/libavutil.a"
system="-lm -framework CoreFoundation -framework CoreVideo -framework CoreMedia -pthread"
flags="-fsanitize=address,undefined -fno-omit-frame-pointer"
clang -std=c11 $flags -I. -I"$src" "$here/consumer.c" $libs \
    "$work/archive/lib/libframealign.a" $system -o consumer
./consumer
clang -std=c11 $flags -I. -I"$src" -I"$work/archive/include" \
    "$here/mismatch.c" $libs $system -o mismatch
./mismatch
clang -std=c11 $flags "$core/c-api/test.c" \
    $(pkg-config --static --cflags --libs libframealign) -o test-c
./test-c
clang -std=c99 $flags "$core/c-api/drop.c" \
    $(pkg-config --static --cflags --libs libframealign) -o drop-c
./drop-c > c-map
diff -u "$core/target/c-api/rust-map" c-map
```

For the negative configure test, create an isolated copy of the archive-only prefix, update its pkg-config paths, and replace its archive with a fresh archive containing only `mismatch.c` compiled with `-DOMIT_BATCH`. The package still advertises version 1.0.0 and supplies the header. Configure must fail at the missing `framealign_batch_v1` link check. Keep this fixture out of normal build directories.

## Rust instrumentation

Rust and Apple Clang provide incompatible AddressSanitizer runtimes on this machine. The FFmpeg and C checks instrument C with Clang and link the ordinary Rust archive. A second run instruments the matching core with Rust's AddressSanitizer and links plain C clients against that runtime. The standard library was prebuilt. These tests do not establish leak freedom or exercise forced allocator failures.

The local diagnostic build used the Rust 1.100.1 compiler's unstable sanitizer flag with a per-command opt-in limited to the framealign crate. A nightly compiler with sanitizer support can use the same flags without the opt-in. No release build settings are changed.

```sh
rt=$(rustc --print target-libdir)
rustflags="--crate-name framealign --edition=2021 -O -C debuginfo=1 -C force-frame-pointers=yes"
RUSTC_BOOTSTRAP=framealign rustc $rustflags -Z sanitizer=address --test \
    "$core/bridge.rs" -o rust-test
./rust-test --test-threads 2
RUSTC_BOOTSTRAP=framealign rustc $rustflags -Z sanitizer=address -Z external-clangrt=yes \
    --crate-type=staticlib "$core/bridge.rs" -o libframealign-instrumented.a
for sample in test drop; do
    clang -std=c11 -I"$work/archive/include" "$core/c-api/$sample.c" \
        -L"$rt" -lrustc-stable_rt.asan -Wl,-rpath,"$rt" \
        libframealign-instrumented.a -o "$sample-rust"
done
./test-rust
./drop-rust > rust-asan-map
diff -u "$core/target/c-api/rust-map" rust-asan-map
```

## Results

The independent client passed both asymmetric delivery and graph destruction with an outstanding returned frame. The ABI 2 stub failed at filter initialization as expected. The missing-symbol package failed the configure link check. The two new FATE cases, generated filter checks and all eight resolution boundary runs passed under Clang ASan and UBSan. All 287 library tests passed under Rust ASan. Both C ABI runs passed and reproduced the 11 expected triples in the standalone drop test. No sanitizer reported an error in these runs.

[parity.py](parity.py) compared exact ordered triples from the matching CLI built from the pinned core, the 9.0.1 combined executable labelled FrameAlign 1.0.0, and the instrumented FFmpeg master prototype. All three used the ordinary profile without distant recovery or index reuse. FFmpeg 9.0.1 generated 160×96 FFV1 files, with a lossy H.264 candidate in one case. The combined executable SHA-256 was `253c390077d0a17a274a75716120127b445d43840cc22696051bce1a3b7fbfc2`.

Each row below ran in **both input orders**. Counts are per direction. An expected pair requires a generated identity that occurs exactly once on each side. The matcher must abstain from identities repeated on either side in this check.

| Case | Unique expected | Returned | Missed |
| --- | ---: | ---: | ---: |
| Identity | 120 | 120 | 0 |
| Trim first 15 | 105 | 105 | 0 |
| Insert 24 | 120 | 120 | 0 |
| Insert 144 | 120 | 40 | 80 |
| Insert 1200 | 120 | 40 | 80 |
| Insert 1200 with H.264 | 120 | 40 | 80 |
| 600-frame lead-in | 120 | 0 | 120 |
| 60000/1001 and 30000/1001 | 60 | 60 | 0 |
| 60 and 24 | 48 | 48 | 0 |
| 24 and 30 | 72 | 72 | 0 |
| 24000/1001 and 30000/1001 | 72 | 72 | 0 |
| 24 and 25 | 115 | 115 | 0 |
| 50 and 25 | 60 | 60 | 0 |
| Cadence change midway | 90 | 90 | 0 |
| Even and odd frames | 0 | 0 | 0 |
| Unrelated sequences | 0 | 0 | 0 |

All 32 maps agreed, including all 1,964 returned triples. Across both directions 720 of 2,684 unique correspondences were missed. Every miss was associated with a long insertion or lead-in. No wrong or ambiguous matches were observed in this set. These synthetic fixtures do not establish general accuracy. The three clients share a matcher, so agreement alone cannot detect shared errors.
