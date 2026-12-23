# SPDX-License-Identifier: LGPL-2.1-or-later
"""Freeze a fitted 1/8 cutoff before trying other CRFs and new rectangles."""
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
import argparse
import json
import runpy
import sys

HERE = Path(__file__).resolve().parent
local = runpy.run_path(str(HERE/'sync-local.py'))
s,a,m,budget,ensure,read,screen=(local[k] for k in ('s','a','m','budget','ensure','read','screen'))


def fitted(row):
    return max(row[2:])*8 < 36864


def encode(raw,rate,quality):
    ff = m.ff
    def adjust(*args,data=None):
        options=list(args)
        if '-crf' in options:
            k=options.index('-crf')+1
            ensure(options[k]=='24','Unexpected base setting')
            options[k]=str(quality)
        return ff(*options,data=data)
    with patch.object(m,'ff',adjust):
        return a['encode'](raw,rate,'avc')


def decision(args,inputs,views,pts):
    features=views+s['decks'](args.ffmpeg,inputs[1:],pts[1:])
    stages,report=s['inspect'](args.baseline,features,inputs,pts)
    fixed=set(map(tuple,report['pairs']))
    n,checked=screen['examine'](inputs,pts,report,stages)
    flags=local['probe'](inputs,pts,fixed,checked)
    return dict(map_digest=a['checksum'](report),sha256=sha256(inputs[1]).hexdigest(),
                accepted=len(fixed),sync=n,checked=len(checked),flags=flags),fixed,checked


def fresh(args,row,name):
    entry=s['bench'].BY_ID[row['source']]
    path=m.source(entry,args.cache,args.cache,True,a['FLOOR'])
    raw=m.decode(path,m.N,True)
    ref=b''.join(raw)
    pts=row['pts_ms']
    ensure(sha256(ref).hexdigest()==row['decoded_sha256'][0],'Source changed')
    views=s['decks'](args.ffmpeg,[ref],pts[:1])
    results=[]
    for crf in (18,28,32):
        if args.stop_file and args.stop_file.exists():
            raise RuntimeError('Foreground work started')
        clean,stamps=encode(raw,row['rate'][1],crf)
        ensure(stamps==pts[1],'Changed clock')
        r,fixed,checks=decision(args,[ref,clean],views,pts)
        r.update(crf=crf,edits=[],wrong=sorted(p for p in fixed if p[0]!=p[1]),unchanged=[])
        results.append(r)
        # Select two adjacent original pictures in the middle of a supported run.
        # If unavailable, take a measured single and its successor, or a fixed pair.
        eligible={i for i,j,_ in checks if i==j and i+1<len(raw)}
        adjacent={i for i in eligible if i+1 in eligible}
        start=min(adjacent or eligible or {41},key=lambda i:(abs(i-len(raw)//2),i))
        delivery=raw.copy()
        regions=[]
        for index in (start,start+1):
            seed=sha256(f'controlled/{name}/{crf}/{index}'.encode()).digest()
            x,y=2*(seed[0]%121),2*(seed[1]%67)
            area=s['e']['region'](x,y,0)
            regions.append(area)
            b=bytearray(delivery[index])
            sign=1 if sum(b[k] for k in area)<128*len(area) else -1
            for k in area:
                b[k]=min(255,max(0,b[k]+sign*6))
            ensure(b!=delivery[index],'No source intervention')
            delivery[index]=bytes(b)
        changed,ts=encode(delivery,row['rate'][1],crf)
        ensure(ts==stamps,'Edit changed timing')
        test,pairs,_=decision(args,[ref,changed],views,pts)
        edits=[start,start+1]
        untouched=[i for i,area in zip(edits,regions,strict=True) if all(
                  changed[i*m.SIZE+k]==clean[i*m.SIZE+k] for k in area)]
        test.update(crf=crf,edits=edits,wrong=sorted((i,j) for i,j in pairs if i!=j or j in edits),
                    unchanged=untouched)
        results.append(test)
    return results


def tally(cases):
    out={}
    for rows in cases.values():
        for r in rows:
            key='edited' if r['edits'] else 'clean'
            v=out.setdefault(key,dict(trials=0,eligible=0,prior=0,wrong=0,caught=0,lost=0,
                                      checked=0,unchanged=0,wrong_unchanged=0))
            v['trials']+=1
            v['eligible']+=m.N-len(r['edits'])
            v['prior']+=r['accepted']-len(r['wrong'])
            v['wrong']+=len(r['wrong'])
            v['checked']+=r['checked']
            v['unchanged']+=len(r['unchanged'])
            v['wrong_unchanged']+=sum(j in r['unchanged'] for i,j in r['wrong'])
            for f in r['flags']:
                if fitted(f):
                    v['caught' if tuple(f[:2]) in set(map(tuple,r['wrong'])) else 'lost']+=1
    return out


def main(args):
    cases={}
    for name,row,_,_,_ in budget['inventory'](args.clock):
        if row['split']!='development' or row['case']!='avc':
            continue
        ensure(s['bench'].BY_ID[row['source']]['kind']=='progressive','Wrong kind')
        cases[name]=fresh(args,row,name)
        print(name,tally({name:cases[name]}),file=sys.stderr,flush=True)
    ensure(len(cases)==5,'Missing source')
    result=dict(cases=cases,totals=tally(cases))
    if args.verify:
        ensure(json.loads(json.dumps(result))==json.loads(args.verify.read_bytes()),'Results differ')
    else:
        print(json.dumps(result,sort_keys=True))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('clock','ffmpeg','baseline'):
        p.add_argument(key,type=Path)
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--stop-file',type=Path)
    p.add_argument('--verify',type=Path)
    main(p.parse_args())
