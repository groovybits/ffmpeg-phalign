# SPDX-License-Identifier: LGPL-2.1-or-later
"""Isolate why two adjacent source edits were returned as exact pairs by the unchanged matcher."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy
import shutil
import sys

HERE = Path(__file__).resolve().parent
flank = runpy.run_path(str(HERE/'flank-trial.py'))
s,a,m,budget,ensure,probe,read = (flank[k] for k in ('s','a','m','budget','ensure','probe','read'))
native = runpy.run_path(str(HERE/'rival-actual.py'))


def replace(base,delivery,positions):
    out = bytearray(base)
    for k in positions:
        start = k*m.SIZE
        out[start:start+m.SIZE]=delivery[start:start+m.SIZE]
    return bytes(out)


def delivered(name,row,base,raw,rate,edit,observed):
    points = (tuple(observed['site']),tuple(edit['ij']))
    (i,j),(u,v) = points
    ensure(i==j and u==v and j+1==v,'Different coordinates')
    one = probe['region'](raw[j],points[0],name,'codec',0)
    two = bytearray(raw[v])
    for k in s['e']['region'](*edit['xy'],0):
        two[k]=min(255,max(0,two[k]+edit['edits']['Y6']['step']))
    regions = [[k for k,(x,y) in enumerate(zip(raw[t],new,strict=True)) if x!=y]
               for t,new in ((j,one),(v,two))]
    ensure(all(regions),'No source change')
    def encode(mask):
        src=list(raw)
        if mask&1:
            src[j]=one
        if mask&2:
            src[v]=bytes(two)
        stream,ts=a['encode'](src,rate,row['case'])
        ensure(ts==row['pts_ms'][1],'Different timing after encode')
        return stream
    yield 'original',base[1],[],regions
    yield 'first',encode(1),[points[0]],regions
    second=encode(2)
    ensure(sha256(second).hexdigest()==edit['edits']['Y6']['sha256'],'Second edit differs')
    yield 'second',second,[points[1]],regions
    both=encode(3)
    ensure(sha256(both).hexdigest()==observed['digest'],'Double edit differs')
    yield 'both',both,list(points),regions
    for label,indices in [('first-only',[0]),('second-only',[1]),('both-only',[0,1])]:
        changed = [points[k] for k in indices]
        yield label,replace(base[1],both,[p[1] for p in changed]),changed,regions


def investigate(args,name,row,trace,observed,tools,version):
    base,raw,rate=s['inputs'](row,args)
    pts=row['pts_ms']
    ref=s['decks'](args.ffmpeg,base[:1],pts[:1])
    edit=read('rival-edits.json')[name]
    old=read('rival-actual.json')[name]['Y6']
    points=[tuple(observed['site']),tuple(edit['ij'])]
    output={}
    for label,stream,excluded,regions in delivered(name,row,base,raw,rate,edit,observed):
        if args.stop_file and args.stop_file.exists():
            raise RuntimeError('Foreground work started')
        pair=[base[0],stream]
        data=ref+s['decks'](args.ffmpeg,[stream],pts[1:])
        stages,fields=s['inspect'](args.baseline,data,pair,pts)
        digest=a['checksum'](fields)
        if label=='original':
            ensure(all(fields[k]==trace[k] for k in fields),'Clean native map differs')
        elif label=='second':
            ensure(digest==old['map_digest'],'Prior single edit differs')
        else:
            if label=='both':
                ensure(observed['before']==digest,'Prior double edit differs')
            def test():
                decks=[[source[f:f+m.SIZE] for f in range(0,len(source),m.SIZE)] for source in pair]
                report=native['maps'](tools,decks,pts,row['rate'])
                # The native checker represents coordinates as tuples, the observer uses arrays.
                report['pairs'] = [list(p) for p in report['pairs']]
                ensure(report==fields,'Different CLI or filter map, distances or pin bytes')
                return a['checksum'](report)
            key=a['checksum']([version,pts,row['rate'],label,digest,*[sha256(v).hexdigest() for v in pair]])
            result=a['checkpoint'](args.checkpoints/(name+'-'+label+'.json'),key,test)
            ensure(result==digest,'Wrong native result')
        accepted=set(map(tuple,fields['pairs']))
        truth=budget['fc'].validate_truth(row)-set(excluded)
        changes=[]
        for (i,j),area in zip(points,regions,strict=True):
            x=j*m.SIZE
            deltas=[abs(base[1][x+k]-stream[x+k]) for k in area]
            changes.append([len(area),sum(v!=0 for v in deltas),max(deltas)])
        output[label]=dict(excluded=excluded,changed=changes,eligible=len(truth),correct=len(accepted&truth),
                          wrong=sorted(accepted-truth),returned=[p in accepted for p in points],
                          stages=[s['locate'](stages,list(p)) for p in points],
                          sha256=sha256(stream).hexdigest(),map_digest=digest)
        print(name,label,output[label]['returned'],output[label]['wrong'],changes,file=sys.stderr,flush=True)
    return output


def run(args):
    tools=[args.build/k for k in ('framealign','ffmpeg')]
    version=a['checksum']([m.sha(k) for k in [Path(__file__),*tools,Path(native['compare'].__file__),
               Path(m.__file__),HERE/'stage-trace.py',HERE/'rival-actual.py',HERE/'history-pressure.py',
               args.baseline,args.clock,args.ffmpeg,*[Path(shutil.which(k)) for k in ('ffprobe','ffmpeg')]]])
    prior=read('flank-results.json')['cases']
    records={}
    for name,row,trace,_,_ in budget['inventory'](args.clock):
        if name not in prior:
            continue
        ensure(row['split']=='development' and budget['fc'].category(row['case']) in
               ('edits','compression'),'Unexpected test')
        choices=[r for r in prior[name] if (r['group'],r['key'],r['variant'])==('codec','Y6','Y')]
        ensure(len(choices)==1,'Ambiguous selection')
        records[name]=investigate(args,name,row,trace,choices[0],tools,version)
    ensure(len(records)==2 and all(len(r)==7 for r in records.values()),'Incomplete')
    if args.verify:
        ensure(json.loads(json.dumps(records))==json.loads(args.verify.read_bytes()),'Different results')
    else:
        print(json.dumps(records,sort_keys=True))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('clock','ffmpeg','baseline','build'):
        p.add_argument(key,type=Path)
    for key in ('cache','checkpoints'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--stop-file',type=Path)
    p.add_argument('--verify',type=Path)
    opts=p.parse_args()
    opts.checkpoints.mkdir(parents=True,exist_ok=True)
    run(opts)
