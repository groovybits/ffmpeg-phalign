#!/bin/sh
# SPDX-License-Identifier: LGPL-2.1-or-later
set -eu
: "${BEFORE:?v40 directory required}" "${AFTER:?v41 directory required}" "${CACHE:?CIF cache required}"
here=$(CDPATH='' cd -- "$(dirname "$0")" && pwd)
cd "$here"
out=${1:-replay}
mkdir "$out"
out=$(cd "$out" && pwd)
bench=$(cd ../../.. && pwd)
program="$bench/experiments/program"
export PYTHONPATH="$bench"
floor=${FLOOR_GIB:-16}
python3 -IB run.py --cache "$CACHE" --build "$AFTER" --floor-gib "$floor" --out "$out"
python3 -IB verify.py "$out"
python3 -IB holdout.py --cache "$CACHE" --before "$BEFORE" --after "$AFTER" \
    --floor-gib "$floor" --out "$out/holdout.jsonl"
python3 -IB holdout.py --check "$out/holdout.jsonl"
for group in profiles qp adjacent cross fresh extra single brackets holdout
do
    cmp "$group.jsonl" "$out/$group.jsonl"
done
set -- --build "$AFTER/framealign" "$AFTER/ffmpeg" --cache "$CACHE" --floor-gib "$floor"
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
