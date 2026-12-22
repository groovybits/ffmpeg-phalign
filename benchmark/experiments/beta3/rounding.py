# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check a rounding signature across paired AVC deliveries. No matcher decisions."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from pool_probes import edits, ensure, m, reference, sample

# Each setting uses a new process for its 0% and 1% reverse deliveries.
PILOT=((24,27,0),(40,25,0),(36,26,0),(12,24,0),(24,22,0))
CHECK=((16,21,0),(30,26,0),(48,30,0),(20,23,3),(32,28,2),(60,32,4))


def slope(a,b,indices):
    delta=a[indices-1]-a[indices]
    residual=b[indices]-a[indices]
    rounding=np.floor((delta+50.)/100.)-delta/100.

    def dot(x,y):
        return (x*y).mean(axis=(1,2))

    power=dot(delta,delta)
    ensure(np.all(power>0),'No motion')
    rounding-=delta*(dot(rounding,delta)/power)[:,None,None]
    power=dot(rounding,rounding)
    ensure(np.all(power>1e-10),'Insufficient contrast')
    return dot(rounding,residual)/power


def estimate(a,b):
    # Assume the identity reference and the phase are already known.
    ix=np.array(edits('later',12))+1
    ensure(ix.min()>=4 and ix.max()<m.N-3,'Invalid window')
    background=np.mean([slope(a,b,ix+k) for k in (-3,-2,2,3)],axis=0)
    return np.mean(slope(a,b,ix)-background)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('cache','out'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--floor-gib',type=int,default=16)
    args=p.parse_args()
    ensure(args.floor_gib>=0,'Negative floor')
    floor=args.floor_gib*2**30
    root=args.out.resolve()
    root.mkdir()

    def luma(frames):
        return np.frombuffer(b''.join(frames),np.uint8).reshape(m.N,216,256)[:,:144].astype(float)

    for name in ('mobile','crew'):
        ref=reference(name,args.cache,root,floor)
        a=luma(ref)
        settings=PILOT+CHECK if name=='mobile' else CHECK
        for spec in settings:
            estimates=[]
            for weight in (0,1):
                m.room(root,floor)
                with TemporaryDirectory(dir=root) as d:
                    sample(Path(d),ref,name,spec,weight,{})
                    b=luma(m.decode(Path(d)/'b.mkv',m.N))
                    estimates.append(estimate(a,b))
            # 0.5 is the midpoint of the ideal 0 and 1 responses.
            clean,mixed=estimates
            print(name,spec,round(clean,4),round(mixed,4),
                  'false blend',int(clean>=.5),'missed blend',int(mixed<.5),flush=True)


if __name__=='__main__':
    main()
