# SPDX-License-Identifier: LGPL-2.1-or-later
"""Measure a periodic donor signature on clean and blended H.264 controls. No matcher changes."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from replay import bench, m, ensure


def cells(frame):
    y=np.frombuffer(frame,np.uint8,256*144)
    grid=y.reshape(36,4,64,4).mean(axis=(1,3))
    return grid.reshape(3,12,4,16).transpose(0,2,1,3).reshape(12,-1)


def votes(a,b,i,j):
    residual=b[j]-a[i]
    noise=np.mean(residual**2,axis=1)
    for offset in (-1,1):
        if not (0<=i+offset<len(a) and 0<=j+offset<len(b)):
            continue
        motion=((a[i+offset]-a[i])+(b[j+offset]-b[j]))*0.5
        power=np.mean(motion**2,axis=1)
        dot=np.mean(motion*residual,axis=1)
        amplitude=dot/(power+1e-12)
        cosine=dot/np.sqrt((power+1e-12)*(noise+1e-12))
        for sign in (-1,1):
            mask=(power>4)&(amplitude*sign>.05)&(amplitude*sign<.22)&(cosine*sign>.20)
            scale=sign*dot.sum()/(power.sum()+1e-12)
            strength=sign*dot.sum()/np.sqrt(power.sum()*noise.sum()+1e-12)
            if mask.sum()>=3 and .05<scale<.22 and strength>.10:
                yield sign,offset


def periodic(a,b,pairs,required):
    support=defaultdict(set)
    for i,j in pairs:
        for orientation in votes(a,b,i,j):
            support[orientation].add((i,j))
    result=set()
    for points in support.values():
        for i,j in points:
            for period in range(2,13):
                span={(i+k*period,j+k*period) for k in range(required)}
                if span<=points:
                    result.update(span)
    return result


def assess(row,ref,root):
    name=row['case']
    raw,truth,_,rate,pts,_=m.progressive(ref,name,None)
    with TemporaryDirectory(dir=root) as folder:
        path=Path(folder)/'b.mkv'
        m.encode(raw,rate,path,name,pts)
        actual=m.decode(path,m.N)
    ensure([sha256(b''.join(deck)).hexdigest() for deck in (ref,actual)]==row['decoded_sha256']
           and truth==row['lineage'],'Input drift')
    a,b=map(lambda deck:list(map(cells,deck)),(ref,actual))
    pairs=row['v42']['pairs']
    observed={}
    for n in (5,6):
        marked=periodic(a,b,pairs,n)
        reverse=periodic(b,a,[p[::-1] for p in pairs],n)
        ensure(marked=={p[::-1] for p in reverse},'Direction changed the diagnostic')
        observed[str(n)]=sorted(marked)
    return dict(name=row['source']+'.'+name,proposals=observed)


def totals(rows,observed):
    ensure(len(rows)==len(observed)==33,'Missing cases')
    stats=defaultdict(int)
    for row,result in zip(rows,observed):
        ensure(row['source']+'.'+row['case']==result['name'],'Label mismatch')
        good=set(map(tuple,row['unique']))
        actual=set(map(tuple,row['v42']['pairs']))
        mixed={(i,j) for i,j in actual if len(row['lineage'][j])>1}
        split=row['split']
        stats[split+'/accepted']+=len(actual)
        stats[split+'/good']+=len(good&actual)
        stats[split+'/mixed']+=len(mixed)
        for n in ('5','6'):
            seen=set(map(tuple,result['proposals'][n]))
            ensure(seen<=actual,'Unknown candidate')
            stats[split+'/'+n+'/mixed']+=len(seen&mixed)
            stats[split+'/'+n+'/lost']+=len(seen&good)
    return dict(stats)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache',type=Path)
    p.add_argument('--out',type=Path)
    p.add_argument('--floor-gib',type=int,default=16)
    args=p.parse_args()
    rows=[r for r in map(json.loads,(HERE/'maps.jsonl').read_text().splitlines())
          if r['case'] in ('avc','crushed','weak_mix')]
    dest=args.out or HERE/'weak.json'
    if args.cache:
        ensure(args.out and args.floor_gib>=0,'Choose a new output and nonnegative floor')
        root=dest.parent
        floor=args.floor_gib*2**30
        results=[]
        for row in rows:
            m.room(root,floor)
            source=m.source(bench.BY_ID[row['source']],args.cache,root,True,floor)
            results.append(assess(row,m.decode(source,m.N,True),root))
        bench.put(dest,results)
    print(totals(rows,json.loads(dest.read_text())))
