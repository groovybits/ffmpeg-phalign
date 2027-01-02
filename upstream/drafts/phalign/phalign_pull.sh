#!/bin/sh
# SPDX-License-Identifier: LGPL-2.1-or-later
set -eu

if [ "$#" -ne 2 ]; then
    echo "Usage: $0 FFMPEG_SOURCE FFMPEG_STATIC_BUILD" >&2
    exit 2
fi

src=$(cd "$1" && pwd -P)
build=$(cd "$2" && pwd -P)
draft=$(cd "$(dirname "$0")" && pwd -P)
if [ "$src" = "$build" ] || [ ! -r "$build/ffbuild/config.mak" ] ||
   [ ! -r "$build/libavfilter/libavfilter.a" ] ||
   [ ! -r "$build/libavutil/libavutil.a" ]; then
    echo "Supply a configured out-of-tree build with static FFmpeg archives." >&2
    exit 2
fi

scratch=$(mktemp -d "${TMPDIR:-/tmp}/phalign-pull.XXXXXXXX")
trap 'rm -f "$scratch/probe"; rmdir "$scratch"' EXIT
trap 'exit 1' HUP INT TERM

make -s -C "$build" -f - probe \
    PROBE_SRC="$src" PROBE_C="$draft/phalign_pull.c" PROBE_BIN="$scratch/probe" <<'MAKE'
include ffbuild/config.mak
probe_libs := $(foreach lib,avfilter avformat avcodec swresample swscale avutil,$(if $(wildcard lib$(lib)/lib$(lib).a),$(lib)))

.PHONY: probe
probe:
	$(CC) $(CPPFLAGS) $(CFLAGS) -I. -I"$(PROBE_SRC)" "$(PROBE_C)" $(LDFLAGS) -o "$(PROBE_BIN)" \
	    $(foreach lib,$(probe_libs),lib$(lib)/lib$(lib).a) \
	    $(foreach lib,$(probe_libs),$(EXTRALIBS-$(lib))) $(EXTRALIBS)
MAKE

python3 - "$scratch/probe" <<'PY'
import subprocess
import sys

status = 0
for side in ("reference", "candidate"):
    print(f"=== {side} first (256 pulls per graph, 15 s per direction) ===", flush=True)
    try:
        result = subprocess.run([sys.argv[1], side, "256"], timeout=15)
        if result.returncode and not status:
            status = result.returncode if result.returncode > 0 else 1
    except subprocess.TimeoutExpired:
        print(f"{side} probe: wall-clock timeout (15 s)", file=sys.stderr)
        status = 124
sys.exit(status)
PY
