#!/bin/sh
# Research build for a separate, bounded Rust-backed filter. No install step.
set -eu
if [ "$#" -lt 1 ]; then echo "Usage: sh build-bridge.sh FRAMEALIGN_SOURCE [configure options]" >&2; exit 2; fi
core=$(CDPATH='' cd "$1" && pwd)
shift
here=$(CDPATH='' cd "$(dirname "$0")" && pwd)
build=$(mktemp -d "$here/build.XXXXXXXX")
archive=${FFMPEG_ARCHIVE:-"$build/ffmpeg-9.0.1.tar.xz"}
if [ -z "${FFMPEG_ARCHIVE:-}" ]; then
    echo 'Downloading FFmpeg 9.0.1 source' >&2
    curl -fLSs --proto '=https' --connect-timeout 15 --max-time 180 \
        --speed-limit 1024 --speed-time 30 --retry 2 --retry-max-time 240 \
        https://ffmpeg.org/releases/ffmpeg-9.0.1.tar.xz -o "$archive"
fi
if command -v shasum >/dev/null; then
    actual=$(shasum -a 256 < "$archive")
else
    actual=$(sha256sum < "$archive")
fi
test "${actual%% *}" = cf38e0e28c7e5605942c4a77755349b0145804a397af37eb1fb4c77cb237f635 || { echo 'FFmpeg source checksum mismatch' >&2; exit 1; }
echo 'Verified FFmpeg 9.0.1 source, extracting' >&2
tar -xf "$archive" -C "$build"
cd "$build/ffmpeg-9.0.1"
echo 'Compiling the FrameAlign Rust library' >&2
rustc --edition=2021 --crate-type staticlib -O "$core/bridge.rs" -o libframealign.a
patch -p1 < "$here/bridge.patch"
cp "$here/vf_phalign.c" "$here/vf_framealign.c" libavfilter/
if grep -q 'pub mod audio;' "$core/bridge.rs"; then
    patch -p1 < "$here/audio.patch"
    cp "$here/audioalign.h" "$here/af_audioalign.c" libavfilter/
    set -- --enable-filter=audioalign,avalign,aformat,atrim,ashowinfo \
        --enable-encoder=pcm_s16le,pcm_f32le --enable-decoder=pcm_s16le,pcm_f32le,aac \
        --enable-demuxer=wav --enable-muxer=pcm_s16le,pcm_f32le,wav "$@"
fi
# Keep historical experiments pinned to their original v1 Rust core.
if ! grep -q 'fn framealign_batch_v2(' "$core/bridge.rs"; then
    set -- --extra-cflags=-DFRAMEALIGN_LEGACY_ABI "$@"
elif ! grep -q 'guard_chroma' "$core/bridge.rs"; then
    set -- --extra-cflags=-DFRAMEALIGN_NO_CHROMA "$@"
elif grep -q 'fn framealign_batch_v3(' "$core/bridge.rs"; then
    if [ -f "$core/regional.rs" ] && grep -q 'fn framealign_regional_v1(' "$core/regional.rs"; then
        regional_flags="-DFRAMEALIGN_TRACE -DFRAMEALIGN_REGIONAL"
        if grep -q '^const CLI_DEFAULTS: u32 =' "$core/bridge.rs"; then
            regional_flags="$regional_flags -DFRAMEALIGN_CLI_DEFAULTS"
        fi
        if grep -q 'fn framealign_clock_runs_v1(' "$core/bridge.rs"; then
            regional_flags="$regional_flags -DFRAMEALIGN_CLOCK_RUNS"
        fi
        if grep -q 'fn framealign_events_v1(' "$core/bridge.rs"; then
            regional_flags="$regional_flags -DFRAMEALIGN_EVENTS"
        fi
        if ! grep -q '^mod rate_repeat;' "$core/bridge.rs"; then
            regional_flags="$regional_flags -DFRAMEALIGN_NO_CADENCE"
        fi
        if ! grep -q 'fn framealign_regional_v2(' "$core/regional.rs"; then
            regional_flags="$regional_flags -DFRAMEALIGN_NO_INITIAL"
        fi
        set -- "--extra-cflags=$regional_flags" --enable-filter=xstack,vstack,extractplanes,settb,anullsink --enable-muxer=yuv4mpegpipe "$@"
    else
        set -- --extra-cflags=-DFRAMEALIGN_TRACE "$@"
    fi
fi
# Identify the paired library in ffmpeg -version. Keep legacy checkouts usable.
core_version=research
if [ -r "$core/Cargo.toml" ]; then
    value=$(sed -n 's/^version = "\([a-zA-Z0-9.+-]*\)"$/\1/p' "$core/Cargo.toml" | head -n 1)
    core_version=${value:-research}
fi
./configure --extra-version="framealign-$core_version" --disable-doc --disable-debug \
    --disable-shared --enable-static --disable-ffprobe --disable-ffplay \
    --disable-autodetect --disable-avdevice --disable-everything --enable-ffmpeg \
    --enable-protocol=file,pipe --enable-muxer=null,matroska,rawvideo,framehash \
    --enable-demuxer=matroska,mov,rawvideo,mpegts --enable-parser=h264,mpegvideo \
    --enable-encoder=wrapped_avframe,rawvideo,ffv1 \
    --enable-decoder=h264,ffv1,rawvideo,wrapped_avframe,mpeg2video \
    --enable-filter=framealign,phash,phalign,testsrc2,psnr,ssim,split,scale,format,showinfo,metadata,setpts,trim,select,null,nullsink,hstack,fps,aresample,anull "$@"
make -j"${JOBS:-4}" ffmpeg EXTRALIBS-ffmpeg=libframealign.a
./ffmpeg -hide_banner -filters | grep ' framealign '
echo "Research executable: $PWD/ffmpeg"
