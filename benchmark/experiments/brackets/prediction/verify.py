# SPDX-License-Identifier: LGPL-2.1-or-later
"""Recompute changes by coordinate. Requires only Python's standard library."""
from collections import Counter
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import verify_prediction as base
from verify_prediction import GOLD, check, coords, label, read

ROOT = HERE.parent


def compare(old, new, edits, counts, key, wrong=None):
    before, after = coords(old), coords(new)
    check(len(before) == len(old) and len(after) == len(new), 'Duplicate pair')
    check((before - edits) <= after <= before <= GOLD, 'Lost good, new pair or time mismatch')
    if wrong is not None:
        check(coords(wrong) == after & edits, 'Error labels')
    counts[key].update(cases=1, eligible=len(GOLD-edits), correct=len(after-edits),
                       mixed=len(edits), old_wrong=len(before & edits), wrong=len(after & edits))
    return before-after


def saved():
    cases = lambda file: json.loads(file.read_text())['cases']
    before = cases(ROOT/'guard/brackets.json')
    after = cases(HERE/'brackets.json')
    totals = {k:Counter() for k in ('clean', 'challenge', 'isolated', 'control', 'probe',
                                   'extra', 'fresh', 'crossover')}
    changes = set()
    for a,b in zip(before, after, strict=True):
        check(all(a[k]==b[k] for k in a if k not in ('pairs','wrong')), 'Ticker input drift')
        edits = {tuple(h['pair']) for h in a['holes']} if a['dose'] else set()
        removed = compare(a['pairs'], b['pairs'], edits, totals,
                          'challenge' if edits else 'clean', b['wrong'])
        changes.update((a['file'],a['name'],a['dose'],i,j) for i,j in removed)
    check(changes == {('candidate-fresh.json','crop.crew.crew.different',-1,33,28),
                      ('candidate-fresh.json','crop.crew.crew.different',1,15,15)}, 'Unexpected veto')
    for a,b in zip(read(ROOT/'guard/isolated.jsonl'),read(HERE/'single.jsonl'),strict=True):
        check(all(a[k]==b[k] for k in ('case','clean','streams')) and a['after']==b['before'],
              'Single edit input mismatch')
        group, _, _, _, index, dose = a['case']
        edits = {(i,j) for i,j in GOLD if i==index and dose}
        compare(a['after'],b['after'],edits,totals,group,b['wrong'])
    for name, windows, positions, lengths in (
            ('extra', {'crew':84,'bus':59,'akiyo':140}, (7,12,18,30,35,41), (12,24)),
            ('fresh', {'crew':103,'bus':102}, (6,10,14,29,33,38), (10,20))):
        seen = set()
        for r in read(HERE/(name+'.jsonl')):
            title = r['title']
            length = int(r['profile'][1:])
            check(windows[title]==r['start'] and length in lengths and
                  r['keys']==list(range(0,43,length)), 'GOP or window drift')
            check(len(r['types'])==43 and all(r['types'][q]=='I' for q in r['keys']), 'Picture type')
            check(abs(r['dose']) in (0,4 if title=='akiyo' else 1), 'Unexpected dose')
            seen.add((title,length,r['dose']))
            edits = {p for p in GOLD if p[0] in positions} if r['dose'] else set()
            check(edits==coords(r['edits']), 'Different edited positions')
            compare(r['before'],r['after'],edits,totals,name,r['wrong'])
        check(len(seen)==totals[name]['cases']==6*len(windows),'Missing or duplicate stress control')
    expected = dict(clean=(6,258,115,0,0,0), challenge=(36,1434,682,114,14,12),
                    isolated=(9,378,282,9,6,4), control=(2,86,73,0,0,0),
                    probe=(16,672,568,16,8,8), extra=(18,702,402,72,30,30),
                    fresh=(12,468,420,48,37,37))
    for name, result in expected.items():
        check(tuple(totals[name][key] for key in
              ('cases','eligible','correct','mixed','old_wrong','wrong')) == result, name+' score drift')
    return totals


def main():
    original, expected = base.inputs(ROOT)
    index = base.verify(original, expected, HERE)
    base.cross(index, expected, HERE)
    totals = saved()
    trial = {}
    removed = Counter()
    survivors = Counter()
    for file in ('trial.jsonl','trial-qp.jsonl','trial-adjacent.jsonl'):
        for b in read(HERE/file):
            k = (b['profile'],label(b))
            a = index[k]
            check(k not in trial and all(a[f]==b[f] for f in a if f not in ('pairs','wrong','ticker')),
                  'Duplicate or changed prediction settings')
            trial[k] = b
            edits = coords(a['edits'])
            first = base.maps(a,edits)
            last = base.maps(b,edits)
            check(first-edits <= last <= first and first-last <= coords(a['ticker']),
                  'Changed unrelated pair')
            removed[b['profile']] += len(first-last)
            survivors[b['profile']] += len(last & coords(a['targets']))
    check(set(index)==set(trial),'Missing prediction test')
    exchanged = Counter()
    for a,b in zip(read(HERE/'cross.jsonl'),read(HERE/'trial-cross.jsonl'),strict=True):
        check(all(a[f]==b[f] for f in a if f not in ('pairs','wrong','ticker')), 'Different crossover')
        k = ('g15',label(a))
        edits = coords(index[k]['edits'])
        if a['swap']:
            i,j,part = a['swap']
            exchanged[part] += int((i,j) in coords(b['pairs']))
            edits = {(i,j)} if part=='edited' else edits-{(i,j)}
        else:
            check(b['pairs']==trial[k]['pairs'],'Raw control changed')
        base.maps(b,edits)
        compare(a['pairs'],b['pairs'],edits,totals,'crossover',b['wrong'])
    check(exchanged==dict(edited=6,clean=0), 'Raw center response changed')
    check(totals['crossover']==dict(cases=26,eligible=1058,correct=756,mixed=60,
                                   old_wrong=20,wrong=15), 'Crossover score drift')
    check(removed==Counter(g15=2,ip=1,g8=2), 'Changed profile rejections')
    check(survivors==dict(g15=6,ip=6,intra=6,g8=5,g60=5,forced=6,qp=5,prior=5,next=7),
          'Target count drift')
    persistent = set.intersection(*[
        {(label(r), pair) for (p, _),r in trial.items() if p==profile
         for pair in coords(r['wrong']) & coords(r['targets'])} for profile in base.GOP
    ])
    check(persistent=={(('crop.crew.crew.different',192,-1),(10,10)),
                       (('crop.crew.crew.different',48,1),(33,28))}, 'Persistent errors changed')
    print('Remaining targets',dict(survivors))
    print('Rejected by prediction profile',dict(removed))
    for label_,counts in totals.items():
        print(label_,dict(counts))


if __name__ == '__main__':
    main()
