# SPDX-License-Identifier: LGPL-2.1-or-later
"""Cross-check all proposed measurements against the bounded Rust implementation."""
from hashlib import sha256
from pathlib import Path
import argparse
import json
import runpy
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
tally = runpy.run_path(str(HERE/'history-tally.py'))
t, gate, ensure, read = (tally[k] for k in ('trial','gate','ensure','read'))
s,a,m,budget = (t[k] for k in ('s','a','m','budget'))


def streaks(error):
    """Independent sign-specific counts from four line directions."""
    sign = (gate['excess'](np.abs(error))>=3)*np.sign(error[0])
    strength = []
    for base,scale in [(0,1),(36864,2),(46080,2)]:
        w,h,n = 256//scale,144//scale,12//scale
        plane = sign[base:base+w*h].reshape(h,w)
        best = 0
        # Horizontal and transposed horizontal, then both diagonals.
        for view,diag in ((plane,False),(plane.T,False),(plane,True),(plane[:,::-1],True)):
            length = view.shape[0]-n+1 if diag else view.shape[0]
            for value in (-1,1):
                total = np.zeros((length,view.shape[1]-n+1),dtype=np.uint8)
                for j in range(n):
                    y = j if diag else 0
                    total += view[y:y+length,j:j+total.shape[1]]==value
                best = max(best,int(total.max()))
        strength.append(best*scale)
    return strength


def measure(exe,pair,site,anchors):
    points = [site,*anchors]
    frames = [[raw[k*m.SIZE:(k+1)*m.SIZE] for raw,k in zip(pair,ij,strict=True)] for ij in points]
    def invoke(direction):
        data = b''.join(frame for row in frames for frame in row[::direction])
        return json.loads(subprocess.check_output([exe],input=data,timeout=12))
    result = invoke(1)
    ensure(result==invoke(-1),'Asymmetric Rust measurements')
    err = np.stack([gate['residual'](pair,k) for k in points])
    ensure(result[1]==streaks(err),'Different directional counts')
    return result


def passes(peaks,lines):
    v = gate['votes'](peaks)
    clear = bool(lines) and max(lines)<9
    return dict(streaks=clear,combined=v['combined'] and clear,pixels=v['pixels'] and clear)


def checks(args,source):
    tally['verify'](source)
    edits,isolates,targets = [read(k+'.json') for k in ('rival-edits','rival-isolate','neighbor-stripes')]
    output = {}
    for name,row,trace,_,_ in budget['inventory'](args.clock):
        if name not in source['cases']:
            continue
        ensure(row['split']=='development' and budget['fc'].category(row['case']) in
               ('edits','compression'),'Unexpected comparison')
        if args.stop_file and args.stop_file.exists():
            raise RuntimeError('Foreground work started')
        base,raw,rate = s['inputs'](row,args)
        edit = edits[name]
        iso = isolates[name]['Y56']
        hybrid = s['isolated'](raw,rate,row,base,edit['edits']['Y56'],edit['ij'][1],edit['xy'],iso['sha256'])
        fixed = (set(map(tuple,trace['pairs']))-set(map(tuple,iso['lost'])))|set(map(tuple,iso['gained']))
        rows = source['cases'][name]
        out = []
        cursor = None
        for r in rows:
            if args.stop_file and args.stop_file.exists():
                raise RuntimeError('Foreground work started')
            if r['kind']=='clean':
                pair = hybrid
            else:
                key = (r['kind'],tuple(r['altered']))
                if key!=cursor:
                    controls = iter(t['controls'](hybrid,name,key[1],key[0],targets['cases'][name]))
                    cursor = key
                variant,pair,_ = next(controls)
                ensure(variant==r['variant'],'Order changed')
            ensure(sha256(pair[1]).hexdigest()==r['digest'] and r['before']==iso['map_digest'],
                   'Input or original map changed')
            lines = []
            for p in r['proposals']:
                context = gate['flanks'](fixed,row['pts_ms'],p['site'])
                ensure(context==list(map(tuple,p['anchors'])) and context,'Different anchors')
                scores,directions = measure(args.rust,pair,p['site'],context)
                ensure(scores==p['peaks'],'Different Rust patch measurements')
                lines.append(directions)
            out.append(lines)
        print(name,len(rows),sum(map(len,out)),file=sys.stderr,flush=True)
        output[name]=out
    ensure(output.keys()==source['cases'].keys(),'Missing cases')
    return output


def summarize(source,results):
    counts = {}
    for name,rows in source['cases'].items():
        for r,lines in zip(rows,results[name],strict=True):
            totals = counts.setdefault(r['kind'],{k:[0,0] for k in ('combined','pixels','streaks')})
            for p,values in zip(r['proposals'],lines,strict=True):
                ensure(len(values)==3 and all(0<=v<=12 for v in values),'Bad line counts')
                for k,ok in passes(p['peaks'],values).items():
                    totals[k][int(not p['valid'])]+=int(ok)
    return counts


def run(args):
    source = read('history-results.json')
    results = checks(args,source)
    data = dict(source=a['checksum'](source),lines=results,totals=summarize(source,results))
    if args.verify:
        ensure(data==json.loads(args.verify.read_bytes()),'Different results')
    else:
        print(json.dumps(data,sort_keys=True))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('clock',type=Path)
    p.add_argument('rust',type=Path)
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--stop-file',type=Path)
    p.add_argument('--verify',type=Path)
    args=p.parse_args()
    args.checkpoints=args.cache
    run(args)
