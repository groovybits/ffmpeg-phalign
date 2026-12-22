# SPDX-License-Identifier: LGPL-2.1-or-later
"""Verify the v48 shared matcher against each v47 coordinate in both input orders."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import blends
from blends import bench, classify, count, ensure, m, read, read_lines, unpack, validate_truth

BASELINE = '751037a77cc8fe1c9c1f692ff74a5746586c17be8b5c86c93f2e98fdbd1c81e8'
SAVED = HERE / 'v48.json'


def baseline():
    path = blends.HERE / 'v47.json'
    ledger = blends.HERE / 'maps.jsonl'
    ensure(m.sha(path) == BASELINE, 'Wrong v47 evidence')
    ensure(m.sha(ledger) == read(blends.HERE / 'summary.json')['sha256'], 'Edit maps changed')
    return read_lines(ledger), read(path)['cases']


def compare(row, old, new):
    name = row['source'] + '.' + row['case']
    unique = validate_truth(row)
    before, prior = unpack(row, old)
    after, pairs = unpack(row, new)
    mixed = classify(row, prior)['mixed_accepted']
    removed, added = prior - pairs, pairs - prior
    lost, added_other = removed & unique, added - unique
    ensure(not lost and not added_other,
           f'{name} lost clean {sorted(lost)}, added false {sorted(added_other)}')
    ensure(removed <= mixed, f'{name} removed a non-blend {sorted(removed - mixed)}')

    # Both an insertion and an exclusion can shift the output index. Verify
    # each retained distance by source coordinates, even at equal net counts.
    def retained(trace):
        return {tuple(p): d for p, d in zip(trace['pairs'], trace['distance'], strict=True)
                if tuple(p) in prior and tuple(p) in pairs}

    ensure(retained(before) == retained(after), name + ' retained distance changed')
    if not (added or removed):
        ensure(old['sha256'] == new['sha256'], name + ' unexplained trace change')
    stats = count(row, pairs)
    stats.update(blends_before=len(mixed), withheld=len(removed), gained=len(added),
                 lost=len(lost), added_other=len(added_other),
                 cli_us=sum(t[0] for t in new['cpu_us']), graph_us=sum(t[1] for t in new['cpu_us']))
    return stats


def verify(rows, baseline_cases, runs):
    names = {r['source'] + '.' + r['case'] for r in rows}
    ensure(len(rows) == len(names) == 397 and names == baseline_cases.keys() == runs.keys(),
           'Incomplete or changed benchmark')
    totals = defaultdict(Counter)
    for row in rows:
        name = row['source'] + '.' + row['case']
        stats = compare(row, baseline_cases[name], runs[name])
        split = row['split']
        for group in (split, split + '/' + row['track'], 'source/' + row['source'],
                      split + '/recipe/' + row['case']):
            totals[group].update(stats)
    return dict(totals)


def report(rows, before, data):
    ensure(data['v47_sha256'] == BASELINE, 'Wrong v47 baseline')
    totals = verify(rows, before, data['cases'])
    ensure(totals == data['totals'], 'Totals changed')
    for row in rows:
        name = row['source'] + '.' + row['case']
        old, new = before[name], data['cases'][name]
        if old['sha256'] != new['sha256']:
            prior, pairs = unpack(row, old)[1], unpack(row, new)[1]
            print(name, 'withheld', sorted(prior - pairs), 'gained', sorted(pairs - prior))
    for split in ('evaluation', 'development'):
        print(split, dict(totals[split]))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run', type=Path, help='Directory created by replay.py')
    p.add_argument('--save', action='store_true', help='Create the verified ledger once')
    p.add_argument('--ledger', type=Path, default=SAVED)
    args = p.parse_args()
    if args.save and not args.run:
        p.error('--save requires a complete run')
    rows, before = baseline()
    if args.run:
        actual = blends.collect(args.run, rows)
        actual['v47_sha256'] = BASELINE
        actual['totals'] = verify(rows, before, actual['cases'])
        if args.save:
            bench.put(args.ledger, actual)
        elif not args.ledger.exists():
            report(rows, before, actual)
            return
    saved = read(args.ledger)
    report(rows, before, saved)
    if args.run:
        # Local builds may have different digests and CPU costs.
        for key, case in actual['cases'].items():
            ensure(case['sha256'] == saved['cases'][key]['sha256'], key + ' trace drift')
        print('Verified all 397 v48 traces in both orders.')


if __name__ == '__main__':
    main()
