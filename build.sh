#!/bin/sh
# Build in a new directory and leave the installed FFmpeg unchanged.
set -eu
here=$(CDPATH='' cd "$(dirname "$0")" && pwd)
build=$(mktemp -d "$here/build.XXXXXXXX")
archive=${FFMPEG_ARCHIVE:-"$build/ffmpeg-9.0.1.tar.xz"}
if [ -z "${FFMPEG_ARCHIVE:-}" ]; then
    echo 'Downloading FFmpeg 9.0.1 source' >&2
    curl -fLSs --proto '=https' --connect-timeout 15 --max-time 180 \
        --speed-limit 1024 --speed-time 30 --retry 2 --retry-max-time 240 \
        https://ffmpeg.org/releases/ffmpeg-9.0.1.tar.xz -o "$archive"
fi
sha=cf38e0e28c7e5605942c4a77755349b0145804a397af37eb1fb4c77cb237f635
if command -v shasum >/dev/null; then
    actual=$(shasum -a 256 < "$archive")
else
    actual=$(sha256sum < "$archive")
fi
test "${actual%% *}" = "$sha" || { echo 'FFmpeg source checksum mismatch' >&2; exit 1; }
echo 'Verified FFmpeg 9.0.1 source, extracting' >&2
tar -xf "$archive" -C "$build"
cd "$build/ffmpeg-9.0.1"
patch -p1 < "$here/register.patch"
cp "$here/vf_phalign.c" libavfilter/
echo "Source directory: $PWD"
if [ "${1:-}" = --prepare-only ]; then exit 0; fi
version=0.1.0-alpha.2
./configure --extra-version="phalign-$version" --disable-doc --disable-debug --disable-ffprobe --disable-ffplay "$@"
make -j"${JOBS:-4}" ffmpeg
cp ffmpeg "$here/ffmpeg-phalign-$version"
ln -sf "ffmpeg-phalign-$version" "$here/ffmpeg-phalign"
"$here/ffmpeg-phalign" -hide_banner -h filter=phalign
