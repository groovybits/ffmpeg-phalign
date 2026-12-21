#!/bin/sh
# SPDX-License-Identifier: LGPL-2.1-or-later
# Keep each matcher in its own directory. A complete run needs the local
# research cache, including the permitted Crowd files (see ../../README.md).
set -eu
if [ "$#" -ne 4 ]; then
    echo "Usage: sh run.sh PRIOR_BIN_DIR CANDIDATE_BIN_DIR CACHE NEW_RESULTS_DIR" >&2
    exit 2
fi
here=$(CDPATH='' cd "$(dirname "$0")" && pwd)
prior=$(CDPATH='' cd "$1" && pwd)
next=$(CDPATH='' cd "$2" && pwd)
cache=$(CDPATH='' cd "$3" && pwd)
mkdir "$4"
out=$(CDPATH='' cd "$4" && pwd)
export PYTHONDONTWRITEBYTECODE=1
set -- --prior "$prior/framealign" "$prior/ffmpeg" --candidate "$next/framealign" "$next/ffmpeg" --offline --cache "$cache"
python3 "$here/controls.py" "$@" --out "$out/controls.json"
python3 "$here/aperture.py" "$@" --out "$out/transport.json"
python3 "$here/downstream.py" --candidate "$next/framealign" "$next/ffmpeg" --offline --cache "$cache"
run_split() {
    python3 "$here/../../bench.py" --track "$1" --split "$2" --offline --cache "$cache" \
        --regional "$bin/framealign" "$bin/ffmpeg" --out "$out/$label/$3"
}
for label in prior candidate
do
    if [ "$label" = prior ]; then bin=$prior; else bin=$next; fi
    mkdir "$out/$label"
    run_split core development dev
    run_split core evaluation core
    run_split crowd development cdev
    run_split crowd evaluation crowd
done
python3 "$here/delta.py" "$out/prior" "$out/candidate" "$out/delta.json"
