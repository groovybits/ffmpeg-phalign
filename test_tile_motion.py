"""Test a conservative blend warning on pairs the released matcher already accepted.

Evaluate the released CLI and filter in both directions. The extra warning is
calculated offline and never changes their output. Generate each clip locally.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from test_exposure import cases as scenes
from test_tail_context import N, Y, decode, edit, encode, matches, write
from test_residual import residual_cases as variations


def warn(a, b):
    """Three Y planes per stream. Require the same direction in both streams."""
    def block_sum(v):
        return v.reshape(4, 36, 4, 64).sum(axis=(1, 3))

    residual = b[1].astype(np.int64) - a[1]
    votes = []
    for frames in (a, b):
        motion = frames[0].astype(np.int64) - frames[2]
        energy = block_sum(motion * motion)
        signal = 2 * block_sum(residual * motion)
        strong = (energy >= 8**2 * 36 * 64) & (100 * np.abs(signal) >= 6 * energy)
        votes.append(np.sign(signal) * strong)
    for k in (-1, 1):
        if np.count_nonzero((votes[0] == k) & (votes[1] == k)) >= 10:
            return k
    return 0


def inputs():
    for group, name, src, q, force, mix, *_ in variations():
        if group == 'grid':
            yield group, name, src, None, q, force, mix
    for suite in ('fresh', 'verify'):
        for name, src in scenes(suite):
            for q in (26, 36):
                for mix in (0, 5, 15):
                    yield 'both_lossy', name, src, 23, q, False, mix
    for suite in ('confirm', 'patches', 'detail'):
        for name, src in scenes(suite):
            for q in (25, 37):
                for mix in (0, 5, 15):
                    yield 'extra', name, src, 22, q, False, mix


def measure(args, case):
    group, name, src, ref_crf, crf, force, mix = case
    edited, altered = edit(src, mix)
    assert len(set(map(bytes, src))) == N
    assert not set(map(bytes, src)).intersection(bytes(edited[k]) for k in altered)
    with TemporaryDirectory() as tmp:
        left, right = Path(tmp)/'left.mkv', Path(tmp)/'right.mkv'
        encode(left, src, ref_crf)
        write(right, edited, crf, force)
        pairs = matches(args.cli, args.ff, left, right, N, N)
        a, b = decode(left), decode(right)
    truth = {(i, i) for i in range(N) if i not in altered}
    alerts = []
    cache = {}

    def direction(i, j):
        if (i, j) not in cache:
            x, y = a[i-1:i+2, :Y], b[j-1:j+2, :Y]
            cache[i, j] = warn(x, y)
            assert cache[i, j] == -warn(y, x)
        return cache[i, j]

    for i, j in sorted(pairs):
        if not (0 < i < N-1 and 0 < j < N-1):
            continue
        sign = direction(i, j)
        if sign:
            span = 1
            for radius in (1, 2):
                if min(i,j) <= radius or max(i,j)+radius >= N-1:
                    break
                if any(direction(i+d, j+d) != sign for d in (-radius, radius)):
                    break
                span += 2
            alerts.append(dict(i=i, j=j, correct=(i,j) in truth, span=span, sign=sign))
    return dict(group=group, scene=name, left_crf=ref_crf, right_crf=crf,
                keyframe=force, mix=mix, eligible=len(truth),
                correct=len(pairs & truth), wrong=len(pairs-truth), alerts=alerts)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('cli', 'ff', 'report'):
        p.add_argument(key, type=Path)
    args = p.parse_args()
    if not __debug__ or args.report.exists():
        p.error('Enable assertions and choose a fresh path')
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(lambda x: measure(args, x), inputs()))
    totals = {}
    for r in rows:
        c = totals.setdefault(r['group']+'_'+str(r['mix']), Counter())
        c['clips'] += 1
        for k in ('eligible', 'correct', 'wrong'):
            c[k] += r[k]
        for span in (1, 3, 5):
            for key, good in (('true', True), ('false', False)):
                c[f'flagged_{key}_{span}'] += sum(1 for item in r['alerts']
                    if item['correct'] == good and item['span'] >= span)
    with args.report.open('x') as out:
        json.dump(dict(totals=totals, rows=rows), out, indent=2)
        out.write('\n')
    print(json.dumps(totals, indent=2))


if __name__ == '__main__':
    main()
