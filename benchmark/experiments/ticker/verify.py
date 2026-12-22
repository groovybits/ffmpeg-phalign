# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check both timing ledgers, using just the standard library."""
import argparse
import json
from pathlib import Path
import re

SELF = ('plain','shared','clock','offset','different','one-sided')
FOREIGN = ('plain','clock','different','large-clock')
GOLD = {(j if j<21 else j+5, j) for j in range(43)}


def check(ok, why):
    if not ok:
        raise ValueError(why)


def read(path, fresh):
    data = json.loads(path.read_text())
    check(data['scope']=='CLI and FFmpeg in both orders', 'Missing paired evidence')
    starts = {'crew':48,'akiyo':192} if fresh else {'crew':192,'akiyo':96}
    check(data['starts']==starts, 'Wrong source windows')
    rows = {r['name']:r for r in data['cases']}
    names = {f'{g}.{a}.{b}.{m}' for g in ('same','crop')
             for a,b in [('crew','akiyo'),('crew','crew'),('akiyo','akiyo')]
             for m in (SELF if a==b else FOREIGN)}
    check(set(rows)==names and len(data['cases'])==len(names), 'Missing or duplicate case')
    return rows


def inspect(row):
    _,a,b,mark = row['name'].split('.')
    gold = GOLD if a==b else set()
    pairs = [tuple(p) for p in row['pairs']]
    check(all(0<=i<48 and 0<=j<43 for i,j in pairs) and
          all(i<k and j<l for (i,j),(k,l) in zip(pairs,pairs[1:])), 'Invalid pair order')
    good = set(pairs) & gold
    wrong = set(pairs) - gold
    identical = good if mark in ('plain','shared') else (
        {(i,j) for i,j in good if i==j} if mark=='clock' else set())
    check(len(row['streams'])==2 and all(re.fullmatch('[a-f0-9]{64}',h) for h in row['streams']),
          'Invalid stream digest')
    check(row['eligible']==len(gold) and row['correct']==len(good) and
          row['missed']==len(gold-good) and row['wrong']==list(map(list,sorted(wrong))) and
          row['unchanged']==len(identical), row['name']+' accounting mismatch')
    return good,wrong


def verify(root,fresh):
    suffix = '-fresh' if fresh else ''
    old, new = [read(root/(v+suffix+'.json'),fresh) for v in ('original','candidate')]
    for name in old:
        a,b = old[name],new[name]
        check(a['streams']==b['streams'], name+' input drift')
        prior,errors = inspect(a)
        after,other = inspect(b)
        check(prior==after, name+' changed correct coordinates')
        check(other<=errors, name+' new wrong coordinates')
    print('Disjoint windows' if fresh else 'Development windows')
    for label in (*SELF,'all','unrelated'):
        names = [name for name,r in old.items() if (not r['eligible'] if label=='unrelated'
                 else r['eligible'] and (label=='all' or name.split('.')[-1]==label))]
        rows = [new[k] for k in names]
        eligible = sum(r['eligible'] for r in rows)
        good = sum(r['correct'] for r in rows)
        same = sum(r['unchanged'] for r in rows)
        before,after = [sum(len(data[k]['wrong']) for k in names) for data in (old,new)]
        print(label,len(rows),'cases',good,'/',eligible,'correct program times,',
              same,'same picture,',eligible-good,'misses,',before,'->',after,'wrong')
    print('No good pairs lost or new pairs added.')
    return old,new


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('results',type=Path,nargs='?',default=Path(__file__).resolve().parent)
    args=ap.parse_args()
    for fresh in [False,True]:
        verify(args.results,fresh)
    timing = args.results/'timing.json'
    if timing.exists():
        data = json.loads(timing.read_text())
        check(data['scope']=='offline timing diagnostic only','Timing scope changed')
        rows = data['cases']
        expected = {(fresh,name) for fresh in (False,True)
                    for name in read(args.results/('candidate-fresh.json' if fresh else 'candidate.json'),fresh)
                    if name.endswith('.different') or name.endswith(('crew.akiyo.clock','crew.akiyo.large-clock'))}
        check(len(rows)==len(expected)==20 and expected=={(r['fresh'],r['name']) for r in rows},
              'Missing timing comparisons')
        for r in rows:
            same = r['name'].split('.')[1]==r['name'].split('.')[2]
            check(r['expected']==(21 if same else None),'Invalid timing label')
            check(r['unanimous']==(r['body'] if r['halves']==[r['body']]*2 else None),
                  'Invalid agreement')
        for k in ('full','body','unanimous'):
            exact = sum(r[k]==21 and r['expected']==21 for r in rows)
            wrong = sum(r[k] is not None and r[k]!=r['expected'] for r in rows)
            print(k,exact,'of 8 jumps found,',wrong,'wrong on 20 comparisons')
