# SPDX-License-Identifier: LGPL-2.1-or-later
"""Replay the full shared matcher after pooling four adjacent luma cells."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import curvature
import tiles
from tiles import blends, bench, ensure, m, read


def verify(rows, before, data):
    ensure(data['v46_sha256']==m.sha(HERE/'v46.json'), 'Wrong v46 baseline')
    totals = blends.verify(rows,before,data['cases'])
    ensure(totals==data['totals'], 'Totals drift')
    for row in rows:
        key=row['source']+'.'+row['case']
        old,new=before[key],data['cases'][key]
        if old['sha256']!=new['sha256']:
            removed=blends.unpack(row,old)[1]-blends.unpack(row,new)[1]
            print(key,'additional exclusions',sorted(removed))
    for group in ('evaluation','development'):
        print(group,dict(totals[group]))


def demo(args,rows,baseline):
    from tile_vmaf import check
    ensure(args.cache and args.build and args.floor_gib>=0,'Missing clip or build input')
    folder=args.demo.resolve()
    folder.mkdir()
    floor=args.floor_gib*2**30
    m.room(folder,floor)
    source=bench.BY_ID['crew']
    ensure(source['split']=='evaluation','Unexpected input')
    a=m.decode(m.source(source,args.cache,folder,True,floor),m.N,True)
    b,truth,ar,br,pts,_=m.progressive(a,'weak_mix')
    files=[folder/'a.mkv',folder/'b.mkv']
    m.encode(a,ar,files[0],'identity')
    m.encode(b,br,files[1],'weak_mix',pts)
    row,=[r for r in rows if r['source']=='crew' and r['case']=='weak_mix']
    from hashlib import sha256
    ensure(truth==row['lineage'] and row['decoded_sha256']==[
        sha256(b''.join(m.decode(f,m.N))).hexdigest() for f in files],'Different clip')
    trace,pairs=blends.unpack(row,baseline['crew.weak_mix'])
    check(folder,args.build.resolve(),files,dict(pairs=trace['pairs'],stats=blends.count(row,pairs)))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('run','cache','build','demo'):
        p.add_argument('--'+key,type=Path)
    p.add_argument('--floor-gib',type=int,default=16)
    p.add_argument('--save',action='store_true')
    args=p.parse_args()
    if args.save and not args.run:
        p.error('--save requires a full run')
    path=HERE/'v47.json'
    rows,v44=tiles.baseline()
    v45=read(HERE/'v45.json')
    tiles.verify(rows,v44,v45)
    prior=read(HERE/'v46.json')
    curvature.compare(rows,v45['cases'],prior)
    baseline=prior['cases']
    if args.run:
        actual=blends.collect(args.run,rows)
        actual['v46_sha256']=m.sha(HERE/'v46.json')
        actual['totals']=blends.verify(rows,baseline,actual['cases'])
        if args.save:
            bench.put(path,actual)
    saved=read(path)
    verify(rows,baseline,saved)
    if args.run:
        ensure(all(case['sha256']==saved['cases'][key]['sha256']
                   for key,case in actual['cases'].items()), 'Trace changed')
        print('Verified all 397 v47 traces in both orders.')
    if args.demo:
        demo(args,rows,saved['cases'])


if __name__=='__main__':
    main()
