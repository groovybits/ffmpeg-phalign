# SPDX-License-Identifier: LGPL-2.1-or-later
"""Separate paired donor sensitivity from blind ranking on withheld Mobile neighbors."""
from hashlib import sha256
from pathlib import Path
import argparse
import json
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from isolated_donors import (FORWARD, decode, elementary, ensure, lines, m, recipes, reference)

SAVED = HERE/'directional-edges.jsonl'
OFFSETS = (-1, 1, -2, 2)
REGIONS = ('all high contrast', 'one sided', 'both sides')


def measure(pictures):
    # Guess which deck has more detail over five pictures. No timing label,
    # donor index or clean counterpart is available to this measurement.
    def texture(z):
        return sum(np.abs(np.diff(z, axis=axis)).sum() for axis in (1, 2))

    a, b = pictures.astype(float)
    ensure(a.shape[0] == b.shape[0] == 5 and texture(a) != texture(b), 'Insufficient evidence')
    if texture(a) < texture(b):
        a, b = b, a
    residual = b-a
    center = residual[2]
    excess = center - 0.5*(residual[1]+residual[3])
    records = []
    for offset in OFFSETS:
        direction = a[2+offset] - a[2]
        opposite = a[2-offset] - a[2]
        high = np.abs(direction) >= 50
        isolated = np.abs(opposite)*2 <= np.abs(direction)
        columns = []
        for mask in (high, high & isolated, high & ~isolated):
            change = direction[mask]
            energy = (change*change).sum()
            ensure(energy > 0, 'Empty contrast band')
            columns.append([(change*signal[mask]).sum()/energy for signal in (center, excess)])
        records.append(columns)
    return np.round(records, 9).tolist()


def pair(a, b, j):
    window = np.stack([deck[j-2:j+3].reshape(5, 216, 256)[:, :144] for deck in (a, b)])
    scores = measure(window)
    ensure(scores == measure(window[::-1]), 'Input order changed projections')
    return scores


def generate(args):
    root = args.out.resolve().parent
    floor = args.floor_gib * 2**30
    m.room(root, floor)
    a = reference('mobile', args.cache, root, floor)
    raw = np.frombuffer(b''.join(a), np.uint8).reshape(m.N, m.SIZE)
    b = list(a)
    for i in FORWARD:
        b[i] = m.mix(a[i], a[i+1], 12)
    previous = None
    with args.out.open('x') as stream:
        for item, digest in recipes():
            m.room(root, floor)
            j, spec, offset = (item[k] for k in ('target', 'spec', 'offset'))
            if previous != spec:
                base = decode(elementary(b, spec))
                ensure(sha256(base).hexdigest() == item['decoded'][1], 'Control changed')
                previous = spec
            other = b.copy()
            other[j] = m.mix(a[j], a[j+offset], 1)
            edited = decode(elementary(other, spec))
            ensure(sha256(edited).hexdigest() == digest, 'Edited delivery changed')
            row = dict(decoded=digest, clean=pair(raw, base, j), edited=pair(raw, edited, j))
            print(json.dumps(row, separators=(',', ':')), file=stream, flush=True)


def verify(rows):
    baselines, edited, matched, donor = {}, [], [], []
    for row, (item, digest) in zip(rows, recipes(), strict=True):
        ensure(row['decoded'] == digest, 'Changed delivery order')
        key = tuple(item['spec']), item['target']
        ensure(baselines.setdefault(key, row['clean']) == row['clean'], 'Changed clean sample')
        edited.append(row['edited'])
        matched.append(row['clean'])
        donor.append(OFFSETS.index(item['offset']))
    ensure(len(baselines) == 44 and len(rows) == 176, 'Missing controls')
    clean, paired, mixed = map(np.array, (list(baselines.values()), matched, edited))
    for x in (clean, paired, mixed):
        ensure(x.shape[1:] == (4, 3, 2) and np.isfinite(x).all(), 'Invalid scores')
    result = {}
    for k, region in enumerate(REGIONS):
        for t, signal in enumerate(('center', 'excess')):
            ids = np.arange(len(donor))
            improved = mixed[ids, donor, k, t] > paired[ids, donor, k, t]
            # Each edited trial is ranked against each distinct clean trial.
            # A tie counts half. This is separation, not accuracy at a cutoff.
            before = clean[:, :, k, t].max(axis=1)
            after = mixed[:, :, k, t].max(axis=1)
            diff = after[:, None] - before[None, :]
            result[region, signal] = dict(paired=int(improved.sum()),
                                          ranking=round(float((diff > 0).mean()+.5*(diff == 0).mean()), 6))
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('out', 'cache'):
        p.add_argument('--'+name, type=Path)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    if args.out:
        ensure(args.cache and args.floor_gib >= 0, 'Missing inputs')
        generate(args)
    rows = lines(args.out or SAVED)
    for key, totals in verify(rows).items():
        print(key, totals)
    if args.out:
        ensure(rows == lines(SAVED), 'Changed projections')
