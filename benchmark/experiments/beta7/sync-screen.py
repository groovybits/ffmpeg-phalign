# SPDX-License-Identifier: LGPL-2.1-or-later
"""Measure the cost of withholding suspicious same-clock returns in verified native maps."""
from pathlib import Path
import argparse
import json
import runpy
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
pairs = runpy.run_path(str(HERE/'paired-edits.py'))
s,a,m,budget,ensure,read = (pairs[k] for k in ('s','a','m','budget','ensure','read'))
gate = pairs['probe']['gate']


def checks(values):
    # Each plane's signed error is retained until after the spatial average.
    # Use the same 12x8 footprint as the earlier signed guard.
    out = [0,0,0]
    for base,scale in [(0,1),(36864,2),(46080,2)]:
        w,h,dx,dy,step=256//scale,144//scale,12//scale,8//scale,4//scale
        plane = values[:,base:base+w*h].reshape(5,h,w)
        def sums(data):
            integral = np.pad(data.cumsum(-2,dtype=np.int32).cumsum(-1,dtype=np.int32),
                              ((0,0),(1,0),(1,0)))
            r = integral[:,dy:,dx:]+integral[:,:-dy,:-dx]-integral[:,dy:,:-dx]-integral[:,:-dy,dx:]
            return r[:,::step,::step]*scale**2
        bias = np.abs(sums(plane))
        increase = gate['excess'](bias)
        out[0] = max(out[0],int(bias[0].max()))
        # Minimum absolute bias of three levels and a two-level jump.
        flagged = (bias[0]>3*96) & (increase>2*96)
        out[1] = max(out[1],int(bias[0][flagged].max(initial=0)))
        if flagged.any():
            counts = np.maximum(sums(plane[:1]>=2),sums(plane[:1]<=-2))[0]
            out[2] = max(out[2],int(counts[flagged].max()))
    return out


def veto(peak):
    return [peak[0]>4*96,peak[1]>0,peak[2]>=72]


def examine(pair,pts,report,stages):
    fixed=set(map(tuple,report['pairs']))
    stage={(r[0],r[1]) for r in stages.get('sync',[])}
    results=[]
    for ij in sorted(stage&fixed):
        context=gate['flanks'](fixed-{ij},pts,ij)
        if not context:
            continue
        residual=np.stack([gate['residual'](pair,point) for point in [ij,*context]])
        peak=checks(residual)
        ensure(peak==checks(-residual),'Asymmetric veto')
        results.append([*ij,peak])
    return len(stage&fixed),results


def summarize(cases,evidence):
    totals={'inspected':0,'supported':0,'prior':0,'errors':0,'withheld':[[0,0] for _ in range(3)]}
    for name,rows in cases.items():
        for label,r in rows.items():
            known=evidence[name][label]
            totals['inspected']+=r['sync']
            totals['supported']+=len(r['checked'])
            totals['prior']+=known['correct']
            totals['errors']+=len(known['wrong'])
            for i,j,peak in r['checked']:
                wrong = [i,j] in known['wrong']
                for k,on in enumerate(veto(peak)):
                    totals['withheld'][k][int(wrong)]+=int(on)
    return totals


def main(args):
    evidence=read('paired-edits.json')
    prior=read('flank-results.json')['cases']
    edits=read('rival-edits.json')
    cases={}
    for name,row,trace,_,_ in budget['inventory'](args.clock):
        if name not in evidence:
            continue
        ensure(row['split']=='development' and budget['fc'].category(row['case']) in
               ('edits','compression'),'Unexpected sample')
        observed,=[r for r in prior[name] if (r['group'],r['key'],r['variant'])==('codec','Y6','Y')]
        base,raw,rate=s['inputs'](row,args)
        pts=row['pts_ms']
        ref=s['decks'](args.ffmpeg,base[:1],pts[:1])
        cases[name]={}
        for label,stream,_,_ in pairs['delivered'](name,row,base,raw,rate,edits[name],observed):
            if args.stop_file and args.stop_file.exists():
                raise RuntimeError('Foreground work started')
            data=ref+s['decks'](args.ffmpeg,[stream],pts[1:])
            pair=[base[0],stream]
            stages,report=s['inspect'](args.baseline,data,pair,pts)
            ensure(a['checksum'](report)==evidence[name][label]['map_digest'],'Different native map')
            count,results=examine(pair,pts,report,stages)
            cases[name][label]=dict(sync=count,checked=results)
            print(name,label,count,len(results),file=sys.stderr,flush=True)
    ensure(cases.keys()==evidence.keys() and all(rows.keys()==evidence[n].keys()
           for n,rows in cases.items()),'Missing comparisons')
    data=dict(cases=cases,totals=summarize(cases,evidence))
    if args.verify:
        ensure(data==json.loads(args.verify.read_bytes()),'Different screen results')
    else:
        print(json.dumps(data,sort_keys=True))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('clock','ffmpeg','baseline'):
        p.add_argument(key,type=Path)
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--stop-file',type=Path)
    p.add_argument('--verify',type=Path)
    opts=p.parse_args()
    opts.checkpoints=opts.cache
    main(opts)
