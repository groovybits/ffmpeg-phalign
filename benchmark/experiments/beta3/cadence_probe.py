# SPDX-License-Identifier: LGPL-2.1-or-later
"""Test the six-vote hypothesis unchanged on later windows and other edit spacings."""
from pathlib import Path
from hashlib import sha256
from tempfile import TemporaryDirectory
from collections import Counter
import argparse
import json
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from weak import bench,m,ensure,cells,periodic
from replay import compare,score

TITLES=('crew','foreman','mobile','testsrc2')
TRIALS=('avc','crushed','every4','every7','every9','irregular','one_percent')


def reference(title,cache,root,floor):
    if title=='testsrc2':
        return m.chunks(m.ff('-f','lavfi','-i','testsrc2=size=256x144:rate=30:duration=4',
                            '-threads','1','-f','rawvideo','pipe:1'),m.N)
    row=bench.BY_ID[title]
    ensure(row['split']!='reserve' and row['track']=='core','Source selection changed')
    path=m.source(row,cache,root,True,floor)
    return m.decode(path,2*m.N,True)[m.N:]


def sample(root,ref,title,trial,build):
    ids=[]
    if trial.startswith('every'):
        ids=list(range(6,m.N-1,int(trial[5:])))
    if trial=='irregular':
        ids=[4,8,15,23,27,34,39,43,52,57,66,73,76,84,89,96,101,108,114]
    if trial=='one_percent':
        ids=list(range(6,m.N-1,5))
    step=-1 if trial=='every7' else 1
    data=list(ref)
    truth=[[i] for i in range(m.N)]
    for i in ids:
        data[i]=m.mix(ref[i],ref[i+step],1 if trial=='one_percent' else 12)
        truth[i]=[i,i+step]
    paths=[root/'a.mkv',root/'b.mkv']
    m.encode(ref,m.CLOCK,paths[0],'identity')
    m.encode(data,m.CLOCK,paths[1],'crushed' if trial=='crushed' else 'avc')
    raw=[m.decode(p,m.N) for p in paths]
    ensure(raw[0]==ref,'Reference drift')
    proxies=[list(map(cells,x)) for x in raw]
    observations=[]
    for order in (1,-1):
        pairs=compare.run(*build,'regional',paths[::order],raw[::order],root)
        hits=periodic(*proxies[::order],pairs,6)
        observations.append(([p[::order] for p in pairs],sorted(p[::order] for p in hits)))
    ensure(observations[0]==observations[1],'Direction drift')
    pairs,hits=observations[0]
    stats,good=score.score(ref,truth,pairs)
    return dict(title=title,trial=trial,decoded=[sha256(b''.join(x)).hexdigest() for x in raw],
                stats=stats,edits=ids,pairs=pairs,flagged=hits,lost=sorted(good.intersection(hits)))


def verify(path):
    rows=[json.loads(s) for s in path.read_text().splitlines()]
    ensure([(r['title'],r['trial']) for r in rows]==[(t,c) for t in TITLES for c in TRIALS],
           'Missing trials')
    totals={}
    for r in rows:
        count=totals.setdefault(r['trial'],Counter())
        marked=set(map(tuple,r['flagged']))
        pairs=set(map(tuple,r['pairs']))
        ensure(marked<=pairs and len(pairs)==r['stats']['accepted'],'Invalid flag or count')
        ensure(all(i==j for i,j in pairs),'Unexpected time on these controls')
        accepted={p for p in pairs if p[1] in r['edits']}
        ensure(len(accepted)==r['stats']['mixed_accepted'] and sorted(marked-accepted)==list(map(tuple,r['lost'])),
               'Classification drift')
        count.update(mixed=len(accepted),correct=r['stats']['correct'],caught=len(accepted&marked),lost=len(r['lost']))
    for k,v in totals.items():
        print(k,dict(v))
    print('Total',dict(sum(totals.values(),Counter())))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('cache','build','out'):
        p.add_argument('--'+arg,type=Path)
    p.add_argument('--floor-gib',type=int,default=16)
    args=p.parse_args()
    if args.build:
        ensure(args.floor_gib>=0 and args.out and args.cache,'Missing output, cache or floor')
        floor=args.floor_gib*2**30
        build=[(args.build/k).resolve(strict=True) for k in ('framealign','ffmpeg')]
        with args.out.open('x') as out:
            for title in TITLES:
                root=args.out.parent
                ref=reference(title,args.cache,root,floor)
                for trial in TRIALS:
                    m.room(root,floor)
                    with TemporaryDirectory(dir=root) as d:
                        row=sample(Path(d),ref,title,trial,build)
                    print(json.dumps(row,separators=(',',':')),file=out,flush=True)
    verify(args.out or HERE/'cadence_probe.jsonl')
