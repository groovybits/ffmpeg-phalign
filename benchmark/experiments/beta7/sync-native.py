# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validate the original fresh-control maps with both preview tools in both orders."""
from pathlib import Path
from unittest.mock import patch
import argparse
import json
import runpy
import shutil
import sys

HERE=Path(__file__).resolve().parent
challenge=runpy.run_path(str(HERE/'sync-challenge.py'))
s,m,a,ensure,budget,read=(challenge[k] for k in ('s','m','a','ensure','budget','read'))
native=challenge['local']['pairs']['native']


def run(args):
    tools=[args.build/k for k in ('framealign','ffmpeg')]
    evidence=read('sync-challenge.json')
    files=[Path(__file__),HERE/'sync-challenge.py',HERE/'rival-actual.py',args.clock,args.ffmpeg,
           args.baseline,Path(m.__file__),Path(native['compare'].__file__),*tools,
           *[Path(shutil.which(k)) for k in ('ffmpeg','ffprobe')]]
    version=a['checksum']([m.sha(f) for f in files])
    seen={}
    outputs={}
    original=challenge['decision']
    for name,row,_,_,_ in budget['inventory'](args.clock):
        if row['split']!='development' or row['case']!='avc':
            continue
        rows=evidence['cases'][name]
        checked=[]
        def actual(opts,inputs,views,pts):
            if args.stop_file and args.stop_file.exists():
                raise RuntimeError('Foreground work started')
            result=original(opts,inputs,views,pts)
            label=name+'-'+str(len(checked))
            expected=rows[len(checked)]['map_digest']
            ensure(result[0]['map_digest']==expected,'Unexpected observer map')
            key=a['checksum']([version,pts,row['rate'],*[challenge['sha256'](v).hexdigest() for v in inputs]])
            if key not in seen:
                def measure():
                    decks=[[v[k:k+m.SIZE] for k in range(0,len(v),m.SIZE)] for v in inputs]
                    report=native['maps'](tools,decks,pts,row['rate'])
                    ensure(a['checksum'](report)==expected,'Map, distances or pixels differ')
                    return expected
                digest=a['checkpoint'](args.checkpoints/(label+'.json'),key,measure)
                seen[key]=label,digest
            used,digest=seen[key]
            ensure(digest==expected,'Identical delivery changed map')
            checked.append(dict(verified_by=used,map_digest=digest))
            print(label,used,file=sys.stderr,flush=True)
            return result
        with patch.dict(challenge['fresh'].__globals__,decision=actual):
            trial=challenge['fresh'](args,row,name)
        ensure(json.loads(json.dumps(trial))==rows,'Test data changed')
        outputs[name]=checked
    ensure(len(seen)==27 and sum(map(len,outputs.values()))==30,'Coverage changed')
    if args.verify:
        ensure(outputs==json.loads(args.verify.read_bytes()),'Proof changed')
    else:
        print(json.dumps(outputs,sort_keys=True))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('clock','ffmpeg','baseline','build'):
        p.add_argument(key,type=Path)
    for key in ('cache','checkpoints'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--stop-file',type=Path)
    p.add_argument('--verify',type=Path)
    args=p.parse_args()
    args.checkpoints.mkdir(exist_ok=True,parents=True)
    run(args)
