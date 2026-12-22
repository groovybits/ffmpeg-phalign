# SPDX-License-Identifier: LGPL-2.1-or-later
"""Test the neighboring-frame hypothesis against genuine two-way mixtures."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from prediction import FRESH, edits, ensure, execute, lines, m, reference


def measure(a,b):
    # Each trial uses the signed slope from 2×2 means and its own curvature.
    r = b-a
    x = (a[2:]+b[2:]-a[:-2]-b[:-2])/2
    q = (a[2:]+b[2:]+a[:-2]+b[:-2])/2-a[1:-1]-b[1:-1]

    def project(v,y):
        return (v*y).mean(axis=(1,2))/np.maximum((v*v).mean(axis=(1,2)),1e-9)

    bend = q-project(x,q)[:,None,None]*x
    return project(x,r[1:-1]-(r[2:]+r[:-2])/2), project(bend,r[1:-1])


def proposed(removed,slope,curvature):
    # Opposing support must recur on the same side of the excluded picture.
    votes = {}
    for k in removed:
        i = k-1
        votes[k] = [int(0<=j<len(slope) and slope[i]*slope[j]<0 and abs(slope[j])>.03
                        and abs(curvature[j])>abs(curvature[i])) for j in (i-1,i+1)]
    result = set()
    for start in removed:
        for step in range(2,13):
            for n in (7,8):
                slots = [start+k*step for k in range(n)]
                hits = [j for j in slots if j in votes]
                if slots[-1] in votes and len(hits)>=7:
                    if 3*max(np.sum([votes[j] for j in hits],axis=0)) >= 2*len(hits):
                        result.update(hits)
    return sorted(result)


def recipes():
    for title in ('mobile','crew','foreman','news'):
        for spec in FRESH:
            for weight in (0,6,12):
                yield title,spec,weight


def sample(root, a, title, spec, weight, builds):
    gop,quality,bframes = spec
    b = list(a)
    truth = [[i] for i in range(m.N)]
    for i in edits('later',12):
        b[i] = m.mix(a[i],a[i+1],12)
        truth[i].append(i+1)
        if weight:
            b[i+1] = m.mix(a[i+1],a[i],weight)
            truth[i+1].append(i)
    ref,enc = root/'a.mkv',root/'b.mkv'
    m.encode(a,m.CLOCK,ref,'identity')
    m.ff(*m.raw_input(m.CLOCK),'-an','-threads','1','-c:v','libx264','-preset','veryfast',
         '-crf',str(quality),'-x264-params',f'keyint={gop}:scenecut=0:bframes={bframes}:threads=1',
         enc,data=b''.join(b))
    b = m.decode(enc,m.N)
    digest = sha256(b''.join(b)).hexdigest()
    row = dict(title=title,gop=gop,weight=weight,sha=digest)
    if not weight:
        saved, = [s for s in lines(HERE/'prediction.jsonl') if s['group']=='later' and
                  s['title']==title and s['period']==gop and s['strength']==12]
        ensure(saved['decoded'][1]==digest,'Changed baseline encode')
    for version,build in builds.items():
        result = saved[version] if not weight else execute(build,[ref,enc],[a,b],root,truth)
        ensure(all(i==j for i,j in result['removed']),'Off-axis exclusion')
        row[version] = dict(removed=[i for i,j in result['removed']],stats=result['stats'])
    inputs = np.frombuffer(b''.join(a+b),np.uint8).reshape(2,m.N,216,256)[:,:,:144].astype(float)
    _,full = measure(*inputs)
    slope,half = measure(*inputs.reshape(2,m.N,72,2,128,2).mean(axis=(3,5)))
    for key,bend in [('pixel',full),('cell',half)]:
        row[key] = proposed(row['v46']['removed'],slope,bend)
    return row


def verify(rows):
    for row,(title,spec,weight) in zip(rows,recipes(),strict=True):
        ensure((row['title'],row['gop'],row['weight'])==(title,spec[0],weight),'Wrong recipe')
        mixed = set(edits('later',12))
        if weight:
            mixed |= {i+1 for i in mixed}
        for version in ('v45','v46'):
            v = row[version]
            removed = set(v['removed'])
            ensure(len(removed)==len(v['removed']) and all(0<i<m.N-1 for i in removed),
                   'Invalid exclusion')
            s = v['stats']
            ensure(s['correct']+s['mixed_accepted']==s['accepted'] and
                   s['eligible']==m.N-len(mixed),'Scoring mismatch')
        # Proposals are hypothetical changes to v46 only.
        removed = set(row['v46']['removed'])
        for key in ('pixel','cell'):
            proposed_set = set(row[key])
            ensure(proposed_set<=removed and len(proposed_set)==len(row[key]),'Invalid proposal')
    for weight in (0,6,12):
        group = [r for r in rows if r['weight']==weight]
        mixed = set(edits('later',12))
        if weight:
            mixed |= {i+1 for i in mixed}
        print('Reverse weight',weight,'cases',len(group))
        for key in ('pixel','cell'):
            print(key,'clean',sum(len(set(r[key])-mixed) for r in group),
                  'mixed',sum(len(set(r[key])&mixed) for r in group))
        for version in ('v45','v46'):
            print(version,'correct',sum(r[version]['stats']['correct'] for r in group),
                  'accepted blends',sum(r[version]['stats']['mixed_accepted'] for r in group),
                  'clean exclusions',sum(len(set(r[version]['removed'])-mixed) for r in group))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('v45','v46','cache','out'):
        p.add_argument('--'+key,type=Path)
    p.add_argument('--floor-gib',type=int,default=16)
    args = p.parse_args()
    saved = lines(HERE/'adjacent.jsonl')
    if args.out:
        ensure(args.v45 and args.v46 and args.cache and args.floor_gib>=0,'Missing input')
        root = args.out.resolve().parent
        builds = {v:[(getattr(args,v)/f).resolve(strict=True) for f in ('framealign','ffmpeg')]
                  for v in ('v45','v46')}
        floor = args.floor_gib*2**30
        current = None
        with args.out.open('x') as out:
            for title,spec,weight in recipes():
                m.room(root,floor)
                if current!=title:
                    current = title
                    a = reference(title,args.cache,root,floor)
                with TemporaryDirectory(dir=root) as d:
                    row = sample(Path(d),a,title,spec,weight,builds)
                print(json.dumps(row,separators=(',',':')),file=out,flush=True)
        ensure(lines(args.out)==saved,'Changed controls')
    verify(saved)


if __name__=='__main__':
    main()
