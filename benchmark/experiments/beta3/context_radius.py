# SPDX-License-Identifier: LGPL-2.1-or-later
"""How far away is the nearest observable change when a local triplet is untouched?"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
import json
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from isolated_donors import (FORWARD, baselines, decode, elementary, ensure, lines, m,
                             positions, recipes, reference, verify as validate_changes)

SAVED = HERE/'context-radius.jsonl'


def trials():
    changes = lines(HERE/'isolated-impact.jsonl')
    rows = lines(HERE/'isolated-v48.jsonl')
    validate_changes(rows, changes)
    for n, (row, (item, digest)) in enumerate(zip(rows, recipes(), strict=True)):
        selected = [x['i'] for x in changes if x['trial'] == n and x['local']]
        if selected:
            yield n, row, item, digest, selected


def generate(args):
    root = args.out.resolve().parent
    floor = args.floor_gib * 2**30
    m.room(root, floor)
    a = reference('mobile', args.cache, root, floor)
    b = list(a)
    for j in FORWARD:
        b[j] = m.mix(a[j], a[j+1], 12)
    previous = None
    with args.out.open('x') as stream:
        for n, row, item, digest, selected in trials():
            j, k, spec = row['target'], row['offset'], row['spec']
            m.room(root, floor)
            if previous != spec:
                base = decode(elementary(b, spec))
                ensure(sha256(base).hexdigest() == item['decoded'][1], 'Control changed')
                previous = spec
            modified = b.copy()
            modified[j] = m.mix(a[j], a[j+k], 1)
            actual = decode(elementary(modified, spec))
            ensure(sha256(actual).hexdigest() == digest, 'Delivery changed')
            mask = actual != base
            full = np.flatnonzero(mask.any(axis=1)).tolist()
            luma = np.flatnonzero(mask[:, :256*144].any(axis=1)).tolist()
            record = dict(trial=n, changed=full, luma=luma, centers=selected)
            print(json.dumps(record, separators=(',', ':')), file=stream, flush=True)


def verify(records):
    controls = baselines()
    counts = Counter()
    edges = []
    for obs, (n, row, item, digest, selected) in zip(records, trials(), strict=True):
        baseline = controls[tuple(row['spec'])]
        ensure(obs['trial'] == n and obs['centers'] == selected, 'Wrong centers')
        full, luma = obs['changed'], obs['luma']
        ensure(sorted(set(full)) == full and sorted(set(luma)) == luma and
               set(luma) <= set(full) <= set(range(m.N)) and row['target'] in luma,
               'Inconsistent sample masks')
        def reviewed(data):
            return positions(data['pairs']) | positions(data['removed'])
        map_change = reviewed(baseline) ^ reviewed(row['result'])
        for i in selected:
            nearest = min(abs(i-k) for k in full)
            ensure(nearest >= 2, 'Triplet changed')
            local_map = min((abs(i-k) for k in map_change), default=m.N)
            visible = min(local_map, min(abs(i-k) for k in luma))
            counts['total'] += 1
            for radius in (2, 5, 10, 20, 40, 84):
                counts[radius] += int(visible > radius)
            edges.append((visible, n, i, nearest))
    return counts, max(edges)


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
    print(verify(rows))
    if args.out and SAVED.exists():
        ensure(rows == lines(SAVED), 'Different sample masks')
