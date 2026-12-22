# SPDX-License-Identifier: LGPL-2.1-or-later
"""Freeze case membership and count comparable results on the same frame targets."""
from collections import Counter, defaultdict
from pathlib import Path
from hashlib import sha256
import argparse
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from field_check import (fixtures, read, SAVED, category, ensure, bench, checked_pairs,
                         validate_truth, unpack, verify, FIELDS, count)
from score import ceiling

SCOPE = HERE/'release-scope.json'
HISTORY = HERE/'field-progress.json'


def scope(rows):
    pinned = {}
    for name, r in sorted(rows.items()):
        fixed = {k: r[k] for k in (*FIELDS, 'unique')}
        data = json.dumps(fixed, sort_keys=True, separators=(',', ':')).encode()
        truth = validate_truth(r)
        pinned[name] = dict(split=r['split'], group=category(r['case']), targets=len(truth),
                            ceiling=ceiling(truth), sha256=sha256(data).hexdigest())
    return pinned


def measure(rows):
    old = read(HERE/'v50.json')['cases']
    current = read(SAVED)
    ensure(verify(rows, current['cases']) == current['summary'], 'Incorrect field ledger')
    totals = defaultdict(Counter)
    for n, r in rows.items():
        good = validate_truth(r)
        target = {j for i, j in good}
        ensure(len(target) == len(good), 'Duplicate target')
        beta = checked_pairs(r, r['beta2']['pairs'])
        for tag, pairs in [('beta2', beta), ('v50', unpack(r, old[n])[1]),
                           ('fields2', unpack(r, current['cases'][n])[1])]:
            stats = count(r, pairs)
            wrong = sum(j in target for i, j in pairs-good)
            extra = sum(j not in target for i, j in pairs)
            ensure(wrong + extra == stats['accepted']-stats['correct'], 'Classification drift')
            entry = dict(cases=1, target_cases=stats['targets'], empty=stats['empty'],
                         complete=stats['perfect'], eligible=len(good), ceiling=ceiling(good),
                         correct=stats['correct'], wrong=wrong, unanswered=stats['missed']-wrong,
                         excluded=len(r['lineage'])-len(target), extra=extra,
                         gained=len((pairs-beta) & good), lost=len((beta-pairs) & good))
            for group in ('all', category(r['case']), 'source/'+r['source'], 'recipe/'+r['case']):
                totals['/'.join((r['split'], tag, group))].update(entry)
    return dict(totals)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--save', action='store_true')
    args = p.parse_args()
    rows = fixtures()
    frozen = scope(rows)
    if args.save and not SCOPE.exists():
        bench.put(SCOPE, frozen)
    ensure(frozen == read(SCOPE), 'Do not change the release cohort')
    totals = measure(rows)
    if args.save:
        bench.put(HISTORY, totals)
    ensure(totals == read(HISTORY), 'Progress mismatch')
    for k, v in sorted(totals.items()):
        if k.endswith('/all'):
            print(k, dict(v))
