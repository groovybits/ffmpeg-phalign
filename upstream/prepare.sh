#!/bin/sh
# SPDX-License-Identifier: LGPL-2.1-or-later
# Apply only to a clean, dedicated checkout. No network, build or install.
set -eu
here=$(CDPATH='' cd "$(dirname "$0")" && pwd)
src=${1:?Usage: sh prepare.sh /path/to/clean/FFmpeg}
base=5545e6cd2054927c0e8d2c91860907c42902fac8
cd "$src"
if [ "$(git rev-parse HEAD)" != "$base" ]; then
    echo "Expected FFmpeg $base. Rebase and review before changing this pin." >&2
    exit 1
fi
test -f libavfilter/allfilters.c
status=$(git status --porcelain)
if [ -n "$status" ] || [ -e libavfilter/vf_framealign.c ] || [ -L libavfilter/vf_framealign.c ]; then
    echo 'Use a clean, dedicated FFmpeg source tree.' >&2
    exit 1
fi
git apply --check "$here/registration.patch"
git apply "$here/registration.patch"
cp "$here/vf_framealign.c" libavfilter/
echo 'FFmpeg source prepared. Use a separate build directory.'
