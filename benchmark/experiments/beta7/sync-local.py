# SPDX-License-Identifier: LGPL-2.1-or-later
"""Only consider a local veto on pairs in a comparable picture domain."""
from pathlib import Path
import argparse
import json
import runpy
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
cost=runpy.run_path(str(HERE/'sync-cost.py'))
s,a,m,budget,ensure,read,screen=(cost[k] for k in ('s','a','m','budget','ensure','read','screen'))
gate,pairs=screen['gate'],screen['pairs']


def reach(error):
    # Largest count across the three planes, scaled to luma-plane area.
    return max(int(np.count_nonzero(np.abs(error[start:end])>=4))*scale for start,end,scale in
               [(0,36864,1),(36864,46080,4),(46080,55296,4)])


def probe(pair,pts,fixed,review):
    rows=[]
    memo={}
    for i,j,peak in review:
        if not screen['veto'](peak)[2]:
            continue
        anchors=gate['flanks'](fixed-{(i,j)},pts,(i,j))
        ensure(len(anchors)==4,'Missing context')
        points=[(i,j),*anchors]
        for p in points:
            if p not in memo:
                memo[p]=reach(gate['residual'](pair,p))
        rows.append([i,j,*[memo[p] for p in points]])
    return rows


def allow(r):
    # Suspend the veto if any of the five comparisons has differences on
    # at least one sixteenth of any plane.
    return max(r[2:])*16 < 36864


def controls(args):
    data=read('sync-cost.json')['cases']
    records={}
    for name,row,trace in cost['selected'](args):
        if args.stop_file and args.stop_file.exists():
            raise RuntimeError('Foreground work started')
        earlier=data[name]
        if earlier['loss'][2]==0:
            continue
        pair=cost['frames'](args,row)
        fixed=set(map(tuple,trace['pairs']))
        result=probe(pair,row['pts_ms'],fixed,earlier['withheld'])
        ensure(len(result)==earlier['loss'][2],'Missing clean trial')
        records[name]=result
        print(name,len(result),sum(map(allow,result)),file=sys.stderr,flush=True)
    return records


def targeted(args):
    data=read('sync-screen.json')['cases']
    evidence=read('paired-edits.json')
    prior=read('flank-results.json')['cases']
    edits=read('rival-edits.json')
    records={}
    for name,row,_,_,_ in budget['inventory'](args.clock):
        if name not in evidence:
            continue
        ensure(row['split']=='development' and budget['fc'].category(row['case']) in
               ('edits','compression'),'Unexpected case')
        observed,=[r for r in prior[name] if (r['group'],r['key'],r['variant'])==('codec','Y6','Y')]
        base,raw,rate=s['inputs'](row,args)
        pts=row['pts_ms']
        ref=s['decks'](args.ffmpeg,base[:1],pts[:1])
        records[name]={}
        for label,stream,_,_ in pairs['delivered'](name,row,base,raw,rate,edits[name],observed):
            if args.stop_file and args.stop_file.exists():
                raise RuntimeError('Foreground work started')
            checks=data[name][label]['checked']
            if not any(screen['veto'](p)[2] for _,_,p in checks):
                continue
            pair=[base[0],stream]
            _,result=s['inspect'](args.baseline,ref+s['decks'](args.ffmpeg,[stream],pts[1:]),pair,pts)
            ensure(a['checksum'](result)==evidence[name][label]['map_digest'],'Original map changed')
            fixed=set(map(tuple,result['pairs']))
            records[name][label]=probe(pair,pts,fixed,checks)
    return records


def tally(data):
    evidence=read('paired-edits.json')
    prior=read('sync-screen.json')
    development=read('sync-cost.json')
    counts={'caught':0,'lost':0,'control_loss':0}
    seen=[0,0]
    for name,tests in data['targeted'].items():
        for label,rows in tests.items():
            for r in rows:
                seen[0]+=1
                if allow(r):
                    key='caught' if r[:2] in evidence[name][label]['wrong'] else 'lost'
                    counts[key]+=1
    for name,rows in data['development'].items():
        ensure(len(rows)==development['cases'][name]['loss'][2],'Coverage mismatch')
        counts['control_loss']+=sum(map(allow,rows))
        seen[1]+=len(rows)
    ensure(seen==[sum(prior['totals']['withheld'][2]),development['totals']['coherent']],
           'Missing proposed exclusions')
    return counts


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('clock','ffmpeg','baseline'):
        p.add_argument(key,type=Path)
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--stop-file',type=Path)
    p.add_argument('--verify',type=Path)
    args=p.parse_args()
    args.checkpoints=args.cache
    data=dict(targeted=targeted(args),development=controls(args))
    data['totals']=tally(data)
    if args.verify:
        ensure(data==json.loads(args.verify.read_bytes()),'Different local results')
    else:
        print(json.dumps(data,sort_keys=True))
