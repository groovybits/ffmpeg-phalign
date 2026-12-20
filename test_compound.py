"""Rebuild only eligible historical windows, then run previously unseen edits."""
import argparse
from fractions import Fraction
from itertools import pairwise
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

import test_cut_boundary as cut
from test_parity import filters
from test_sequence import matches

RATE = Fraction(60000, 1001)


def windows(pairs, prior):
    for (x, y), (u, v) in pairwise(sorted(pairs)):
        m, n = u-x, v-y
        if 2 <= min(m, n) < max(m, n) <= 32:
            side = int(m < n)
            origin, end = (y, v) if side else (x, u)
            prev = next((i-origin for k, i, _ in prior if k == side and origin < i < end), 0)
            if prev or min(m, n) >= 3:
                yield x, y, u, v, prev


def probe(binary, a, b, spans):
    if not spans:
        return [], []
    data = b''.join(bytes([u-x+1, v-y+1, prev]) + b''.join(a[x:u+1]+b[y:v+1])
                    for x, y, u, v, prev in spans)
    out = subprocess.check_output([binary], input=data, timeout=15)
    rows, withdrawn = [], []
    for (x, y, u, v, prev), result in zip(spans, out.splitlines(), strict=True):
        if result == b'keep':
            assert prev
            continue
        if prev:
            k = int(u-x < v-y)
            withdrawn.append([k, (y if k else x)+prev, abs((u-x)-(v-y))])
        if result == b'-':
            continue
        side, first, length, held, start, copies, strong = map(int, result.split())
        assert side == int(u-x < v-y)
        src, dst = (y, x) if side else (x, y)
        rows.append([side, src+first, length, src+held, dst+start, copies, strong])
    return rows, withdrawn


def new_source(seed):
    rng = np.random.default_rng(seed)
    y, x = np.indices((144, 256))
    field = rng.integers(0, 75, size=(18, 32))
    out = []
    for t in range(80):
        # A sliding patterned backdrop and a disk passing behind narrow posts.
        u = (x + (2*t if seed == 762 else t//4)) % 256
        m = field[y//8, u//8]
        ball = ((x-32-2*t)**2 + (y-35-(t*3 % 64))**2 < 24**2) & (x % 52 > 5)
        lum = np.where(ball, 212-(y % 7), 58+m+18*((x+y-t)//12 % 2))
        cb = np.where(ball, 175, 112+m//4)[::2, ::2]
        cr = np.where(ball, 81, 144-m//3)[::2, ::2]
        out.append(np.concatenate([p.ravel() for p in (lum, cb, cr)]))
    assert len(set(map(bytes, np.array(out, dtype='u1')))) == 80
    return np.array(out, dtype='u1')


def holdout():
    # Different motion, palette and scene construction, used after the
    # low-change screen was designed. Keep all its encodes together.
    y, x = np.indices((144, 256))
    out = []
    for t in range(80):
        u, v = x+t//2, y+abs(40-t)
        stripes = ((u//11 + v//19) % 3)*35
        curtain = (x > (t*3+19) % 256) & (y//17 % 2 == 0)
        lum = 69+stripes+curtain*36+(x+y+t)%23
        cb = (122+stripes//3-curtain*21)[::2, ::2]
        cr = (151-stripes//4+curtain*35)[::2, ::2]
        out.append(np.concatenate([p.ravel() for p in (lum, cb, cr)]))
    assert len(set(map(bytes, np.array(out, dtype='u1')))) == 80
    return np.array(out, dtype='u1')


def tests(src):
    for case, first, length, held, copies in (
            ('before', 34, 3, 30, 2), ('after', 53, 4, 59, 3),
            ('adjacent', 31, 2, 33, 1), ('lead_hold', 44, 5, 43, 4)):
        ids = [i for i in range(80) if not first <= i < first+length
               for _ in range(1 + copies*(i == held))]
        yield case, ids, [], src[ids]
    for case in ('single', 'double', 'blend', 'hold', 'reverse_cut', 'clean'):
        ids, changed, out = cut.edited(src, case)
        yield case, ids, sorted(changed), out


def native(ff, a, b):
    def run(a, b):
        rows, _ = filters(ff, 'phalign=window=32:sadd=1', a, b)
        return rows
    p = run(a, b)
    assert p == [[j, i, d] for i, j, d in run(b, a)]
    return [[i, j] for i, j, _ in p]


def run(args, folder, old):
    sources = {(g, name, crf): src for g, name, src, crf in
               [*cut.examples(), *cut.extra_examples(), *cut.extra_controls()]}
    # Historical tests with no eligible window reuse the existing report.
    cache = {}
    for num, row in enumerate(old):
        prior = row['direct'] + row['kept']
        if not list(windows(row['pairs'], prior)):
            yield dict(previous=num, proposals=[], withdrawn=[])
            continue
        key = row['group'], row['scene'], row['crf']
        src = sources[key]
        if key[1] not in cache:
            a = folder / ('ref'+str(num)+'.mkv')
            left, lp = cut.encode(a, src, 23, RATE)
            cache[key[1]] = a, left, lp
        a, left, lp = cache[key[1]]
        b = folder / ('test'+str(num)+'.mkv')
        ids, changed, dest = cut.edited(src, row['case'])
        right, rp = cut.encode(b, dest, row['crf'], Fraction(row['rate']))
        assert (ids, sorted(changed), lp, rp) == (row['ids'], row['altered'], row['left_pts'], row['right_pts'])
        pairs = matches(args.cli, args.ff, a, b, len(src), len(ids))
        assert pairs == set(map(tuple, row['pairs']))
        yield dict(previous=num, **both(args.probe, left, right, pairs, prior))
    for seed in (762, 913, 1771):
        src = holdout() if seed == 1771 else new_source(seed)
        a = folder / f'new{seed}.mkv'
        left, lp = cut.encode(a, src, 23, RATE)
        for crf in (27, 37):
            for case, ids, changed, dest in tests(src):
                b = folder / f'{seed}-{crf}-{case}.mkv'
                right, rp = cut.encode(b, dest, crf, RATE)
                pairs = matches(args.cli, args.ff, a, b, len(src), len(ids))
                direct, _, _, kept = cut.proposals(args.single, left, right, pairs)
                prior = direct + kept
                yield dict(group='holdout' if seed == 1771 else 'fresh', scene=seed, crf=crf, case=case, rate=str(RATE),
                           ids=ids, altered=changed, left_pts=lp, right_pts=rp,
                           pairs=sorted(pairs), native=native(args.ff, a, b),
                           direct=direct, kept=kept,
                           **both(args.probe, left, right, pairs, prior))


def both(binary, a, b, pairs, prior):
    fwd = probe(binary, a, b, list(windows(pairs, prior)))
    back = probe(binary, b, a, list(windows([(j, i) for i, j in pairs],
                                           [(1-s, i, d) for s, i, d in prior])))
    for x, y in zip(fwd, back, strict=True):
        assert x == [[1-s, *v] for s, *v in y]
    return dict(proposals=fwd[0], withdrawn=fwd[1])


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('cli', 'ff', 'single', 'probe'):
        p.add_argument(key, type=lambda v: Path(v).resolve(strict=True))
    args = p.parse_args()
    if not __debug__:
        p.error('Assertions required')
    old = list(map(json.loads, Path(cut.__file__).with_name('cut-boundary.jsonl').read_text().splitlines()))
    with TemporaryDirectory() as td:
        for row in run(args, Path(td), old):
            print(json.dumps(row, separators=(',', ':')), flush=True)
