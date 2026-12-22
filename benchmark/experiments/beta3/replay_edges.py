# SPDX-License-Identifier: LGPL-2.1-or-later
"""Challenge a repeat veto with changed boundaries, near repeats and distinct inserts."""
from pathlib import Path
import argparse
import json
from tempfile import TemporaryDirectory
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from repeats import screen, bench, compare, m, ensure
import score

# All tests on development sources. Never select a reserve.
SOURCES=('bus','akiyo','mobile')
CASES=(('short',7,10,54),('middle',34,16,81),('long',18,32,61),
       ('adjacent',30,17,47),('late',10,15,99),('different',26,24,72),
       ('hold',22,16,76),('partial',37,20,67))


def variant(ref,other,spec):
    kind,start,length,at=spec
    ids=list(range(len(ref)))
    insert=list(range(start,start+length))
    if kind=='different':
        insert=[None]*length
    if kind=='hold':
        insert=[start]*length
    if kind=='partial':
        insert[5:13]=[None]*8
    ids[at:at]=insert
    data=[ref[i] if i is not None else other[j-at] for j,i in enumerate(ids)]
    lineage=[[i] if i is not None else [] for i in ids]
    return data,lineage


def check(root,ref,other,spec,build):
    data,truth=variant(ref,other,spec)
    files=[root/'a.mkv',root/'b.mkv']
    ticks=[m.encode(d,m.CLOCK,path,mode) for d,path,mode in
           zip((ref,data),files,('identity','avc'))]
    raw=[m.decode(p,len(t)) for p,t in zip(files,ticks)]
    ensure(raw[0]==ref,'Reference drift')
    obs=[]
    for direction in (1,-1):
        pairs=compare.run(*build,'regional',files[::direction],raw[::direction],root)
        flags=screen(raw[::direction],ticks[::direction],pairs)
        obs.append(([p[::direction] for p in pairs],[p[::direction] for p in flags]))
    ensure(obs[0]==obs[1],'Order drift')
    pairs,flags=obs[0]
    before,good=score.score(ref,truth,pairs)
    after,_=score.score(ref,truth,sorted(set(pairs)-set(flags)))
    return dict(before=before,after=after,pairs=pairs,flagged=flags,lost=sorted(good.intersection(flags)))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('cache','build','out'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--floor-gib',type=int,default=16)
    args=p.parse_args()
    floor=args.floor_gib*2**30
    ensure(floor>=0,'Negative floor')
    build=[(args.build/k).resolve(strict=True) for k in ('framealign','ffmpeg')]
    with TemporaryDirectory(dir=args.out.parent) as tmp,args.out.open('x') as out:
        root=Path(tmp)
        def decoded(title):
            row=bench.BY_ID[title]
            ensure(row['split']=='development' and row['track']=='core','Wrong source')
            return m.decode(m.source(row,args.cache,root,True,floor),m.N,True)
        for index,title in enumerate(SOURCES):
            ref,other=decoded(title),decoded(SOURCES[(index+1)%len(SOURCES)])
            for spec in CASES:
                m.room(root,floor)
                with TemporaryDirectory(dir=root) as temp:
                    row=check(Path(temp),ref,other,spec,build)
                print(json.dumps(dict(title=title,case=spec[0],**row),separators=(',',':')),file=out,flush=True)
                print(title,spec[0],row['before']['repeated_on_time'],
                      row['after']['repeated_on_time'],len(row['lost']),flush=True)


if __name__=='__main__':
    main()
