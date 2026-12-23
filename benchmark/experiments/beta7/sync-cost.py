# SPDX-License-Identifier: LGPL-2.1-or-later
"""How many accepted clean development pairs would a local veto remove?"""
from hashlib import sha256
from pathlib import Path
import argparse
import json
import runpy
import sys

HERE=Path(__file__).resolve().parent
screen=runpy.run_path(str(HERE/'sync-screen.py'))
s,a,m,budget,ensure,read = (screen[k] for k in ('s','a','m','budget','ensure','read'))
bench=s['bench']
TESTS={'avc','hevc10','downscale','crushed','ticker','levels','freeze','blackout',
       'tff_bwdif','tff_yadif','bff_bwdif','bff_yadif'}


def frames(args,row):
    entry=bench.BY_ID[row['source']]
    path=m.source(entry,args.cache,args.checkpoints,True,a['FLOOR'])
    ref=m.decode(path,m.N,True)
    case=row['case']
    if case in m.CASES:
        return a['delivered'](ref,None,row)
    raw,ids,rate,_=bench.fields.render(ref,path,entry['kind'],args.checkpoints,case)
    ensure(ids==row['lineage'] and [bench.fields.ref_rate(entry['kind'],case),rate]==row['rate'],
           'Different field lineage or rate')
    stream,ts=a['encode'](raw,rate,case)
    pair=[b''.join(ref),stream]
    ensure(ts==row['pts_ms'][1] and [sha256(v).hexdigest() for v in pair]==row['decoded_sha256'],
           'Different field delivery')
    return pair


def selected(args):
    known=read('paired-edits.json')
    for name,row,trace,accepted,_ in budget['inventory'](args.clock):
        if (row['split']!='development' or name in known or row['case'] not in TESTS
                or bench.BY_ID[row['source']]['kind']!='progressive' or not accepted
                or any(i!=j for i,j in accepted)):
            continue
        x,y=row['pts_ms']
        if len(x)==len(y) and 12<=len(x)<=256 and len(accepted)<len(x) and all(
                abs(i-j)<=1 for i,j in zip(x,y,strict=True)):
            ensure(accepted<=budget['fc'].validate_truth(row),'Incorrect initial pair')
            yield name,row,trace


def measure(args,row,trace):
    pts=row['pts_ms']
    pair=frames(args,row)
    data=s['decks'](args.ffmpeg,pair,pts)
    stages,fields=s['inspect'](args.baseline,data,pair,pts)
    ensure(all(trace[k]==fields[k] for k in fields),'Previously measured map changed')
    count,peaks=screen['examine'](pair,pts,fields,stages)
    totals=[sum(screen['veto'](p)[k] for _,_,p in peaks) for k in range(3)]
    return dict(accepted=len(fields['pairs']),sync=count,checked=len(peaks),loss=totals,
                withheld=[[i,j,p] for i,j,p in peaks if any(screen['veto'](p))],
                digest=a['checksum'](fields))


def totals(cases):
    out={}
    for item in cases.values():
        for k in ('accepted','sync','checked'):
            out[k]=out.get(k,0)+item[k]
        for i,k in enumerate(['raw','history','coherent']):
            out[k]=out.get(k,0)+item['loss'][i]
            ensure(sum(screen['veto'](p)[i] for _,_,p in item['withheld'])==item['loss'][i],
                   'Wrong losses')
    return out


def main(args):
    cases={}
    version=a['checksum']([m.sha(f) for f in [args.ffmpeg,args.baseline,args.clock,Path(__file__),
              HERE/'sync-screen.py',HERE/'history-gate.py',HERE/'stage-trace.py',HERE/'vote-audit.py',
              Path(m.__file__),Path(bench.fields.__file__)]])
    for name,row,trace in selected(args):
        if args.stop_file and args.stop_file.exists():
            raise RuntimeError('Foreground work started')
        key=a['checksum']([version,row['decoded_sha256'],row['pts_ms'],trace])
        cases[name]=a['checkpoint'](args.checkpoints/(name+'.json'),key,lambda:measure(args,row,trace))
        print(name,cases[name]['checked'],cases[name]['loss'],file=sys.stderr,flush=True)
    ensure(len(cases)==39,'Missing cases')
    result=dict(cases=cases,totals=totals(cases))
    if args.verify:
        ensure(json.loads(args.verify.read_bytes())==result,'Control results differ')
    else:
        print(json.dumps(result,sort_keys=True))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('clock','ffmpeg','baseline'):
        p.add_argument(key,type=Path)
    for key in ('cache','checkpoints'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--stop-file',type=Path)
    p.add_argument('--verify',type=Path)
    opts=p.parse_args()
    opts.checkpoints.mkdir(parents=True,exist_ok=True)
    main(opts)
