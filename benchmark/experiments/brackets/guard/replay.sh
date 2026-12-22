#!/bin/sh
# SPDX-License-Identifier: LGPL-2.1-or-later
# Use absolute paths to both builds and an existing verified source cache.
set -eu
: "${BEFORE:?v38 directory required}" "${AFTER:?v39 directory required}" "${CACHE:?CIF cache required}"
here=$(CDPATH='' cd -- "$(dirname "$0")" && pwd)
cd "$here"
out=${1:-replay}
mkdir "$out"
out=$(cd "$out" && pwd)
bench=$(cd ../../.. && pwd)
program="$bench/experiments/program"
cadence="$bench/experiments/cadence-repeat"
export PYTHONPATH="$bench"
for pair in "prior:$BEFORE" "brackets:$AFTER"
do
    build=${pair#*:}
    python3 -B ../run.py --cache "$CACHE" --build "$build/framealign" "$build/ffmpeg" \
        --out "$out/${pair%%:*}.json" --floor-gib "${FLOOR_GIB:-16}"
done
cmp ../results.json "$out/prior.json"
python3 -B single.py --cache "$CACHE" --before "$BEFORE" --after "$AFTER" \
    --out "$out/isolated.jsonl" --floor-gib "${FLOOR_GIB:-16}"
set -- --build "$AFTER/framealign" "$AFTER/ffmpeg" --cache "$CACHE" --floor-gib "${FLOOR_GIB:-16}"
for group in controls sweep stagger bus bus-stagger
do
    name=$group
    if [ "$group" = controls ]; then name=challenge; fi
    python3 -B "$program/challenge.py" "$@" --group "$group" --out "$out/$name.json"
    cmp "$program/v36/$name.json" "$out/$name.json"
done
python3 -B ../../ticker/run.py "$@" --offline --out "$out/candidate.json"
python3 -B ../../ticker/run.py "$@" --offline --fresh --out "$out/candidate-fresh.json"
python3 -B "$program/quality.py" "$@" --results "$out"
for name in candidate candidate-fresh quality-ticker
do
    cmp "$program/v36/$name.json" "$out/$name.json"
done
export PYTHONPATH="$bench:$cadence:$cadence/seeds"
set -- --cache "$CACHE" --baseline "$BEFORE" --trial "$AFTER"
python3 -B "$cadence/seeds/run_seed.py" "$@" --out "$out/cadence" --jobs 2
python3 -B compression.py "$@" --out "$out/compression.jsonl"
python3 -IB verify.py "$out"
python3 -IB verify_compression.py "$out/compression.jsonl"
for item in brackets.json isolated.jsonl compression.jsonl cadence/*.jsonl
do
    cmp "$item" "$out/$item"
done
