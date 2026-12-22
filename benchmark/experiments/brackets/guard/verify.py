# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check saved paired evidence with the standard library only."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from experiments.brackets.verify import check, GOLD, validate
sys.path.insert(0, str(HERE.parents[1]/"cadence-repeat"/"seeds"))
import verify as seeds


def lines(path):
    return [json.loads(s) for s in path.read_text().splitlines()]


def brackets(folder):
    def load(p):
        return json.loads(p.read_text())['cases']
    old = load(HERE.parent/'results.json')
    trial = load(folder/'brackets.json')
    prior = {tuple(c['streams']): c for c in load(HERE.parent/'prior.json')}
    expected = set()
    totals = Counter()
    for a, b in zip(old, trial, strict=True):
        same = lambda c: {k:v for k,v in c.items() if k not in ('pairs','wrong')}
        check(same(a) == same(b), 'Changed fixture or observations')
        holes = {tuple(h['pair']) for h in a['holes']}
        truth = GOLD - holes if a['dose'] else GOLD
        before, after = [validate(c, truth) for c in (a, b)]
        check(before & truth <= after <= before, 'Lost correct pair or new admission')
        if not a['dose']:
            check(before == after, 'Clean control drift')
            totals.update(clean=len(after))
            continue
        inherited = validate(prior[tuple(a['streams'])], truth) - truth
        check(inherited <= after, 'Inherited results changed')
        geom, name, _, _ = a['name'].split('.')
        start = ({'crew':48, 'akiyo':192} if 'fresh' in a['file'] else {'crew':192, 'akiyo':96})[name]
        for i, j in before - truth - inherited:
            expected.add(('isolated', name, start, geom, i, a['dose']))
        totals.update(cases=1, eligible=len(truth), correct=len(after & truth),
                      old_wrong=len(before - truth), wrong=len(after - truth), inherited=len(inherited))
        if before != after:
            check((name, start, a['dose'], before-after) == ('crew',192,-1,{(6,6)}), 'Different veto')
    check(len(trial)==42 and totals == dict(clean=115, cases=36, eligible=1434, correct=682,
                                             old_wrong=15, wrong=14, inherited=6), 'Bracket totals')
    print(dict(totals))
    return expected


def isolated(folder, expected):
    rows = lines(folder/'isolated.jsonl')
    for name in ('bus','crew'):
        expected.add(('control',name,0,'crop',0,0))
        expected.update(('probe',name,0,'crop',i,d) for i in (8,17,32,40) for d in (-1,1))
    check(len(rows) == len(expected) == 27 and {tuple(r['case']) for r in rows} == expected,
          'Unexpected single-edit set')
    totals = {group:Counter() for group in ('isolated','control','probe')}
    for row in rows:
        group, name, start, geom, i, dose = row['case']
        truth = {p for p in GOLD if not dose or p[0]!=i}
        before = set(map(tuple, row['before']))
        after = validate(dict(pairs=row['after'], wrong=row['wrong']), truth)
        check((row['clean'] == row['streams'][1]) == (dose==0), 'Single input mismatch')
        check(len(before) == len(row['before']) and before & truth <= after <= before <= GOLD,
              'Lost correct pair or new admission')
        if before != after:
            check((name,start,i,dose,before-after)==('crew',192,6,-1,{(6,6)}), 'Unexpected change')
        totals[group].update(correct=len(after & truth), old_wrong=len(before-truth), wrong=len(after-truth))
    check(totals == dict(isolated=dict(correct=282, old_wrong=7, wrong=6),
                         control=dict(correct=73, old_wrong=0, wrong=0),
                         probe=dict(correct=568, old_wrong=8, wrong=8)), 'Single counts')
    print(totals)


def cadence(folder):
    clean = []
    for group, counts in seeds.EXPECTED.items():
        base = lines(HERE.parents[1]/'cadence-repeat'/'seeds'/'results'/(group+'.jsonl'))
        rows = lines(folder/'cadence'/(group+'.jsonl'))
        cases, eligible, _, before, hints, errors = counts
        gain = int(group == 'opening')
        seeds.verify(rows, (cases, eligible, before, before+gain, hints-gain, errors))
        for a,b in zip(base, rows, strict=True):
            name = b['case']
            check(a['case']==name and a['correct']==b['before'], 'Baseline drift')
            check(b['added'] == ([[38,48]] if name=='akiyo-crf23' else []), 'Unexpected gain')
            if group=='opening' and 'crf' in name or group=='additional' and name.endswith('-clean'):
                clean.append(b)
    seeds.verify(clean, (9,432,118,119,214,0))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', nargs='?', default=HERE, type=Path)
    folder = parser.parse_args().folder
    isolated(folder, brackets(folder))
    cadence(folder)
