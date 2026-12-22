# SPDX-License-Identifier: LGPL-2.1-or-later
"""Diagnostic only. Look for repeated motion inside an excess gap on either deck."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from replay import bench, compare, fields, m, ensure, GROUPS


def gaps(pairs, sizes):
    path=[(-1,-1),*pairs,sizes]
    for (i,j),(a,b) in zip(path,path[1:]):
        excess=(a-i)-(b-j)
        if abs(excess)>=6:
            yield (0,i+1,a) if excess>0 else (1,j+1,b)


def screen(raw, pts, pairs):
    # No edit list, filename, frame numbers from the fixture or absolute PTS.
    grids={}
    marked=set()
    for side,lo,hi in gaps(pairs,tuple(map(len,raw))):
        ids={p[side] for p in pairs}
        if side not in grids:
            y=np.array([np.frombuffer(f,np.uint8,256*144) for f in raw[side]])
            grids[side]=y.reshape(-1,36,4,64,4).mean(axis=(2,4)).reshape(len(y),-1)
        grid=grids[side]
        clocks=np.array(pts[side])
        for lag in range(-96,97):
            if abs(lag)<6:
                continue
            start=max(lo,-lag)
            end=min(hi,len(grid)-lag)
            if end-start<6:
                continue
            a=grid[start:end]
            b=grid[start+lag:end+lag]
            error=np.mean((a-b)**2,axis=1)
            if error.min()>16:
                continue
            da,db=np.diff(a,axis=0),np.diff(b,axis=0)
            aa,bb,ab=[np.mean(x,axis=1) for x in (da*da,db*db,da*db)]
            cosine=np.divide(ab,np.sqrt(aa*bb),out=np.zeros_like(ab),where=(aa*bb)>0)
            # Alignment to a nearby point on a slow pan can look almost
            # as convincing. Require the actual phase to beat both neighbors.
            early=np.mean((a[1:]-b[:-1])**2,axis=1)
            late=np.mean((a[:-1]-b[1:])**2,axis=1)
            for n in range(len(error)-5):
                k=start+n
                target=range(k+lag,k+lag+6)
                if not ids.intersection(target) or max(error[n:n+6])>16:
                    continue
                window=slice(n,n+5)
                if (min(aa[window].mean(),bb[window].mean())<0.25
                        or cosine[window].mean()<0.70 or min(cosine[n],cosine[n+4])<0.40):
                    continue
                if max(error[window].mean(),error[n+1:n+6].mean()) >= min(
                        early[window].mean(),late[window].mean()):
                    continue
                elapsed=clocks[k:k+6]-clocks[k+lag:k+lag+6]
                if max(elapsed)-min(elapsed)>2:
                    continue
                marked.update((side,i) for i in target)
    return sorted((i,j) for i,j in pairs if (0,i) in marked or (1,j) in marked)


def run(root, cache, reference, floor):
    for track,split,group in GROUPS:
        for row in bench.SOURCES:
            if (row['track'],row['split'])!=(track,split):
                continue
            name=row['id']
            with TemporaryDirectory(dir=root) as folder:
                tmp=Path(folder)
                source=m.source(row,cache,tmp,True,floor)
                ref=other=None
                for recipe in bench.recipes(row):
                    label=name+'.'+recipe
                    known=json.loads((reference/group/(label+'.json')).read_text())
                    pairs=[tuple(p) for p in known['maps']['forward']['regional']]
                    ensure(known['maps']['forward']==known['maps']['reverse'],'Order drift')
                    if not pairs or not list(gaps(pairs,tuple(map(len,known['pts_ms'])))):
                        yield dict(name=label,split=split,checked=False,withheld=[],lost=[])
                        continue
                    m.room(root,floor)
                    if ref is None:
                        kind=row['kind']
                        ref=m.decode(source,m.N,True) if kind=='progressive' else fields.native(source,kind,tmp)
                    if recipe in ('ad_insert','unrelated') and other is None:
                        alt=bench.BY_ID[row['other']]
                        ensure((alt['track'],alt['split'])==(track,split),'Split crossed')
                        other=m.decode(m.source(alt,cache,tmp,True,floor),m.N,True)
                    # Use saved decisions. Reassemble only the inputs needed for the diagnostic.
                    evidence=[]
                    def inspect(cli,ff,profile,paths,raw,temp):
                        step=1 if not evidence else -1
                        oriented=[p[::step] for p in pairs]
                        veto=screen(raw,known['pts_ms'][::step],oriented)
                        evidence.append(sorted(p[::step] for p in veto))
                        return oriented
                    with TemporaryDirectory(dir=tmp) as job,patch.object(compare,'run',inspect):
                        actual=bench.run_case(row,recipe,ref,other,source,Path(job),
                                              {'regional':(None,None)},None)
                    ensure(all(json.loads(json.dumps(actual[k]))==known[k] for k in ('lineage','decoded_sha256','pts_ms','scores','maps')),
                           'Changed inputs or maps '+label)
                    ensure(len(evidence)==2 and evidence[0]==evidence[1],'Asymmetric veto')
                    good=set(map(tuple,known['unique']))
                    yield dict(name=label,split=split,checked=True,withheld=evidence[0],
                               lost=sorted(good.intersection(evidence[0])))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('cache','reference','out'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--floor-gib',type=int,default=16)
    args=p.parse_args()
    ensure(args.floor_gib>=0,'Negative floor')
    rows=list(run(args.out.parent,args.cache,args.reference,args.floor_gib*2**30))
    ensure(len(rows)==397,'Incomplete reference')
    bench.put(args.out,rows)
    for r in rows:
        if r['withheld']:
            print(r['name'],len(r['withheld']),len(r['lost']))
