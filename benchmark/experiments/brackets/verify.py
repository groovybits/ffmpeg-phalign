# SPDX-License-Identifier: LGPL-2.1-or-later
"""Verify both sets of maps, count exact losses and compare two offline votes."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from experiments.ticker.verify import GOLD, check, inspect, read


def rows(path, scope):
    raw = json.loads(path.read_text())
    check(raw['scope'] == scope, 'Wrong scope')
    table = {(r['file'],r['name'],r['dose']):r for r in raw['cases']}
    check(len(table) == len(raw['cases']), 'Duplicate comparisons')
    return table


def validate(r, gold):
    pairs = list(map(tuple,r['pairs']))
    check(all(0 <= i < 48 and 0 <= j < 43 for i,j in pairs), 'Out of bounds')
    check(all(a < c and b < d for (a,b),(c,d) in zip(pairs,pairs[1:])), 'Order')
    check(sorted(set(pairs)-gold) == list(map(tuple,r['wrong'])), 'Error labels')
    return set(pairs)


def verify(root):
    current = rows(root/'results.json', 'CLI and FFmpeg in both orders, offline projection only')
    prior = rows(root/'prior.json', 'v33 in both orders and v36 CLI attribution')
    data = {pct:Counter() for pct in (0,1,4,8)}
    for file in ('candidate.json','candidate-fresh.json'):
        source = read(HERE.parent/'program/v36'/file, 'fresh' in file)
        for name, baseline in source.items():
            if not baseline['eligible'] or not name.endswith('.different'):
                continue
            hits, errors = inspect(baseline)
            check(not errors, 'Unexpected control errors')
            holes = {p for p in GOLD-hits if all((p[0]+d,p[1]+d) in hits for d in (-1,1))}
            if not holes:
                continue
            for dose in (0,-1,1,-4,4,-8,8):
                key = file,name,dose
                r = current.pop(key)
                m = data[abs(dose)]
                check(r['streams'][0] == baseline['streams'][0] and len(r['streams']) == 2
                      and re.fullmatch('[0-9a-f]{64}',r['streams'][1]), 'Reference drift')
                gold = GOLD-holes if dose else GOLD
                pairs = validate(r, gold)
                check(pairs <= GOLD, 'Off-time match')
                if dose:
                    reference = prior.pop(key)
                    check(r['streams'] == reference['streams'], 'Inputs differ')
                    old = validate(reference, gold)
                    check(sorted(pairs-old) == list(map(tuple,reference['added'])), 'Attribution')
                    check(old <= pairs, 'Lost prior pair')
                    m['old_good'] += len(old & gold)
                    m['old_wrong'] += len(old-gold)
                    m['added_good'] += len((pairs-old) & gold)
                    m['added_wrong'] += len((pairs-old)-gold)
                else:
                    check(pairs == hits and r['streams'] == baseline['streams'], 'Control drift')
                m.update(cases=1, eligible=len(gold), good=len(pairs & gold), wrong=len(pairs-gold),
                         missed=len(gold-pairs), centers=len(holes))
                check([tuple(h['pair']) for h in r['holes']] == sorted(holes), 'Wrong test set')
                for h in r['holes']:
                    i,j = h['pair']
                    check(type(h['identical']) is bool and (dose or h['identical']), 'Identity flag')
                    if h['identical']:
                        m['same_decode'] += 1
                    check(len(h['regions']) == 4, 'Missing regional measurements')
                    for n,x,y in h['regions']:
                        check(0 <= n <= 88*90 and ((type(x) is int and type(y) is int)
                              if n else (x is None and y is None)), 'Invalid projection')
                    if (i,j) in pairs or not all((i+d,j+d) in pairs for d in (-1,1)):
                        continue
                    m['interior'] += 1
                    for k, label in [(1,'raw'), (2,'adjusted')]:
                        if all(v[0] >= 12 and abs(v[k]) < 20000 for v in h['regions']):
                            m[label] += 1
    check(not current and not prior, 'Unexpected cases')
    for pct,m in data.items():
        print(pct, dict(m))
    single = json.loads((root/'single.json').read_text())
    clean = read(HERE.parent/'program/v36/candidate.json', False)['same.akiyo.akiyo.different']
    check(single == dict(input_changed_samples=12, before=clean['streams'][1], after=clean['streams'][1],
                         same_stream=True, output_changed_samples=[0]*43), 'Single-edit counterexample changed')
    all_edits = data[1] + data[4] + data[8]
    check([data[0][k] for k in ('centers','raw','adjusted')] == [19,8,7], 'Control vote changed')
    check([all_edits[k] for k in ('cases','eligible','old_good','old_wrong','good','wrong','centers',
                                  'interior','raw','adjusted','same_decode')]
          == [36,1434,160,6,682,15,114,85,10,8,1], 'Mixed results changed')
    check([data[d]['added_wrong'] for d in (1,4,8)] == [8,1,0], 'Changed error attribution')
    print('All mixed deliveries',dict(all_edits))
    return data


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('results', nargs='?', type=Path, default=HERE)
    verify(ap.parse_args().results)
