# SPDX-License-Identifier: LGPL-2.1-or-later
"""Audit v39 GOP maps, decoded spill and center exchanges using only Python."""
from collections import Counter
import argparse
import json
from pathlib import Path
import re

GOLD = {(j if j<21 else j+5, j) for j in range(43)}
GOP = dict(g15=15, ip=15, intra=1, g8=8, g60=60, forced=60, prior=60, next=60, qp=1)
# Correct, wrong, selected errors retained, unedited pictures changed, edited pictures changed.
EXPECTED = dict(g15=(266,8,8,146,24), ip=(278,12,7,142,25), intra=(277,12,6,17,25),
                g8=(254,8,5,109,25), g60=(262,7,5,163,24), forced=(260,8,6,171,24),
                prior=(254,7,5,173,24), next=(253,9,7,105,24), qp=(309,12,5,0,25))


def check(ok, message):
    if not ok:
        raise ValueError(message)


def coords(rows):
    return {tuple(p) for p in rows}


def read(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def label(r):
    return (r['name'], r['start'], r['dose'])


def inputs(root):
    def load(name):
        return json.loads((root/name).read_text())['cases']
    prior = {tuple(c['streams']): coords(c['wrong']) for c in load('prior.json')}
    all_cases, expected = {}, {}
    for c in load('guard/brackets.json'):
        starts = {'crew':48,'akiyo':192} if 'fresh' in c['file'] else {'crew':192,'akiyo':96}
        k = c['name'], starts[c['name'].split('.')[1]], c['dose']
        all_cases[k] = c
        if c['dose']:
            errors = coords(c['wrong']) - prior[tuple(c['streams'])]
            if errors:
                expected[k] = errors
                expected[k[:2]+(0,)] = set()
    check(len(expected)==10 and sum(map(len,expected.values()))==8, 'Unexpected selection')
    return all_cases, expected


def maps(row, edits):
    pairs = coords(row['pairs'])
    check(sorted(pairs)==list(map(tuple, row['pairs'])) and pairs<=GOLD, 'Off-time match')
    check(coords(row['ticker']) <= pairs and row['wrong']==[list(p) for p in sorted(edits & pairs)],
          'Incorrect attribution or label')
    return pairs


def verify(base, expected, folder):
    rows = read(folder/'baseline.jsonl') + read(folder/'adjacent.jsonl')
    profiles = set(GOP)
    rows += read(folder/'qp.jsonl')
    index = {(r['profile'],label(r)):r for r in rows}
    check(len(index)==len(rows) and set(index)=={(p,k) for p in profiles for k in expected},
          'Incomplete or duplicate profiles')
    counts = {p:Counter() for p in GOP if p in profiles}
    for (profile,k),r in index.items():
        record, targets = base[k], expected[k]
        edits = {tuple(h['pair']) for h in record['holes']} if k[-1] else set()
        check(coords(r['targets'])==targets and coords(r['edits'])==edits, 'Unexpected edit')
        check(r['raw']==index['g15',k]['raw'] and r['streams'][0]==record['streams'][0]
              and all(re.fullmatch('[a-f0-9]{64}', h) for h in [r['raw'], *r['streams']]), 'Input drift')
        pairs = maps(r, edits)
        if profile=='g15':
            check(r['streams']==record['streams'] and r['pairs']==record['pairs'], 'Baseline drift')
        keys = list(range(0,43,GOP[profile]))
        if profile in ('prior','forced','next'):
            offset = {'prior':-1, 'forced':0, 'next':1}[profile]
            keys = [0]+sorted({j+offset for key in expected if key[:2]==k[:2] for _,j in expected[key]})
        types = r['types']
        check(keys==r['keys'] and len(types)==43 and set(types)<=set('IPB')
              and all(types[j]=='I' for j in keys)
              and (profile!='ip' or 'B' not in types), 'Wrong picture structure')
        diff = r['changed_samples']
        check(len(diff)==43 and all(type(v) is int and 0<=v<=704*720 for v in diff)
              and (edits or not any(diff)), 'Wrong difference vector')
        changed = {p for p in GOLD if diff[p[1]]}
        counts[profile].update(correct=len(pairs-edits), wrong=len(pairs&edits),
                               targets=len(pairs&targets), spill=len(changed-edits),
                               centers=len(changed&edits))
    for p,d in counts.items():
        print(p, dict(d))
        if p in EXPECTED:
            check(tuple(d[key] for key in ('correct','wrong','targets','spill','centers'))==EXPECTED[p],
                  'GOP results changed')
    return index


def cross(index, expected, folder):
    rows = read(folder/'cross.jsonl')
    seen = set()
    for r in rows:
        k = label(r)
        original = index['g15', k]
        token = k, tuple(r['swap'] or [])
        check(token not in seen and re.fullmatch('[a-f0-9]{64}',r['decoded'])
              and r['streams']==original['streams'], 'Crossover input drift or duplicate')
        seen.add(token)
        edits = coords(original['edits'])
        if not r['swap']:
            maps(r, edits)
            check(r['pairs']==original['pairs'] and r['ticker']==original['ticker'], 'Raw replay drift')
        else:
            i,j,kind = r['swap']
            check((i,j) in expected[k] and kind in ('edited','clean'), 'Unexpected exchange')
            truth = {(i,j)} if kind=='edited' else edits-{(i,j)}
            pairs = maps(r, truth)
            check(((i,j) in pairs)==(kind=='edited'), 'Changed center dependence')
    check(len(seen)==26, 'Incomplete crossover')
    print('10 exact control maps, 8/8 altered centers accepted in clean context, '
          '0/8 clean centers accepted in altered context')


if __name__ == '__main__':
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--folder', type=Path, default=here)
    ap.add_argument('--brackets', type=Path, default=here.parent)
    args = ap.parse_args()
    base, expected = inputs(args.brackets)
    index = verify(base, expected, args.folder)
    cross(index, expected, args.folder)
