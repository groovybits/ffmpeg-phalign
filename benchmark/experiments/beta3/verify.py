# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check focused controls and proposed scoring exclusions against the public maps."""
from collections import Counter
from itertools import product
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import audit
from media import ensure
from experiments.quiet.check import cases
from replay_edges import CASES, SOURCES


def read_lines(path):
    return list(map(json.loads,path.read_text().splitlines()))


def controls(root):
    records=read_lines(root/'controls.jsonl')
    prior=read_lines(HERE.parent/'brackets/paired/context.jsonl')
    ensure([row['crew'] for row in records[:8]]==prior,'Crew comparison changed')
    rest={tuple(p) for p in prior[0]['pairs']}
    ensure(len(rest)==38 and (33,28) not in rest,'Wrong other locks')
    for r in prior:
        ensure({tuple(p) for p in r['pairs']}==rest|({(33,28)} if 11 in r['edits'] else set()),
               'Changed target or locks')
    counts=Counter()
    expected=[s+'.'+name for s in ('container','moving','small','chroma') for name,_ in cases()]
    ensure(len(records)==52 and [r['name'] for r in records[8:]]==expected,'Missing quiet case')
    for r in records[8:]:
        old,new=r['v41'],r['v42']
        blocked=[[69,70],[70,71],[71,72]] if r['name']=='container.avc' else []
        ensure(old['blocked']==[] and new['blocked']==blocked,'Changed quiet vetoes')
        ensure([p for p in old['pairs'] if p not in blocked]==new['pairs'],'Changed quiet decisions')
        for item in (old,new):
            ensure(len(item['pairs'])==item['stats']['accepted'],'Count mismatch')
        ensure(old['stats']['correct']==new['stats']['correct'],'Lost match')
        counts.update({k:new['stats'][k] for k in audit.KEYS})
    print('Quiet controls',dict(counts))


def swaps(root):
    for g in (10,15,20):
        rows=read_lines(root/f'g{g}.jsonl')
        ensure(len(rows)==8,'Incomplete swaps')
        centers={}
        for (outer,inner,mixed),r in zip(product((False,True),repeat=3),rows):
            ensure((g,outer,inner,mixed)==(r['gop'],r['context_early'],r['center_early'],r['blend']),
                   'Mislabelled exchange')
            ensure(centers.setdefault((inner,mixed),r['center'])==r['center'],'Donor drift')
            ensure(([33,28] in r['pairs'])==(inner or g!=15),'Changed decision')
            ensure(([33,28] in r['wrong'])==(mixed and [33,28] in r['pairs']),'Changed classification')
            if g==10 and outer==inner and mixed:
                ensure(r['also_changed']==[23,24,25,26,27,29] and [33,28] in r['encoded_pairs'],
                       'Prediction effects changed')
        ensure(len(set(centers.values()))==(4 if g==15 else 2),'Center count changed')
        print('GOP',g,'distinct decoded deliveries',len({r['decoded'] for r in rows}))


def diagnostics(root):
    rows=read_lines(root/'maps.jsonl')
    tests=audit.read(root/'repeats.json')
    ensure(len(tests)==len(rows)==397,'Incomplete replay screen')
    counts=Counter()
    for r,t in zip(rows,tests):
        ensure(r['source']+'.'+r['case']==t['name'] and r['split']==t['split'],'Wrong replay case')
        good=set(map(tuple,r['unique']))
        veto=set(map(tuple,t['withheld']))
        eligible=audit.classify(r,set(map(tuple,r['v41']['pairs'])))['repeated_on_time']
        ensure(sorted(map(list,good & veto))==t['lost'] and veto==eligible,'Unexpected veto')
        counts[r['split']]+=len(veto)
        counts['checked']+=t['checked']
    print('Gap review',dict(counts))
    extra=read_lines(root/'extra.jsonl')
    ensure([(r['title'],r['case']) for r in extra]==[(s,c[0]) for s in SOURCES for c in CASES],
           'Missing edge control')
    for r in extra:
        marked=set(map(tuple,r['flagged']))
        ensure(marked<=set(map(tuple,r['pairs'])),'Marked an absent pair')
        ensure(r['before']['accepted']-r['after']['accepted']==len(marked) and
               r['before']['correct']-r['after']['correct']==len(r['lost']),'Bad edge counts')
    print('New boundaries',len(extra),'cases',sum(len(r['lost']) for r in extra),'good lost')
    for v in ('before','after'):
        print(v,{k:sum(r[v][k] for r in extra) for k in audit.KEYS})


if __name__=='__main__':
    root=Path(sys.argv[1]) if len(sys.argv)>1 else HERE
    controls(root)
    swaps(root)
    diagnostics(root)
