# SPDX-License-Identifier: LGPL-2.1-or-later
"""Test for small changes in color on top of dual_hints. No change to scored pairs."""
import argparse
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

from dual_hints import challenges, controls, encode, measure, reverse


def pool(image, size, op):
    """Separable square pooling on the last two axes."""
    def reduce(a):
        n = a.shape[-1] - size + 1
        out = a[..., :n].copy()
        for i in range(1, size):
            op(out, a[..., i:i+n], out=out)
        return out
    return reduce(reduce(image).swapaxes(-1, -2)).swapaxes(-1, -2)


def describe(raw):
    # Native 4:2:0 chroma, no use of motion masks or known editing coordinates.
    uv = np.frombuffer(raw, np.uint8, 2*72*128, 256*144).reshape(2, 72, 128)
    patch = pool(uv.astype(np.int16), 3, np.add)
    padded = np.pad(uv, ((0, 0), (2, 2), (2, 2)), mode='edge').astype(np.int16)
    return patch, 9*pool(padded, 7, np.minimum), 9*pool(padded, 7, np.maximum)


def residual(a, b):
    # An ordinary displaced edge may still fall inside the other image's range.
    # Keep Cb, Cr, and both directions of change separate. Work in sums of nine.
    x, lo, hi = describe(a)
    y, floor, ceiling = describe(b)
    gap = np.concatenate((np.maximum(x-ceiling, lo-y), np.maximum(y-hi, floor-x)))
    return int(np.abs(x-y).max()), gap


def gates(raw, matches, *, temporal=False):
    """Original and optional temporal checks on at most seven nearby pairs."""
    @lru_cache(maxsize=7)
    def masks(i, j):
        peak, gap = residual(raw[0][i], raw[1][j])
        wide = pool(np.pad(gap, ((0, 0), (6, 6), (6, 6)), mode='edge'), 13, np.maximum)
        return peak, int(gap.max()), gap, wide

    rejected = dict(direct=set(), local=set(), track=set())
    if temporal:
        rejected.update(level=set(), peak=set(), both=set(), combined=set())
    order = sorted(matches)
    assert all(p < i and q < j for (p, q), (i, j) in zip(order, order[1:]))
    for k, (i, j) in enumerate(order):
        peak, excursion, gap, _ = masks(i, j)
        if peak >= 24*9:
            rejected['direct'].add((i, j))
        if excursion >= 18*9:
            rejected['local'].add((i, j))
        if excursion < 8*9:
            continue
        weak = gap >= 8*9
        votes = np.zeros_like(weak, dtype=np.uint8)
        if temporal:
            before = np.zeros_like(gap)
            after = np.zeros_like(gap)
        strong = np.zeros_like(weak)
        for p, q in order[max(0, k-3):k+4]:
            if max(abs(i-p), abs(j-q)) <= 3:
                nearby = masks(p, q)[3]
                if temporal and p != i:
                    side = before if p < i else after
                    np.maximum(side, nearby, out=side)
                votes += nearby >= 14*9
                strong |= nearby >= 18*9
        track = weak & strong & (votes >= 3)
        if np.any(track):
            rejected['track'].add((i, j))
        if temporal:
            # Keep a strong isolated pulse. A weaker sustained mark needs a
            # same-sign, same-plane vote on *each* side of this position.
            level = gap >= 24*9
            both = level | (track & (before >= 14*9) & (after >= 14*9))
            # A local shoulder of a larger change can be coding residue.
            # Use the value at the actual patch, not a spatially pooled center.
            prominent = 3*gap >= 2*np.maximum(before, after)
            for key, mask in [('level', level), ('peak', level & prominent),
                              ('both', both), ('combined', both & prominent)]:
                if np.any(mask):
                    rejected[key].add((i, j))
    masks.cache_clear()
    return rejected


def trial(args, case, *, temporal=False, gop=None, oracle=False):
    from test_replays import decode
    label, crf, left, right, ids, x, y, modified = case
    with TemporaryDirectory() as folder:
        root = Path(folder)
        paths = [encode(root, 'a', left, x, 20), encode(root, 'b', right, y, crf, gop=gop)]
        raw = [decode(p) for p in paths]
        assert list(map(len, raw)) == [len(left), len(right)]
        rows, slots = measure(args, paths, raw, root/'f')
        back, backward = measure(args, paths[::-1], raw[::-1], root/'r')
        assert slots == backward
        for key in rows.keys() - {'native'}:
            assert rows[key] == reverse(back[key]), (label, crf, key)
        fixed, extra = rows['rust'], rows['sound']
        assert not fixed & extra
        flags = gates(raw, fixed | extra, temporal=temporal)
        inverse = gates(raw[::-1], back['rust'] | back['sound'], temporal=temporal)
        for key, rejects in flags.items():
            assert rejects == reverse(inverse[key]), (label, crf, key)

    # Reveal lineage and edit masks only after both directions have finished.
    a, b = list(map(bytes, left)), list(map(bytes, right))
    assert all((a[i] != b[j]) == (j in modified) for j, i in enumerate(ids))
    ca, cb = Counter(a), Counter(b)
    gold = {(i, j) for j, i in enumerate(ids) if j not in modified and ca[a[i]] == cb[b[j]] == 1}

    def count(pairs):
        changed = {(i, j) for i, j in pairs if j in modified}
        wrong = {(i, j) for i, j in pairs-changed if a[i] != a[ids[j]]}
        ambiguous = pairs - changed - wrong - gold
        return [len(pairs & gold), len(wrong), len(changed), len(ambiguous),
                sum(i != ids[j] for i, j in ambiguous), sum(i != ids[j] for i, j in changed)]

    losses = gold & (rows['primary'] - rows['supported'])
    assert losses <= extra
    out = dict(case=label, crf=crf, eligible=len(gold), modified=len(modified),
               rust=count(fixed), native=count(rows['native']), native_reverse=count(reverse(back['native'])),
               sound=count(extra), protected=len(losses))
    for key, veto in flags.items():
        # Counterfactual only. Also quantify potential damage on the fixed map.
        out[key] = dict(remaining=count(extra-veto), rejected=count(extra & veto),
                        fixed_flagged=count(fixed & veto), lost_protected=len(losses & veto))
    if oracle:
        # An independent visibility check on *known* correspondences. Never
        # feed these positions into the matcher or the proposal experiment.
        full = {(i, j) for j, i in enumerate(ids)}
        assert len(full) == len(gold) + len(modified)
        visible = gates(raw, full, temporal=temporal)
        mirrored = gates(raw[::-1], reverse(full), temporal=temporal)
        out['known'] = {}
        for key, veto in visible.items():
            assert veto == reverse(mirrored[key])
            out['known'][key] = count(veto)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('research_filter', 'cli', 'ff'):
        parser.add_argument(key, type=lambda s: Path(s).resolve(strict=True))
    parser.add_argument('group', choices=['controls', 'curved', 'holdout'])
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.research_filter))
    cases = {'controls': controls, 'curved': challenges, 'holdout': holdout}
    for case in cases[args.group]():
        print(json.dumps(trial(args, case)), flush=True)


def holdout():
    """Unseen motion path, colors, quantizers, locations and temporal support."""
    from test_replays import carousel, moving
    rng = np.random.default_rng(930184)
    sound = rng.integers(-10500, 10500, (96, 1600))
    base = moving(782147, 96)
    # A vertical sweep with two horizontal turns. Chroma stays textured.
    for i in range(16, 80):
        base[i] = base[15]
        frame = base[i, :256*144].reshape(144, 256)
        r, c = 9 + (i-16)*2, 102 + round(50*np.sin(i/9))
        frame[r:r+7, c:c+5] = 226
        frame[r+1:r+6, c+3:c+7] = 17
    assert len(set(map(bytes, base))) == len(base)
    for crf in (30, 39):
        for label in ('vertical', 'shared_bug', 'spokes', 'moving_edges',
                      'cb_low', 'cr_high', 'cr_weak', 'static', 'burst', 'pulse'):
            left = base.copy()
            if label == 'spokes':
                left = carousel()
            if label == 'moving_edges':
                left = moving(823755, 96)
            ids = [i for i in range(len(left)) if not 33 <= i < 39]
            if label == 'shared_bug':
                for i, frame in enumerate(left):
                    uv = frame[256*144:].reshape(2, 72, 128)
                    uv[1, 39:43, 90+i%10:94+i%10] = 212
            right = left[ids]
            changed = set()
            stamps = {
                'cb_low': (0, 38), 'cr_high': (1, 213), 'cr_weak': (1, 145),
                'static': (0, 195), 'burst': (1, 213), 'pulse': (0, 38),
            }
            if label in stamps:
                plane, value = stamps[label]
                for j, frame in enumerate(right):
                    if label == 'burst' and not 28 <= j < 51:
                        continue
                    if label == 'pulse' and j % 5 != 2:
                        continue
                    r = 37 if label == 'static' else 35 + j % 5
                    c = 92 if label == 'static' else 90 + j % 10
                    uv = frame[256*144:].reshape(2, 72, 128)
                    uv[plane, r:r+3, c:c+3] = value
                    changed.add(j)
            yield label, crf, left, right, ids, sound[:len(left)], sound[ids], changed


if __name__ == '__main__':
    main()
