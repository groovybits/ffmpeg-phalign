#!/bin/sh
# SPDX-License-Identifier: LGPL-2.1-or-later
set -eu
: "${BEFORE:?v39 directory required}" "${AFTER:?v40 directory required}" "${CACHE:?CIF cache required}"
here=$(CDPATH='' cd -- "$(dirname "$0")" && pwd)
cd "$here"
out=${1:-replay}
mkdir "$out"
out=$(cd "$out" && pwd)
bench=$(cd ../../.. && pwd)
program="$bench/experiments/program"
export PYTHONPATH="$bench"
floor=${FLOOR_GIB:-16}
for build in "$BEFORE" "$AFTER"
do
    set -- --build "$build" --cache "$CACHE" --floor-gib "$floor"
    if [ "$build" = "$BEFORE" ]; then
        base=baseline
        prefix=''
    else
        base=trial
        prefix='trial-'
    fi
    python3 -B predict.py "$@" --out "$out/$base.jsonl"
    python3 -B predict.py "$@" --fixed-qp --out "$out/${prefix}qp.jsonl"
    python3 -B predict.py "$@" --adjacent --out "$out/${prefix}adjacent.jsonl"
    python3 -B crossover.py "$@" --out "$out/${prefix}cross.jsonl"
done
set -- --before "$BEFORE" --after "$AFTER" --cache "$CACHE" --floor-gib "$floor"
python3 -B ../guard/single.py "$@" --out "$out/single.jsonl"
python3 -B extra.py "$@" --out "$out/extra.jsonl"
python3 -B fresh.py "$@" --out "$out/fresh.jsonl"
set -- --build "$AFTER/framealign" "$AFTER/ffmpeg" --cache "$CACHE" --floor-gib "$floor"
python3 -B ../run.py "$@" --out "$out/brackets.json"
for name in baseline qp adjacent cross trial trial-qp trial-adjacent trial-cross single extra fresh
do
    cmp "$name.jsonl" "$out/$name.jsonl"
done
cmp brackets.json "$out/brackets.json"
python3 -IB verify.py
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
