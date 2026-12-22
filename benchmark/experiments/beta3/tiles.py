# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare the compiled whole-frame and moving-tile maps on every frozen input."""
import argparse
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import blends
from blends import bench, candidate, ensure, m, read, read_lines


def baseline():
    rows = read_lines(HERE/'maps.jsonl')
    prior = read(HERE/'v43.json')
    old = read(HERE/'v44.json')
    ensure(m.sha(HERE/'maps.jsonl') == read(HERE/'summary.json')['sha256'], 'Ledger changed')
    ensure(old['v43_sha256'] == m.sha(HERE/'v43.json'), 'Wrong v43')
    ensure(candidate.verify(rows,prior['cases']) == prior['totals'], 'v43 drift')
    ensure(blends.verify(rows,prior['cases'],old['cases']) == old['totals'], 'v44 drift')
    return rows, old['cases']


def verify(rows, before, data):
    ensure(data['v44_sha256'] == m.sha(HERE/'v44.json'), 'Wrong baseline')
    totals = blends.verify(rows,before,data['cases'])
    ensure(data['totals'] == totals, 'Totals changed')
    for row in rows:
        name = row['source']+'.'+row['case']
        if before[name]['sha256'] != data['cases'][name]['sha256']:
            old,new = [blends.unpack(row,runs[name])[1] for runs in (before,data['cases'])]
            print(name, 'additional exclusions', sorted(old-new))
    blends.report(totals)
    signals = read(HERE/'residuals.json')
    reasons = Counter()
    for row in rows:
        if row['case'] != 'weak_mix' or row['split'] != 'evaluation':
            continue
        key = row['source']+'.weak_mix'
        _, pairs = blends.unpack(row,data['cases'][key])
        accepted = blends.classify(row,pairs)['mixed_accepted']
        subset = Counter(signals[key][str(i)][1] for i,j in accepted if i == j)
        ensure(sum(subset.values()) == len(accepted), 'Unexpected blend timing')
        if subset:
            print(key, 'whole-frame diagnostics',dict(subset))
        reasons.update(subset)
    ensure(sum(reasons.values()) == totals['evaluation']['mixed_accepted'], 'Missing blend')
    print('Evaluation blends remaining by first whole-picture check',dict(reasons))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path,help='Directory created by replay.py')
    parser.add_argument('--save',action='store_true',help='Write the first verified result')
    args = parser.parse_args()
    if args.save and not args.run:
        parser.error('--save requires a complete run')
    path = HERE/'v45.json'
    rows, before = baseline()
    if args.run:
        actual = blends.collect(args.run,rows)
        actual['v44_sha256'] = m.sha(HERE/'v44.json')
        actual['totals'] = blends.verify(rows,before,actual['cases'])
        if args.save:
            bench.put(path,actual)
        elif not path.exists():
            verify(rows,before,actual)
            return
    saved = read(path)
    verify(rows,before,saved)
    if args.run:
        for name, case in actual['cases'].items():
            ensure(case['sha256'] == saved['cases'][name]['sha256'], name+' changed')
        print('Verified all 397 local traces in both orders.')


if __name__ == '__main__':
    main()
