# SPDX-License-Identifier: LGPL-2.1-or-later
"""Can a faint donor survive near the apparent clean-frame recoveries?"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from nearby import FOLLOWERS, ensure, execute, lines, m, measure, positions, propose, reference, delta

SAVED = HERE/'v48-donors.jsonl'


def recipes():
    for spec, target in (((36, 26, 0), 55), ((24, 27, 0), 35), ((21, 27, 0), 55)):
        yield spec, target, 0, 0
        for offset in (-1, 1, -2, 2):
            for amount in (1, 2, 3, 4, 8):
                yield spec, target, offset, amount


def blend(a, b, amount):
    x, y = (np.frombuffer(p, np.uint8).astype(np.int32) for p in (a, b))
    return (((400-amount)*x + amount*y + 200)//400).astype(np.uint8).tobytes()


def generate(args):
    root = args.out.resolve().parent
    floor = args.floor_gib * 2**30
    tools = [(args.build/name).resolve(strict=True) for name in ('framealign', 'ffmpeg')]
    digests = [m.sha(p) for p in tools]
    m.room(root, floor)
    a = reference('mobile', args.cache, root, floor)
    with args.out.open('x') as out:
        for spec, target, offset, amount in recipes():
            m.room(root, floor)
            gop, crf, bf = spec
            b = list(a)
            truth = [[k] for k in range(m.N)]
            for j in FOLLOWERS:
                b[j-1] = m.mix(a[j-1], a[j], 12)
                truth[j-1].append(j)
            b[target] = blend(a[target], a[target+offset], amount)
            changes = sum(x != y for x, y in zip(a[target], b[target], strict=True))
            if changes:
                truth[target].append(target+offset)
            with TemporaryDirectory(dir=root) as d:
                tmp = Path(d)
                files = [tmp/'ref.mkv', tmp/'test.mkv']
                m.encode(a, m.CLOCK, files[0], 'identity')
                m.ff(*m.raw_input(m.CLOCK), '-an', '-threads', '1', '-c:v', 'libx264',
                     '-preset', 'veryfast', '-crf', str(crf), '-x264-params',
                     f'keyint={gop}:scenecut=0:bframes={bf}:threads=1', files[1], data=b''.join(b))
                raw = [m.decode(path, m.N) for path in files]
                ensure(raw[0] == a, 'Reference changed')
                signal = measure(raw)
                result = execute(tools, files, raw, tmp, truth)
                row = dict(spec=spec, target=target, offset=offset, parts_per_400=amount,
                           changed_samples=changes, signal=signal, result=result,
                           center=sha256(raw[1][target]).hexdigest(),
                           decoded=[sha256(b''.join(deck)).hexdigest() for deck in raw])
                print(json.dumps(row, separators=(',', ':')), file=out, flush=True)
    ensure(digests == [m.sha(p) for p in tools], 'Build changed')


def verify(rows):
    counts = Counter()
    for row, (spec, target, offset, amount) in zip(rows, recipes(), strict=True):
        ensure((tuple(row['spec']), row['target'], row['offset'], row['parts_per_400']) ==
               (spec, target, offset, amount), 'Recipe drift')
        if not amount:
            base = row
        changed = row['changed_samples']
        ensure(0 <= changed <= 256*216 and (amount or not changed), 'Invalid change count')
        item = row['result']
        delta(item, item, [i-1 for i in FOLLOWERS] + ([target] if changed else []))
        ids = set(propose(row['signal'])) & positions(item['removed'])
        counts['records'] += 1
        if not amount:
            counts['baseline'] += int(target in ids)
        elif not changed:
            counts['invisible'] += 1
        else:
            counts['changed'] += 1
            counts['same_center'] += int(base['center'] == row['center'])
            counts['same_all'] += int(base['decoded'] == row['decoded'])
            if target in ids:
                counts['false'] += 1
                print('Would accept', spec, target, offset, amount/4, '%', changed, 'changed samples')
    return counts


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('out', 'build', 'cache', 'check'):
        p.add_argument('--'+name, type=Path)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    if args.out:
        ensure(args.cache and args.build and not args.check and args.floor_gib >= 0, 'Missing inputs')
        generate(args)
    elif args.build or args.cache:
        p.error('--out is required to run the matcher')
    rows = lines(args.out or args.check or SAVED)
    print(dict(verify(rows)))
    if SAVED.exists() and (args.out or args.check):
        ensure(rows == lines(SAVED), 'Changed results')
