#!/bin/sh
# SPDX-License-Identifier: LGPL-2.1-or-later
set -eu
src=${1:?Supply the absolute path to the patched FFmpeg checkout}
shift
exec "$src/configure" --disable-doc --disable-debug --disable-autodetect \
    --disable-ffplay --enable-ffprobe --enable-avdevice --disable-x86asm \
    --disable-everything --enable-ffmpeg --enable-indev=lavfi \
    --enable-protocol=file,pipe --enable-muxer=null,framecrc,rawvideo \
    --enable-demuxer=rawvideo --enable-encoder=wrapped_avframe,rawvideo,pcm_s16le \
    --enable-decoder=rawvideo,wrapped_avframe \
    --enable-filter=phalign,scale,format,metadata,showinfo,testsrc2,split,trim,select,setpts,fps,null,nullsink,hstack,setparams,color,settb,setsar,psnr "$@"
