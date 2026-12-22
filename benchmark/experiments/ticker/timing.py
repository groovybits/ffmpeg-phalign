# SPDX-License-Identifier: LGPL-2.1-or-later
"""Offline deletion timing only. Never add these proposals to a matched map."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from run import STARTS, FRESH, assemble, matrix, bench, m, ensure
from verify import read


def luma(path,n):
    raw=m.ff('-i',path,'-map','0:v:0','-fps_mode','passthrough','-threads','1',
             '-f','rawvideo','-pix_fmt','yuv420p','-')
    y=np.frombuffer(raw,np.uint8).reshape(n,720,704)[:,:480,:]
    return y.reshape(n,32,15,32,22).mean(axis=(2,4)).round()


def locate(a,b):
    # Compare two constant-rate diagonals inferred from length alone.
    # Include the no-interior-cut hypotheses at both ends.
    x,y=[p-p.mean(axis=0) for p in (a,b)]
    n=len(y)
    cost=np.stack([np.square(u-y).mean(axis=(1,2)) for u in (x[:n],x[-n:])])
    gain=np.r_[0.,np.cumsum(cost[1]-cost[0])]
    cut=int(gain.argmax())
    margin=float(gain[cut]-np.partition(gain,-2)[-2])
    supported=6<=cut<=n-6 and margin>=0.15
    for side,section in enumerate((cost[:,:cut],cost[:,cut:])):
        if section.shape[1]:
            win,alt=section[side].mean(),section[1-side].mean()
            supported=bool(supported and alt>=2*win and alt-win>=0.5)
    return cut if supported else None


def compare(a,b):
    full=locate(a,b)
    body=locate(a[:,:24],b[:,:24])
    halves=[locate(a[:,:24,x:x+16],b[:,:24,x:x+16]) for x in (0,16)]
    return dict(full=full,body=body,halves=halves,
                unanimous=body if halves==[body,body] else None)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--cache',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--floor-gib',type=int,default=16)
    args=ap.parse_args()
    ensure(args.floor_gib>=0 and not args.out.exists(),'Check reserve and output')
    floor=args.floor_gib*2**30
    rows=[]
    with TemporaryDirectory() as td:
        root=Path(td).resolve()
        srcs={k:m.source(bench.BY_ID[k],args.cache,root,True,floor).resolve() for k in STARTS}
        for fresh,starts in [(False,STARTS),(True,FRESH)]:
            ref=read(Path(__file__).with_name('candidate'+('-fresh' if fresh else '')+'.json'),fresh)
            for spec in matrix():
                _,a,b,mark=spec
                if mark!='different' and (a==b or mark not in ('clock','large-clock')):
                    continue
                m.room(root,floor)
                name='.'.join(spec)
                with TemporaryDirectory(dir=root) as folder:
                    paths,streams,_,_=assemble(Path(folder),srcs,spec,starts)
                    ensure([s['sha256'] for s in streams]==ref[name]['streams'],'Fixture drift')
                    result=compare(*(luma(p,s['frames']) for p,s in zip(paths,streams)))
                row=dict(name=name,fresh=fresh,expected=21 if a==b else None,**result)
                print(json.dumps(row),flush=True)
                rows.append(row)
    bench.put(args.out,dict(scope='offline timing diagnostic only',cases=rows))


if __name__=='__main__':
    main()
