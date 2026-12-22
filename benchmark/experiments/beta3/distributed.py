# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare v49 maps and clocks with the v48 research pair, including all 178 controls."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import joint
import joint_probes as probes
from joint import bench, blends, ensure, m, read
from joint_probes import lines

BASE = 'de3fab352ebd4a6cbfcd947a51bda53b0b3f9ba56bccbef185d423372c219773'
PROBES = '3e9c05fea42dc96edc36e43c6ae8e9929ac14e8895f731b2b6efa5558f779225'
SAVED = HERE/'v49.json'
CONTROLS = HERE/'v49-probes.jsonl'


def fixed(root=None, save=False):
    rows, v47 = joint.baseline()
    source = joint.HERE/'v48.json'
    ensure(m.sha(source) == BASE, 'v48 evidence changed')
    v48 = read(source)['cases']
    joint.verify(rows, v47, v48)
    if root:
        current = blends.collect(root, rows)
        current['v48_sha256'] = BASE
        current['totals'] = joint.verify(rows, v48, current['cases'])
        if save:
            bench.put(SAVED, current)
    saved = read(SAVED)
    ensure(saved['v48_sha256'] == BASE, 'Wrong baseline')
    totals = joint.verify(rows, v48, saved['cases'])
    ensure(totals == saved['totals'], 'Incorrect v49 counts')
    for row in rows:
        key = row['source'] + '.' + row['case']
        new = saved['cases'][key]
        if root:
            ensure(new['sha256'] == current['cases'][key]['sha256'], 'Changed trace ' + key)
        if v48[key]['sha256'] != new['sha256']:
            old_pairs = joint.unpack(row, v48[key])[1]
            pairs = joint.unpack(row, new)[1]
            print(key, 'withheld', sorted(old_pairs-pairs), 'added', sorted(pairs-old_pairs))
    return {key: totals[key] for key in ('evaluation', 'development')}


def compare_all(rows):
    ensure(m.sha(probes.SAVED) == PROBES, 'v48 controls changed')
    old = lines(probes.SAVED)
    probes.verify(old)
    total = {}
    moving = iter(group for group, _, _ in probes.moving_controls.cases())
    for (kind, previous), (label, row), (_, inputs, ids, _) in zip(
            old, rows, probes.baseline(), strict=True):
        ensure(label == kind and {k: v for k, v in row.items() if k != 'v49'} == inputs,
               'Control changed')
        group = inputs.get('group', kind)
        if kind == 'moving':
            group = 'interruption' if next(moving) == 'original' else 'later_motion'
        change = probes.delta(previous['v48'], row['v49'], ids)
        total.setdefault(group, Counter()).update(change)
    return total


def controls(args):
    if args.build:
        ensure(args.cache and args.out and args.floor_gib >= 0, 'Missing inputs')
        # Reuse the original runner in its single current-build slot.
        ensure(not args.out.exists(), 'Choose a fresh output file')
        with TemporaryDirectory(dir=args.out.parent) as temp:
            raw = Path(temp)/'probes.jsonl'
            probes.generate(SimpleNamespace(v48=args.build, cache=args.cache, out=raw,
                                            floor_gib=args.floor_gib))
            data = lines(raw)
        for _, item in data:
            item['v49'] = item.pop('v48')
        totals = compare_all(data)
        targets = [args.out, CONTROLS] if args.save else [args.out]
        for path in targets:
            with path.open('x') as output:
                for record in data:
                    print(json.dumps(record, separators=(',', ':')), file=output)
        ensure(data == lines(CONTROLS), 'Changed control replay')
        return totals
    return compare_all(lines(CONTROLS))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('run', 'cache', 'build', 'out'):
        p.add_argument('--'+name, type=Path)
    p.add_argument('--floor-gib', type=int, default=16)
    p.add_argument('--save', action='store_true', help='Create a new versioned ledger once')
    args = p.parse_args()
    if args.save and not (args.run or args.build):
        p.error('--save requires --run or --build')
    if args.run or not args.build:
        for name, counts in fixed(args.run, args.save).items():
            print(name, dict(counts))
    if args.build or not args.run:
        for name, counts in controls(args).items():
            print(name, dict(counts))
