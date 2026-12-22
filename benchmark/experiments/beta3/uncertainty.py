# SPDX-License-Identifier: LGPL-2.1-or-later
"""Is a residual conditioned on the next picture sufficient to release a clean follower?"""
from pathlib import Path
import argparse
import sys
from tempfile import TemporaryDirectory
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from pool_probes import ensure, lines, reference, m, sample


def response(a,b):
    # At t, project the previous-to-center change off the following residual.
    # The two inputs contribute equally to the temporal direction.
    r=b-a
    z=(a+b)*0.5
    direction=z[:-2]-z[1:-1]
    def dot(x,y):
        return np.mean(x*y,axis=(1,2))
    def project(v,y):
        return dot(v,y)/np.maximum(dot(v,v),1e-9)
    orthogonal=direction-project(r[2:],direction)[:,None,None]*r[2:]
    return project(orthogonal,r[1:-1])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--floor-gib',type=int,default=16)
    args=p.parse_args()
    ensure(args.floor_gib>=0,'Negative floor')
    floor=args.floor_gib*2**30
    root=args.out.resolve()
    root.mkdir()
    ref=reference('mobile',args.cache,root,floor)
    def planes(frames):
        raw=np.frombuffer(b''.join(frames),np.uint8).reshape(m.N,216,256)
        # Flatten U and V samples together for a separate chroma projection.
        return {'Y':raw[:,:144].astype(float),'UV':raw[:,144:].astype(float)}
    ref_planes=planes(ref)
    rows=[r for k,r in lines(HERE/'v47-probes.jsonl')
          if k=='challenge' and r['title']=='mobile' and r['weight'] in (0,1)]
    for base,weak in zip(rows[::2],rows[1::2],strict=True):
        ids=sorted({i for i,j in base['v47']['removed'] if j not in base['edited']})
        if not ids:
            continue
        ensure(base['spec']==weak['spec'] and base['weight']==0 and weak['weight']==1,
               'Changed challenge pair')
        ensure(all(4<=i<m.N-4 and i-1 in base['edited'] for i in ids), 'Unexpected phase')
        indices=np.array(ids)-1
        before=planes([ref[i] if i not in ids else m.mix(ref[i],ref[i-1],1) for i in range(m.N)])
        for key,a in ref_planes.items():
            altered=np.count_nonzero((a!=before[key])[ids],axis=(1,2))
            print('GOP',base['spec'][0],key,'altered samples before encoding',
                  int(altered.sum()),'in',int(np.count_nonzero(altered)),'of',len(ids),'pictures')
        ensure(set(ids)<={i for i,j in weak['v47']['removed'] if j in weak['edited']},
               'Unpaired second centers')
        for row in (base,weak):
            m.room(root,floor)
            with TemporaryDirectory(dir=root) as d:
                rec=sample(Path(d),ref,'mobile',row['spec'],row['weight'],{})
                ensure(rec['decoded']==row['decoded'],'Changed delivery')
                test_planes=planes(m.decode(Path(d)/'b.mkv',m.N))
            for key,a in ref_planes.items():
                b=test_planes[key]
                v=response(a,b)
                ensure(np.allclose(v,-response(b,a)), 'Asymmetric signal')
                # Subtract nearby off-phase transitions on each side.
                samples=v[indices]-np.mean(v[indices[:,None]+np.array([-3,-2,2,3])],axis=1)
                print('GOP',row['spec'][0],key,'weight',row['weight'],'n',len(ids),
                      'min / median / max',np.round(np.percentile(samples,[0,50,100]),5).tolist())


if __name__=='__main__':
    main()
