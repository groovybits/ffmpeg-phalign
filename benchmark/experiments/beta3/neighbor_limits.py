# SPDX-License-Identifier: LGPL-2.1-or-later
"""Test which of 44 withheld clean neighbors have a byte-identical AVC alternative."""
from collections import Counter
from hashlib import sha256
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from same_delivery import FOLLOWERS, blend, ensure, encode, lines, m, reference
from joint_probes import positions

SAVED = HERE/'neighbor-limits.jsonl'


def targets():
    for kind, row in lines(HERE/'v48-probes.jsonl'):
        if kind not in ('gop', 'challenge') or row['title'] != 'mobile':
            continue
        edited = row.get('edits', row.get('edited'))
        clean = positions(row['v48']['removed']) - set(edited)
        if not clean:
            continue
        ensure(edited == [j-1 for j in FOLLOWERS] and clean <= set(FOLLOWERS), 'Unexpected edits')
        spec = row['spec'] if kind == 'challenge' else [row[k] for k in ('period', 'crf', 'bframes')]
        for target in sorted(clean):
            yield dict(spec=spec, target=target, decoded=row['decoded'])


def trials():
    for item in targets():
        for parts in (4, 2, 1):
            for offset in (-1, 1, -2, 2):
                yield dict(item, offset=offset, parts_per_400=parts)


def elementary(b, spec):
    gop, crf, bf = spec
    return m.ff(*m.raw_input(m.CLOCK), '-an', '-threads', '1', '-c:v', 'libx264',
                '-preset', 'veryfast', '-crf', str(crf), '-x264-params',
                f'keyint={gop}:scenecut=0:bframes={bf}:threads=1', '-f', 'h264', '-',
                data=b''.join(b))


def generate(args):
    root = args.out.resolve().parent
    floor = args.floor_gib * 2**30
    m.room(root, floor)
    a = reference('mobile', args.cache, root, floor)
    b = list(a)
    for i in FOLLOWERS:
        b[i-1] = m.mix(a[i-1], a[i], 12)
    with args.out.open('x') as out:
        for spec, recipes in groupby(trials(), key=lambda r: r['spec']):
            payload = elementary(b, spec)
            baseline = None
            for r in recipes:
                m.room(root, floor)
                i, off, amount = r['target'], r['offset'], r['parts_per_400']
                if baseline is None:
                    with TemporaryDirectory(dir=root) as d:
                        base = dict(r, parts_per_400=0, offset=0, changed_samples=0)
                        baseline = encode(Path(d), a, base)
                    ensure(baseline[0] == b''.join(b), 'Incorrect baseline')
                other = b.copy()
                other[i] = blend(a[i], a[i+off], amount)
                n = sum(x != y for x, y in zip(a[i], other[i], strict=True))
                test = elementary(other, spec) if n else None
                # Same elementary output alone is insufficient. Regenerate the
                # original container recipe and verify clocks and decoded bytes.
                twin = False
                if n and payload == test:
                    with TemporaryDirectory(dir=root) as d:
                        changed = encode(Path(d), a, dict(r, changed_samples=n))
                    ensure(changed[0] != baseline[0] and changed[1:] == baseline[1:],
                           'AVC, clock or samples differed on remux')
                    twin = True
                record = dict(r, changed_samples=n, identical=twin,
                              raw_avc=sha256(payload).hexdigest(),
                              alternate_avc=sha256(test).hexdigest() if n else None,
                              container_avc=sha256(baseline[1]).hexdigest())
                print(json.dumps(record, separators=(',', ':')), file=out, flush=True)


def verify(rows):
    seen, twins, by_spec = set(), set(), Counter()
    count = Counter()
    fingerprints = {}
    for row, recipe in zip(rows, trials(), strict=True):
        ensure(all(row[k] == v for k, v in recipe.items()), 'Unexpected trial')
        spec = tuple(row['spec'])
        baseline = row['raw_avc'], row['container_avc']
        ensure(fingerprints.setdefault(spec, baseline) == baseline, 'Baseline video changed')
        key = spec, row['target']
        seen.add(key)
        n = row['changed_samples']
        ensure(0 <= n <= m.SIZE and bool(n) == bool(row['alternate_avc']), 'Invalid source change')
        ensure(row['identical'] == (row['raw_avc'] == row['alternate_avc']), 'Different video')
        weight = row['parts_per_400']
        count[weight, 'changed' if n else 'rounded away'] += 1
        if row['identical']:
            twins.add(key)
            by_spec[spec] += 1
            count[weight, 'same'] += 1
    ensure(len(seen) == 44 and len(rows) == 528, 'Changed target count')
    print('Alternate histories by strength in parts per 400', dict(count))
    print('Byte-identical encodes by setting', dict(by_spec))
    print('Distinct clean targets with alternatives', len(twins), 'of', len(seen))
    print('No alternatives observed', sorted(seen-twins))
    return twins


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
    verify(rows)
    if SAVED.exists() and args.out:
        ensure(rows == lines(SAVED), 'Changed alternatives')
