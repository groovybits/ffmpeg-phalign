# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check both v50 interfaces against each v49 pair on the fixed benchmark and 178 controls."""
import argparse
from collections import Counter
from pathlib import Path
import json
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import distributed as previous
from distributed import joint, probes, m, bench, blends, read, lines, ensure

BASE = '87bb3f3791deacca471ee15929fbfe6726d2c1769ae7e2a82e07307fd48307ba'
CONTROLS = 'a144e2ff4a889272666aaefa3a07d0edf5d489eba85f64060936f1e048f17c64'
SAVED = HERE/'v50.json'
EXTRA = HERE/'v50-probes.jsonl'


def check_fixed(run=None, save=False):
    ensure(m.sha(previous.SAVED) == BASE, 'Baseline changed')
    previous.fixed()
    rows, _ = joint.baseline()
    old = read(previous.SAVED)['cases']
    if run:
        actual = blends.collect(run, rows)
        totals = joint.verify(rows, old, actual['cases'])
        if save:
            ensure(not SAVED.exists(), 'Ledger exists')
            bench.put(SAVED, dict(actual, totals=totals, v49_sha256=BASE))
    result = read(SAVED)
    totals = joint.verify(rows, old, result['cases'])
    ensure(result['v49_sha256'] == BASE and result['totals'] == totals, 'Counts changed')
    changed = {}
    for row in rows:
        key = row['source']+'.'+row['case']
        after = result['cases'][key]
        if run:
            ensure(after['sha256'] == actual['cases'][key]['sha256'], 'Trace changed '+key)
        if old[key]['sha256'] != after['sha256']:
            before = joint.unpack(row, old[key])[1]
            kept = joint.unpack(row, after)[1]
            changed[key] = (sorted(before-kept), sorted(kept-before))
    return changed, {s: totals[s] for s in ('evaluation', 'development')}


def check_probes(rows):
    ensure(m.sha(previous.CONTROLS) == CONTROLS, 'Changed v49 controls')
    saved = lines(previous.CONTROLS)
    previous.compare_all(saved)
    groups = {}
    for (kind, old), (label, row), (_, inputs, ids, _) in zip(
            saved, rows, probes.baseline(), strict=True):
        ensure(kind == label and {k: v for k, v in row.items() if k != 'v50'} == inputs,
               'Changed input')
        group = inputs.get('group', kind)
        groups.setdefault(group, Counter()).update(probes.delta(old['v49'], row['v50'], ids))
    return groups


def run_probes(args):
    ensure(args.cache and args.out and not args.out.exists() and args.floor_gib >= 0,
           'Specify a cache, a fresh output path and a valid floor')
    with TemporaryDirectory(dir=args.out.parent) as folder:
        tmp = Path(folder)/'records.jsonl'
        probes.generate(SimpleNamespace(v48=args.build, out=tmp, cache=args.cache,
                                        floor_gib=args.floor_gib))
        rows = lines(tmp)
    for _, row in rows:
        row['v50'] = row.pop('v48')
    check_probes(rows)
    for path in ([args.out, EXTRA] if args.save else [args.out]):
        with path.open('x') as output:
            for item in rows:
                print(json.dumps(item, separators=(',', ':')), file=output)
    ensure(rows == lines(EXTRA), 'Changed control run')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('build', 'cache', 'out', 'run'):
        p.add_argument('--'+name, type=Path)
    p.add_argument('--floor-gib', type=int, default=16)
    p.add_argument('--save', action='store_true', help='Record new ledgers once')
    args = p.parse_args()
    if args.save and not (args.build or args.run):
        p.error('Nothing to save')
    if args.run or not args.build:
        changes, totals = check_fixed(args.run, args.save)
        print('Removed and added', changes)
        for name, value in totals.items():
            print(name, dict(value))
    if args.build:
        run_probes(args)
    if args.build or not args.run:
        for name, value in check_probes(lines(EXTRA)).items():
            print(name, dict(value))
