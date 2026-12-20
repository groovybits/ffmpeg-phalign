"""Try both decimation phases on generated clips with a 2:1 frame count.

Losslessly repack the already decoded longer side to preserve compression.
Never use the source IDs to choose a phase or accept a pair. This is a
search experiment and does not change either matcher.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from test_residual import N, decode, encode, matches
from test_tile_cadence import controls


def propose(baseline, phases):
    # Give up on competing evidence, inconsistent offsets or short runs.
    counts = [len(s) for s in phases]
    if min(counts) or max(counts) < 6:
        return set()
    k = counts.index(max(counts))
    mapped = {(2*i+k, j) for i, j in phases[k]}
    offsets = {i-2*j for i, j in baseline | mapped}
    if len(offsets) != 1:
        return set()
    return mapped - baseline


def trial(args, case):
    name, src, _, _, crf = case
    with TemporaryDirectory() as folder:
        d = Path(folder)
        left = d/'ref.mkv'
        encode(left, src, 23)
        original = decode(left)
        halves = [d/'first.mkv', d/'second.mkv']
        for k in (0, 1):
            encode(halves[k], original[k::2].copy())
        rows = []
        for parity in (0, 1):
            for mode in ('clean', 'weak', 'single'):
                ids = np.arange(parity, N, 2)
                target = src[ids].copy()
                if mode == 'weak':
                    altered = set(range(len(ids)))
                elif mode == 'single':
                    altered = {len(ids)//2}
                else:
                    altered = set()
                for j in sorted(altered):
                    i = ids[j]
                    mixed = 95*src[i].astype(int) + 5*src[i ^ 1].astype(int)
                    target[j] = (mixed+50)//100
                assert not set(map(bytes, src)).intersection(bytes(target[j]) for j in altered)
                truth = {(int(i), j) for j, i in enumerate(ids) if j not in altered}
                right = d/f'candidate-{parity}-{mode}.mkv'
                encode(right, target, crf)
                base = matches(args.cli, args.ff, left, right, N, len(ids))
                phases = [matches(args.cli, args.ff, h, right, N//2, len(ids)) for h in halves]
                gain = propose(base, phases)
                rows.append(dict(scene=name, crf=crf, parity=parity, mode=mode,
                    eligible=len(truth), prior=len(base & truth), wrong=len(base-truth),
                    support=[len(s) for s in phases], gained=len(gain & truth),
                    false=len(gain-truth), additions=sorted(gain)))
        return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ('cli', 'ff', 'report'):
        p.add_argument(k, type=Path)
    args = p.parse_args()
    if not __debug__ or args.report.exists():
        p.error('Enable assertions and choose a fresh report path')
    cases = [r for r in controls() if r[2] == 'even']
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = [r for batch in pool.map(lambda x: trial(args, x), cases) for r in batch]
    totals = {}
    for mode in ('clean','weak','single'):
        for k in (0,1):
            group = [r for r in rows if r['mode'] == mode and r['parity'] == k]
            totals[f'{mode}_{k}'] = dict(clips=len(group), **{
                key:sum(r[key] for r in group)
                for key in ('eligible','prior','wrong','gained','false')})
    with args.report.open('x') as out:
        json.dump(dict(totals=totals, rows=rows), out, indent=2)
        out.write('\n')
    print(totals)


if __name__ == '__main__':
    main()
