# SPDX-License-Identifier: LGPL-2.1-or-later
"""Measure program timing independently of a ticker and of full-picture fidelity."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import bench
import media as m
from media import ensure
from experiments.edges.check import window
from experiments.geometry.check import pictures
import transport as ts

STARTS = {'crew':192, 'akiyo':96}
FRESH = {'crew':48, 'akiyo':192}
ensure((ts.N,ts.START,ts.STOP)==(48,21,26),'Transport fixture changed')
GOLD = [(i,j) for j,i in enumerate([*range(ts.START),*range(ts.STOP,ts.N)])]
SELF = ['plain','shared','clock','offset','different','one-sided']
FOREIGN = ['plain','clock','different','large-clock']


def matrix():
    for geometry in ('same','crop'):
        for mark in FOREIGN:
            yield geometry, 'crew', 'akiyo', mark
        for title in STARTS:
            for mark in SELF:
                yield geometry, title, title, mark


def stripe(n, variant, height):
    # Simple high-contrast dot matrix. Each column is a five-bit glyph slice.
    text = ([31,1,1,0,31,20,31,0,31,21,10,0,29,21,23] if not variant else
            [31,16,31,0,31,21,17,0,31,1,31,1,31,0,29,21,23])
    cells = np.array([[bool(b & (1<<r)) for b in text] for r in (4,3,2,1,0)],np.uint8)
    word = np.pad(np.repeat(np.repeat(cells,3,axis=0),4,axis=1),((4,4),(5,5)))
    shift = (3*n if not variant else 17-5*n) % word.shape[1]
    tile = np.tile(word,(1,7))[:,shift:shift+352]
    return (32+190*tile if not variant else 210-161*tile)[np.arange(height)*23//height]


def stamp(frame,n,mark,side):
    if mark=='plain' or (mark=='one-sided' and side):
        return frame
    t = n
    if side:
        if mark in ('clock','large-clock','different') and n>=ts.STOP:
            t -= ts.STOP-ts.START
        if mark=='offset':
            t += 7
    height = 56 if mark=='large-clock' else 24
    raw = bytearray(frame)
    y,u,v = (np.frombuffer(raw,np.uint8,count=size,offset=offset).reshape(-1,width)
             for size,offset,width in [(101376,0,352),(25344,101376,176),(25344,126720,176)])
    variant = side and mark=='different'
    y[276-height:276,:] = stripe(t,variant,height)
    u[138-height//2:138] = 90 if variant else 154
    v[138-height//2:138] = 166 if variant else 116
    return bytes(raw)


def assemble(tmp,srcs,spec,starts=STARTS):
    geometry,a,b,mark = spec
    case = ('ntsc_crop_both' if geometry=='same' else 'ntsc_crop',480,704,704,'4:3')
    paths = [tmp/'a.ts',tmp/'b.ts']
    streams, source, marked = [],[],[]
    for k,title in enumerate([a,b]):
        header,frames = pictures(window(srcs[title],tmp/f'w{k}.y4m', starts[title]))
        ensure(len({f[:220*352] for f in frames}) == ts.N, 'Nonunique source pictures')
        source.append(frames)
        raw = [stamp(f,n,mark,k) for n,f in enumerate(frames)]
        marked.append(raw)
        path = tmp/f'stamped{k}.y4m'
        with path.open('xb') as output:
            output.write(header)
            for f in raw:
                output.write(b'FRAME\n'+f)
        streams.append(ts.encode(path, paths[k], case, bool(k)))
    ensure((source[0]==source[1]) if a==b else not set(source[0]).intersection(source[1]),
           'Wrong program assignment')
    truth = set(GOLD) if a==b else set()
    identical = {(i,j) for i,j in truth if marked[0][i]==marked[1][i]}
    if mark in ('clock','large-clock'):
        sl = slice((220 if mark=='large-clock' else 252)*352,276*352)
        ensure(all(marked[0][j][sl]==marked[1][i][sl] for i,j in GOLD),
               'Ticker does not follow output clock')
    return paths,streams,truth,identical


def run(tmp,build,srcs,spec,starts):
    paths,streams,truth,identical = assemble(tmp,srcs,spec,starts)
    maps=[]
    for order in (1,-1):
        capture={}
        with TemporaryDirectory(dir=tmp) as td:
            result=ts.audit(*build,True,paths[::order],streams[::order],
                            {p[::order] for p in truth},Path(td),capture=capture)
        ensure(capture and not any(result['issues'].values()), f'{spec} CLI/graph mismatch')
        maps.append({(i,j)[::order] for i,j,_ in capture['pairs']})
    ensure(maps[0]==maps[1], f'{spec} order discrepancy')
    accepted=maps[0]
    return dict(name='.'.join(spec), streams=[s['sha256'] for s in streams],
                eligible=len(truth), correct=len(accepted & truth), missed=len(truth-accepted),
                unchanged=len(identical & accepted), wrong=sorted(accepted-truth),
                pairs=sorted(accepted))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--build',type=Path,nargs=2,required=True,metavar=('CLI','FFMPEG'))
    ap.add_argument('--fresh',action='store_true',help='Use disjoint windows from the same titles')
    ap.add_argument('--cache',type=Path)
    ap.add_argument('--offline',action='store_true')
    ap.add_argument('--floor-gib',type=int,default=16)
    ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args()
    ensure(args.floor_gib>=0 and not args.out.exists(),'Check reserve and output')
    floor=args.floor_gib * 2**30
    build=[p.resolve(strict=True) for p in args.build]
    rows=[]
    with TemporaryDirectory() as td:
        root=Path(td).resolve()
        srcs={k:m.source(bench.BY_ID[k],args.cache,root,args.offline,floor).resolve() for k in STARTS}
        for spec in matrix():
            m.room(root,floor)
            with TemporaryDirectory(dir=root) as folder:
                r=run(Path(folder),build,srcs,spec,FRESH if args.fresh else STARTS)
            print(json.dumps(r,separators=(',',':')),flush=True)
            rows.append(r)
    bench.put(args.out,dict(scope='CLI and FFmpeg in both orders',
                            starts=FRESH if args.fresh else STARTS, cases=rows))


if __name__=='__main__':
    main()
