#!/bin/sh
set -eu
sh "$(dirname "$0")/build.sh" --disable-autodetect --disable-debug --disable-doc --disable-ffplay --disable-ffprobe --enable-libvmaf --enable-zlib --enable-securetransport --disable-avdevice --disable-encoders --enable-encoder=wrapped_avframe,rawvideo,ffv1,png --disable-decoders --enable-decoder=h264,hevc,ffv1,rawvideo,wrapped_avframe,png,mjpeg,vp9,mpeg2video --disable-filters --enable-filter=phash,phalign,settb,psnr,ssim,libvmaf,split,scale,format,showinfo,metadata,setpts,trim,select,null,nullsink,testsrc2,color,concat,hstack,fps,loop,drawbox,aresample,anull
