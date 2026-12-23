# SPDX-License-Identifier: LGPL-2.1-or-later
"""Try a shifted support window only on the previously identified same-clock losses."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
probe = runpy.run_path(str(HERE/'history-pressure.py'))
s,a,m,ensure,budget,read = (probe[k] for k in ('s','a','m','ensure','budget','read'))
focus = runpy.run_path(str(HERE/'neighbor-focus.py'))


def variants(name,row,base,raw,rate,edit,tests,anchors):
    yield 'original','none','none',base,(),anchors,None
    for key,observed in tests.items():
        targets = [p[:2] for p in observed['lost'] if 'sync' in p[2]]
        ensure(len(targets)==1,'Expected one same-clock loss')
        ij=tuple(targets[0])
        altered=tuple(edit['ij'])
        i,j=ij
        u,v=altered
        ensure(i==j and u==v==j+1,'Unexpected substitution')
        rec=edit['edits'][key]
        encoded=s['encode'](raw,rate,row,v,edit['xy'],0,rec['step'],rec['sha256'])
        yield 'encoded',key,'none',[base[0],encoded],(altered,),None,ij
        start=v*m.SIZE
        hybrid=[base[0],base[1][:start]+encoded[start:start+m.SIZE]+base[1][start+m.SIZE:]]
        yield 'isolated',key,'none',hybrid,(altered,),observed['after'],ij
        for variant,plane,step in focus['LEVELS']:
            changed=focus['edit_center'](name,ij,plane,step,hybrid)
            yield 'center',key,variant,changed,(altered,ij),None,ij
        for plane,channel in enumerate(('Y','Cb','Cr')):
            src=list(raw)
            b=bytearray(src[v])
            for pos in s['e']['region'](*edit['xy'],0):
                b[pos]=min(255,max(0,b[pos]+rec['step']))
            src[v]=bytes(b)
            src[j]=probe['region'](src[j],ij,name,'codec',plane)
            stream,pts=a['encode'](src,rate,row['case'])
            ensure(pts==row['pts_ms'][1],'Changed PTS')
            yield 'codec',key,channel,[base[0],stream],(altered,ij),None,ij


def measure(args,name,row,trace,tests,edit):
    base,raw,rate=s['inputs'](row,args)
    pts=row['pts_ms']
    ref=s['decks'](args.ffmpeg,base[:1],pts[:1])
    original=a['checksum']({k:trace[k] for k in ('pairs','distance','pins')})
    ensure(all(r['before']==original for r in tests.values()),'Map changed')
    native=read('rival-actual.json')[name]
    result=[]
    for group,key,variant,pair,excluded,expected,site in variants(name,row,base,raw,rate,edit,tests,original):
        if args.stop_file and args.stop_file.exists():
            raise RuntimeError('Foreground work started')
        data=ref+s['decks'](args.ffmpeg,pair[1:],pts[1:])
        stages,old=s['inspect'](args.baseline,data,pair,pts)
        retry,new=s['inspect'](args.trial,data,pair,pts)
        ensure(stages['initial']==retry['initial'] and stages['hints']==retry['hints']
               and stages['retained']==retry['retained'],'Change earlier than same-clock stage')
        if group=='encoded':
            expected=native[key]['map_digest']
            encoded=pair[1]
        if expected:
            ensure(a['checksum'](old)==expected,'Recorded baseline changed')
        before,after=[set(map(tuple,r['pairs'])) for r in (old,new)]
        distances=dict(zip(map(tuple,old['pairs']),old['distance'],strict=True))
        ensure(all(distances.get(tuple(p),d)==d for p,d in zip(new['pairs'],new['distance'],strict=True)),
               'Changed common pair distance')
        truth=budget['fc'].validate_truth(row)-set(excluded)
        gained=(after-before)&truth
        same=False
        if group=='codec':
            j=site[1]
            same=pair[1][j*m.SIZE:(j+1)*m.SIZE]==encoded[j*m.SIZE:(j+1)*m.SIZE]
        result.append(dict(group=group,key=key,variant=variant,digest=sha256(pair[1]).hexdigest(),
                           before=a['checksum'](old),after=a['checksum'](new),eligible=len(truth),
                           prior=len(before&truth),prior_wrong=sorted(before-truth),
                           lost=sorted((before-after)&truth),added=sorted(gained),
                           wrong=sorted((after-before)-truth),rescued=site in gained,
                           same=same,site=site,excluded=excluded))
    return result


def summarize(cases):
    totals={}
    for rows in cases.values():
        for r in rows:
            v=totals.setdefault(r['group'],dict(trials=0,prior=0,prior_wrong=0,eligible=0,lost=0,
                                                  added=0,wrong=0,rescued=0,same=0))
            v['trials']+=1
            for key in ('prior','eligible','rescued','same'):
                v[key]+=int(r[key])
            for key in ('lost','added','wrong','prior_wrong'):
                v[key]+=len(r[key])
    return totals


def run(args):
    observations,edits=read('stage-results.json'),read('rival-edits.json')
    cases={}
    for name,row,trace,_,_ in budget['inventory'](args.clock):
        tests={k:r for k,r in observations.get(name,{}).items() if r['windows']}
        if not tests:
            continue
        ensure(row['split']=='development' and budget['fc'].category(row['case']) in
               ('edits','compression'),'Unexpected comparison')
        cases[name]=measure(args,name,row,trace,tests,edits[name])
        print(name,len(cases[name]),file=sys.stderr,flush=True)
    totals=summarize(cases)
    ensure({k:v['trials'] for k,v in totals.items()}==
           dict(original=2,encoded=6,isolated=6,center=24,codec=18),'Incomplete')
    data=dict(cases=cases,totals=totals)
    if args.verify:
        ensure(json.loads(json.dumps(data))==json.loads(args.verify.read_bytes()),'Results differ')
    else:
        print(json.dumps(data,sort_keys=True))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('clock','ffmpeg','baseline','trial'):
        p.add_argument(key,type=Path)
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--verify',type=Path)
    p.add_argument('--stop-file',type=Path)
    args=p.parse_args()
    args.checkpoints=args.cache
    run(args)
