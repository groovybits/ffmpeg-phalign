#!/bin/sh
# SPDX-License-Identifier: LGPL-2.1-or-later
# Run in a new build directory after prepare.sh.
set -eu
src=${1:?Usage: sh configure-minimal.sh /path/to/FFmpeg [configure options]}
shift
exec "$src/configure" --disable-doc --disable-debug --disable-autodetect \
    --disable-ffplay --disable-ffprobe --disable-avdevice --disable-everything \
    --enable-ffmpeg --enable-protocol=file,pipe --enable-muxer=null,framecrc,rawvideo \
    --enable-demuxer=rawvideo --enable-encoder=wrapped_avframe,rawvideo,pcm_s16le \
    --enable-decoder=rawvideo,wrapped_avframe \
    --enable-filter=framealign,scale,format,metadata,showinfo,testsrc2,split,trim,select,setpts,fps,null,nullsink,hstack,setparams,color,settb,setsar,psnr \
    --enable-libframealign "$@"
