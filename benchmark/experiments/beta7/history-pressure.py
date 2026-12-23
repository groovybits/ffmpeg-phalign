# SPDX-License-Identifier: LGPL-2.1-or-later
"""Test the frozen line rule on rotated details and on actual re-encodes."""
from hashlib import sha256
import argparse
import json
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
line = runpy.run_path(str(HERE/'history-rust.py'))
t,gate,s,m,a,budget,read,ensure = (line[k] for k in ('t','gate','s','m','a','budget','read','ensure'))
SHAPES = ('vertical','diagonal','island','codec')


def region(image,site,name,kind,plane):
    i,j=site
    seed=sha256(f'new-region/{name}/{i}/{j}/{kind}'.encode()).digest()
    x,y=2*(seed[0]%121),2*(seed[1]%67)
    scale=1 if plane==0 else 2
    out=bytearray(image)
    sign=1 if seed[2]%2 else -1
    for k,pos in enumerate(s['e']['region'](x,y,plane)):
        v,u=divmod(k,16//scale)
        if kind=='vertical' and (u*scale)//2!=seed[3]%8:
            continue
        if kind=='diagonal' and ((u*scale)//2)!=((v*scale)//2)+1:
            continue
        if kind=='island' and max(u*scale,v*scale)>=4:
            continue
        delta=sign*dict(vertical=6,diagonal=6,island=8,codec=6)[kind]
        out[pos]=min(255,max(0,out[pos]+delta))
    ensure(out!=image,'No intervention')
    return bytes(out)


def variants(args,name,row,base,raw,rate,edit,sites,isolate):
    j=edit['ij'][1]
    recipe=edit['edits']['Y56']
    changed=list(raw)
    frame=bytearray(changed[j])
    for pos in s['e']['region'](*edit['xy'],0):
        frame[pos]=min(255,max(0,frame[pos]+recipe['step']))
    changed[j]=bytes(frame)
    def encode(images):
        stream,pts=a['encode'](images,rate,row['case'])
        ensure(pts==row['pts_ms'][1],'Unexpected clock change')
        return stream
    delivery=encode(changed)
    ensure(sha256(delivery).hexdigest()==recipe['sha256'],'Source encode differs')
    x,y=j*m.SIZE,(j+1)*m.SIZE
    hybrid=base[1][:x]+delivery[x:y]+base[1][y:]
    ensure(sha256(hybrid).hexdigest()==isolate['sha256'],'Isolated input differs')
    yield 'encoded',None,None,[base[0],delivery],False
    for site in sites:
        i,k=site
        x,y=k*m.SIZE,(k+1)*m.SIZE
        ensure(changed[k]==base[0][i*m.SIZE:(i+1)*m.SIZE],'Unexpected source coordinate')
        for kind in SHAPES:
            for plane in range(3):
                if args.stop_file and args.stop_file.exists():
                    raise RuntimeError('Foreground work started')
                if kind=='codec':
                    images=changed.copy()
                    images[k]=region(images[k],site,name,kind,plane)
                    data=encode(images)
                    same=data[x:y]==delivery[x:y]
                else:
                    data=hybrid[:x]+region(hybrid[x:y],site,name,kind,plane)+hybrid[y:]
                    same=False
                yield kind,site,plane,[base[0],data],same


def evaluate(args,name,row,source,edits,isolate,prior,after):
    base,raw,rate=s['inputs'](row,args)
    sites=sorted(tuple(p['site']) for p in source[0]['proposals'])
    ensure(source[0]['kind']=='clean' and all(p['valid'] for p in source[0]['proposals']),
           'Not a selected rescue')
    reference=s['decks'](args.ffmpeg,base[:1],row['pts_ms'][:1])
    tests=[]
    for kind,site,plane,pair,same in variants(args,name,row,base,raw,rate,edits,sites,isolate):
        record,baseline=t['trial'](args,row,reference,pair,None)
        if kind=='encoded':
            ensure(record['before']==prior['map_digest'] and record['after']==after['map_digest'],
                   'Different previously measured encode')
        for p in record['proposals']:
            if p['anchors']:
                peaks,lines=line['measure'](args.rust,pair,p['site'],p['anchors'])
                ensure(peaks==p['peaks'],'Different Rust measurements')
            else:
                lines=[]
            p['lines']=lines
        # Truth and intervention coordinates are for scoring only.
        truth=budget['fc'].validate_truth(row)-{tuple(edits['ij']),site}
        fixed=set(map(tuple,baseline['pairs']))
        for p in record['proposals']:
            p['valid']=p['site'] in truth
        record.update(kind=kind,site=site,plane=plane,same=same,eligible=len(truth),
                      prior_wrong=sorted(fixed-truth))
        tests.append(record)
    return tests


def summarize(cases):
    totals={}
    for records in cases.values():
        for r in records:
            v=totals.setdefault(r['kind'],dict(trials=0,eligible=0,prior=0,prior_wrong=0,same=0,
                                              retry=[0,0],combined=[0,0],pixels=[0,0],streaks=[0,0]))
            v['trials']+=1
            v['same']+=int(r['same'])
            v['eligible']+=r['eligible']
            v['prior']+=r['prior']-len(r['prior_wrong'])
            v['prior_wrong']+=len(r['prior_wrong'])
            for p in r['proposals']:
                k=int(not p['valid'])
                v['retry'][k]+=1
                for method,ok in line['passes'](p['peaks'],p['lines']).items():
                    v[method][k]+=int(ok)
    return totals


def main(args):
    source=read('history-results.json')
    line['tally']['verify'](source)
    edits,isolates,prior=[read('rival-'+key+'.json') for key in ('edits','isolate','actual')]
    after=read('neighbor-native.json')['encoded']
    cases={}
    for name,row,_,_,_ in budget['inventory'](args.clock):
        if name not in source['cases']:
            continue
        if args.stop_file and args.stop_file.exists():
            raise RuntimeError('Foreground work started')
        ensure(row['split']=='development' and budget['fc'].category(row['case']) in
               ('edits','compression'),'Unexpected case')
        cases[name]=evaluate(args,name,row,source['cases'][name],edits[name],isolates[name]['Y56'],
                             prior[name]['Y56'],after[name]['encoded/Y56'])
        print(name,len(cases[name]),file=sys.stderr,flush=True)
    results=summarize(cases)
    ensure({k:v['trials'] for k,v in results.items()}==dict(encoded=5,**{k:24 for k in SHAPES}),
           'Missing trials')
    data=dict(cases=cases,totals=results)
    if args.verify:
        ensure(json.loads(json.dumps(data))==json.loads(args.verify.read_bytes()),'Results differ')
    else:
        print(json.dumps(data,sort_keys=True))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('clock','ffmpeg','baseline','retry','rust'):
        p.add_argument(key,type=Path)
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--stop-file',type=Path)
    p.add_argument('--verify',type=Path)
    opts=p.parse_args()
    opts.checkpoints=opts.cache
    main(opts)
