# SPDX-License-Identifier: LGPL-2.1-or-later
"""Measure the effect of a single one-percent donor on earlier and later decisions."""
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
import neighbor_limits as limits
from neighbor_visibility import SAVED, different, decode
from neighbor_limits import FOLLOWERS, elementary, lines, ensure, m, reference
from joint_probes import delta, positions
from pool_probes import execute

FORWARD = [j-1 for j in FOLLOWERS]


def recipes():
    inputs = lines(limits.SAVED)
    observations = lines(SAVED)
    for item, row in zip(different(inputs), observations, strict=True):
        ensure(item['alternate_avc'] == row['variant'], 'Unexpected input')
        if item['parts_per_400'] == 4:
            yield item, row['decoded']


def baselines():
    old = {}
    for group, row in lines(limits.HERE/'v48-probes.jsonl'):
        if group not in ('gop', 'challenge') or row['title'] != 'mobile':
            continue
        if FORWARD != row.get('edits', row.get('edited')):
            continue
        spec = tuple(row.get('spec', [])) or (row['period'], row['crf'], row['bframes'])
        ensure(spec not in old, 'Duplicate reference')
        old[spec] = row['v48']
    return old


def changes(before, after, j):
    old, new = positions(before['pairs']), positions(after['pairs'])
    seen = old | positions(before['removed'])
    still = new | positions(after['removed'])
    ensure(j in seen - old, 'Not a withheld clean position')
    return [(i, i in new, i in seen & still) for i in sorted((old ^ new) - {j})]


def generate(args):
    root = args.out.resolve().parent
    floor = args.floor_gib * 2**30
    tools = [(args.build/name).resolve(strict=True) for name in ('framealign', 'ffmpeg')]
    digests = [m.sha(p) for p in tools]
    m.room(root, floor)
    a = reference('mobile', args.cache, root, floor)
    b = list(a)
    for j in FOLLOWERS:
        b[j-1] = m.mix(a[j-1], a[j], 12)
    old = baselines()
    previous = None
    with args.out.open('x') as output, args.impact.open('x') as log:
        for n, (item, digest) in enumerate(recipes()):
            m.room(root, floor)
            spec = tuple(item['spec'])
            gop, crf, bf = spec
            j, off = item['target'], item['offset']
            if previous != spec:
                base = decode(elementary(b, spec))
                ensure(sha256(base).hexdigest() == item['decoded'][1], 'Wrong control delivery')
                previous = spec
            truth = [[i] for i in range(m.N)]
            for i in FORWARD:
                truth[i].append(i+1)
            truth[j].append(j+off)
            test = b.copy()
            test[j] = m.mix(a[j], a[j+off], 1)
            ensure(test[j] != a[j], 'Invisible edit')
            with TemporaryDirectory(dir=root) as folder:
                tmp = Path(folder)
                files = [tmp/'a.mkv', tmp/'b.mkv']
                m.encode(a, m.CLOCK, files[0], 'identity')
                m.ff(*m.raw_input(m.CLOCK), '-an', '-threads', '1', '-c:v', 'libx264',
                     '-preset', 'veryfast', '-crf', str(crf), '-x264-params',
                     f'keyint={gop}:scenecut=0:bframes={bf}:threads=1', files[1], data=b''.join(test))
                raw = [m.decode(f, m.N) for f in files]
                data = b''.join(raw[1])
                ensure(raw[0] == a and sha256(data).hexdigest() == digest, 'Different video')
                result = execute(tools, files, raw, tmp, truth)
                row = dict(spec=spec, target=j, offset=off, decoded=digest, result=result)
                print(json.dumps(row, separators=(',', ':')), file=output, flush=True)
                changed = (np.frombuffer(data, np.uint8).reshape(base.shape) != base).any(axis=1)
                for i, added, common in changes(old[spec], result, j):
                    entry = dict(trial=n, target=j, i=i, clean=i not in FORWARD, add=added, pre=common,
                                 same=not changed[i], local=not changed[max(i-1, 0):i+2].any(),
                                 distance=abs(i-j))
                    print(json.dumps(entry, separators=(',', ':')), file=log, flush=True)
    ensure(digests == [m.sha(p) for p in tools], 'Build changed')


def verify(rows, impact):
    old = baselines()
    twins = {(tuple(r['spec']), r['target']) for r in lines(limits.SAVED) if r['identical']}
    ensure(len(rows) == 176 and len(twins) == 24, 'Incomplete experiment')
    effects = iter(impact)
    counts, movement = {}, {}
    for n, (row, (item, digest)) in enumerate(zip(rows, recipes(), strict=True)):
        ensure(row['decoded'] == digest and all(row[k] == item[k] for k in ('spec', 'target', 'offset')),
               'Incorrect isolated donor')
        result = row['result']
        j, spec = row['target'], tuple(row['spec'])
        delta(result, result, FORWARD + [j])
        admitted = j in positions(result['pairs'])
        excluded = j in positions(result['removed'])
        other = changes(old[spec], result, j)
        times = [i for i, _, _ in other]
        s = result['stats']
        for group in ('all', 'donor ' + str(row['offset']),
                      'alternative' if (spec, j) in twins else 'other'):
            counts.setdefault(group, Counter()).update(
                cases=1, admitted=int(admitted), excluded=int(excluded),
                correct=s['correct'], eligible=s['eligible'], wrong=s['mixed_accepted'],
                accepted=s['accepted'], affected=int(bool(times)),
                earlier=int(any(i < j for i in times)), later=int(any(i > j for i in times)))
        for i, added, common in other:
            actual = next(effects, None)
            fields = dict(trial=n, target=j, i=i, clean=i not in FORWARD, add=added, pre=common,
                          distance=abs(i-j))
            ensure(actual is not None and all(actual[k] == v for k, v in fields.items()),
                   'Decision changed')
            ensure(all(type(actual[k]) is bool for k in ('same', 'local')) and
                   (not actual['local'] or actual['same']) and (abs(i-j) > 1 or not actual['local']),
                   'Invalid local agreement')
            key = ('clean' if fields['clean'] else 'mixed') + (' added' if added else ' removed')
            movement.setdefault(key, Counter()).update(changes=1, pre=int(common),
                                                      same=int(actual['same']), local=int(actual['local']))
    ensure(next(effects, None) is None, 'Extra change')
    return counts, movement


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('out', 'impact', 'cache', 'build'):
        p.add_argument('--'+name, type=Path)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    if args.out:
        ensure(args.cache and args.build and args.impact and args.floor_gib >= 0, 'Missing inputs')
        generate(args)
    elif args.cache or args.impact or args.build:
        p.error('--out and --impact are required for a new run')
    saved = HERE/'isolated-v48.jsonl'
    impact = HERE/'isolated-impact.jsonl'
    records = lines(args.out or saved)
    details = lines(args.impact or impact)
    for group in verify(records, details):
        for key, counts in group.items():
            print(key, dict(counts))
    if args.out:
        ensure(records == lines(saved) and details == lines(impact), 'Different decisions or locality')
