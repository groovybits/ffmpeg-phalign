# SPDX-License-Identifier: LGPL-2.1-or-later
"""Ablate whole-picture support on two equally timed regression clips."""
import argparse
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from residual_audit import bench, m, ensure, decision, read, read_lines, checked_pairs

TRIALS = ('news.hevc10','portrait-active.weak_mix')


def measurements(raw, pairs):
    def cells(deck):
        return np.frombuffer(b''.join(deck),np.uint8).reshape(-1,216,256)[:,:144].reshape(
            -1,72,2,128,2).mean(axis=(2,4))

    a,b = map(cells,raw)
    result = {}
    for i,j in sorted(pairs):
        ensure(i==j,'Different clocks')
        if not 0<i<len(a)-1:
            continue
        motion = (a[i+1]+b[i+1]-a[i-1]-b[i-1])/2
        r = b[i-1:i+2]-a[i-1:i+2]
        excess = r[1]-(r[0]+r[2])/2
        terms = np.stack([motion**2, motion*excess, excess**2, motion*r[1]])
        # Sums on each 16 by 16 luma tile. 64 two-by-two cells per tile.
        totals = terms.reshape(4,9,8,16,8).sum(axis=(2,4))
        take = totals[0] >= 64*8**2
        result[str(i)] = [int(take.sum()),totals.sum(axis=(1,2)).tolist(),
                          totals[:,take].sum(axis=1).tolist()]
    return result


def rebuild(row, pairs, cache, root, floor):
    m.room(root,floor)
    entry = bench.BY_ID[row['source']]
    ensure(entry['split']=='evaluation','Unexpected input')
    ref = m.decode(m.source(entry,cache,root,True,floor),m.N,True)
    data,truth,_,rate,pts,_ = m.progressive(ref,row['case'])
    with TemporaryDirectory(dir=root) as folder:
        path = Path(folder)/'sample.mkv'
        m.encode(data,rate,path,row['case'],pts)
        raw = [ref,m.decode(path,m.N)]
    ensure(truth==row['lineage'] and row['decoded_sha256']==[
        sha256(b''.join(x)).hexdigest() for x in raw],'Decoded inputs changed')
    return measurements(raw,pairs)


def estimate(values, cells):
    xx,xy,yy,direct = values
    if not xx or not yy:
        return 0.,False,False
    slope = xy/xx
    supported = (xx >= cells*16 and .03 <= abs(slope) <= .11
                 and np.sign(slope)*direct >= .02*xx)
    return slope,supported,supported and abs(xy)>=.15*(xx*yy)**.5


def predict(observations):
    original,tiles,guarded = {},{},{}
    for k,(size,all_pixels,selected) in observations.items():
        slope,allowed,strong = estimate(all_pixels,144*64)
        original[int(k)] = slope,'sequence' if strong else 'weak'
        if size<5:
            continue
        local,_,passed = estimate(selected,size*64)
        tiles[int(k)] = local,'sequence' if passed else 'weak'
        guarded[int(k)] = local,'sequence' if passed and allowed and slope*local>0 else 'weak'
    base = decision(original)
    return base,base|decision(tiles),base|decision(guarded)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('cache','out'):
        p.add_argument('--'+key,type=Path)
    p.add_argument('--floor-gib',type=int,default=16)
    args = p.parse_args()
    dest = args.out or HERE/'tile-sums.json'
    rows = {r['source']+'.'+r['case']: r for r in read_lines(HERE/'maps.jsonl')}
    def mapped(version,key):
        case = read(HERE/(version+'.json'))['cases'][key]
        row = rows[key]
        return checked_pairs(row,case.get('trace',row['v42'])['pairs'])
    if args.cache:
        ensure(args.out and args.floor_gib>=0,'Specify a fresh output and nonnegative floor')
        bench.put(dest,{k:rebuild(rows[k],mapped('v43',k),args.cache,dest.parent,
                                  args.floor_gib*2**30) for k in TRIALS})
    saved = read(dest)
    for key in TRIALS:
        prior = mapped('v43',key)
        ensure(rows[key]['pts_ms'][0]==rows[key]['pts_ms'][1],'Timing drift')
        ensure({int(k) for k in saved[key]}=={i for i,j in prior if 0<i<m.N-1 and i==j},
               'Missing observations')
        base,free,guarded = predict(saved[key])
        ensure(prior-base==mapped('v44',key),'Full-frame prediction drift')
        ensure(prior-guarded==mapped('v45',key),'Guarded prediction drift')
        for name,flagged in [('unrestricted',free),('guarded',guarded)]:
            delta = flagged-base
            lost = delta & set(map(tuple,rows[key]['unique']))
            print(key,name,'additional',sorted(i for i,j in delta),'lost',len(lost))


if __name__=='__main__':
    main()
