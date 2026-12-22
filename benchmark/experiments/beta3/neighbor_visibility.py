# SPDX-License-Identifier: LGPL-2.1-or-later
"""For different AVC payloads, measure where decoded differences actually survived."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from itertools import groupby
import argparse
import json
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import neighbor_limits as limits
from neighbor_limits import FOLLOWERS, blend, elementary, ensure, lines, m, reference

SAVED = HERE/'neighbor-visibility.jsonl'


def decode(payload):
    raw = m.ff('-f', 'h264', '-i', 'pipe:0', '-an', '-pix_fmt', 'yuv420p', '-fps_mode',
               'passthrough', '-threads', '1', '-f', 'rawvideo', '-', data=payload)
    return np.frombuffer(raw, np.uint8).reshape(m.N, m.SIZE)


def generate(args, cases):
    root = args.out.resolve().parent
    floor = args.floor_gib * 2**30
    m.room(root, floor)
    a = reference('mobile', args.cache, root, floor)
    b = list(a)
    for i in FOLLOWERS:
        b[i-1] = m.mix(a[i-1], a[i], 12)
    with args.out.open('x') as out:
        for spec, series in groupby(cases, key=lambda r: r['spec']):
            original = elementary(b, spec)
            base = decode(original)
            for r in series:
                m.room(root, floor)
                ensure(sha256(original).hexdigest() == r['raw_avc'] and
                       sha256(base).hexdigest() == r['decoded'][1], 'Wrong baseline')
                i = r['target']
                other = b.copy()
                other[i] = blend(a[i], a[i+r['offset']], r['parts_per_400'])
                payload = elementary(other, spec)
                ensure(sha256(payload).hexdigest() == r['alternate_avc'], 'Different AVC')
                test = decode(payload)
                mask = test != base
                positions = np.flatnonzero(mask.any(axis=1))
                row = dict(variant=r['alternate_avc'], decoded=sha256(test).hexdigest(),
                           frames=len(positions), earlier=int((positions < i).sum()),
                           later=int((positions > i).sum()), luma=int(mask[i, :256*144].sum()),
                           chroma=int(mask[i, 256*144:].sum()))
                print(json.dumps(row, separators=(',', ':')), file=out, flush=True)


def verify(rows, cases):
    stats, missing = {}, set()
    for row, r in zip(rows, cases, strict=True):
        at = bool(row['luma'] + row['chroma'])
        before, after, i = row['earlier'], row['later'], r['target']
        ensure(row['variant'] == r['alternate_avc'] and 0 <= before <= i and
               0 <= after < m.N-i and 0 <= row['luma'] <= 256*144 and 0 <= row['chroma'] <= 256*72
               and row['frames'] == before + after + int(at) and
               (row['decoded'] == r['decoded'][1]) == (not row['frames']), 'Changed visibility')
        stat = stats.setdefault(r['parts_per_400'], Counter())
        stat.update(cases=1, same_all=int(not row['frames']), same_center=int(not at),
                    earlier=int(before > 0), later=int(after > 0), luma=int(row['luma'] > 0))
        if not at:
            missing.add((tuple(r['spec']), i))
    for key, stat in stats.items():
        print(key/4, '%', dict(stat))
    return missing


def different(rows):
    return [r for r in rows if r['changed_samples'] and not r['identical']]


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('out', 'cache'):
        p.add_argument('--'+name, type=Path)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    source = lines(limits.SAVED)
    twins = limits.verify(source)
    cases = different(source)
    if args.out:
        ensure(args.cache and args.floor_gib >= 0, 'Missing inputs')
        generate(args, cases)
    rows = lines(args.out or SAVED)
    missing = verify(rows, cases)
    print('Additional targets with an unchanged center', sorted(missing - twins))
    if SAVED.exists() and args.out:
        ensure(rows == lines(SAVED), 'Changed results')
