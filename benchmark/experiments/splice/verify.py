# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validate the saved coordinate ledgers and print totals without video files."""
import argparse
import json
from pathlib import Path
import audit
import challenge
from audit import ensure, m
from support import vote


def check(root, label):
    bus = label == 'bus'
    source = root / ('audit.json' if bus else 'challenge.json')
    report = json.loads(source.read_text())
    first = json.loads((root/'review.json').read_text()) if bus else report
    pooled = json.loads((root/f'{label}-support.json').read_text())
    rows, initial = report['cases'], first['cases' if bus else 'review']
    ensure(report['scope'] == 'CLI and FFmpeg in both orders', 'Unpaired maps')
    ensure(pooled['input_sha256'] == m.sha(source), 'Mismatched support report')
    if bus:
        ensure(first['audit_sha256'] == m.sha(source), 'Mismatched Bus report')
        audit.check_prior(rows)
    else:
        ensure(challenge.summary(rows, initial) == report['summary'], 'Crew count mismatch')
    totals = dict(cases=len(rows), clean_checked=0, errors_checked=0, lost=0,
                  across=0, deleted=0, intact=0, remaining=0)
    specs = audit.cases() if bus else challenge.cases()
    for spec, row, one, both in zip(specs, rows, initial, pooled['cases'], strict=True):
        title,h,mode,start,kernel = spec
        name = f'{title}.{h}.{mode}.{start}.{kernel or "default"}'
        ensure(name == row['name'] == one['name'] == both['name'], 'Wrong case')
        changed = None if mode == 'clean' else int(mode.split('.')[1])
        truth = {(i,j) for j,i in enumerate([*range(21),*range(26,48)]) if i != changed}
        pairs = set(map(tuple,row['accepted']))
        other = pairs-truth
        ensure(len(pairs) == len(row['accepted']) and len(truth) == row['eligible']
               and len(pairs & truth) == row['correct']
               and other == set(map(tuple,row['existing_other'])), 'Wrong pair counts')
        ensure(not other.intersection(map(tuple,row['regional'])), 'Error from recovery pass')
        for group, field in [(one,'tested'),(both,'candidates')]:
            flags, seen = set(), set()
            for test in group[field]:
                pair = tuple(test['pair'])
                ensure(pair in pairs and pair not in seen, 'Invalid review coordinate')
                seen.add(pair)
                if field == 'tested':
                    if test['flag']:
                        flags.add(pair)
                    continue
                decision = vote(test)
                ensure(decision == test['vote'], 'Inconsistent directional vote')
                if decision != 'abstain':
                    totals['errors_checked' if pair in other else 'clean_checked'] += 1
                if decision not in ('abstain','none'):
                    flags.add(pair)
                    if pair in other:
                        step = int(mode.split('.')[2])
                        expected = ('across' if abs(step) == 6 else
                                    'deleted' if (changed,step) in ((20,1),(26,-1)) else 'intact')
                        ensure(decision == expected, 'Direction disagrees with injected neighbor')
                        totals[decision] += 1
            for k, coords in [('lost',flags & truth), ('flagged_errors',flags & other),
                              ('remaining',other-flags)]:
                ensure(set(map(tuple,group[k])) == coords, 'Incorrect review result')
        totals['lost'] += len(both['lost'])
        totals['remaining'] += len(both['remaining'])
    print(label, 'original support', challenge.summary(rows,initial))
    print(label, 'pooled support', totals)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('results', nargs='?', type=Path, default=Path(__file__).resolve().parent)
    args = ap.parse_args()
    for label in ('bus','crew'):
        check(args.results, label)
