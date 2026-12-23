# SPDX-License-Identifier: LGPL-2.1-or-later
"""Look for repeated two-picture reversals. Research proposals only."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import argparse
import json
import runpy
import shutil
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
audit = runpy.run_path(str(HERE/'order-bound.py'))
a = runpy.run_path(str(HERE/'vote-audit.py'))
bench, m, ensure = (a[k] for k in ('bench','m','ensure'))
fc = audit['fc']
AREA = 256*144


def eligible(pts):
    x,y = pts
    return (len(x)==len(y) and 6<=len(x)<=300 and
            all(abs((i-x[0])-(j-y[0]))<=1 for i,j in zip(x,y)))


def distances(left,right):
    # Five narrow diagonals. Absent neighbors get a sentinel distance.
    inputs = [np.frombuffer(deck,dtype=np.uint8).reshape(-1,m.SIZE)[:,:AREA]
              .reshape(-1,144,256).astype(np.int16) for deck in (left,right)]
    n = len(inputs[0])
    costs = np.full((n,5,10),np.iinfo(np.int32).max,dtype=np.int32)
    for d in range(-2,3):
        x,y = max(-d,0),max(d,0)
        size = n-abs(d)
        diff = np.abs(inputs[0][x:x+size]-inputs[1][y:y+size])
        # Three rows of 48 lines. Columns have widths 85,86,85.
        strips = diff.reshape(size,3,48,256).sum(2,dtype=np.int32)
        sums = np.add.reduceat(strips,[0,85,171],axis=2,dtype=np.int32)
        costs[x:x+size,d+2,:9] = sums.reshape(size,9)
        costs[x:x+size,d+2,9] = sums.sum((1,2))
    return costs


def witnesses(costs):
    # Require a *unique* best match within two steps in both directions
    # for both crossed pairs, in the whole frame and two separated regions.
    n = len(costs)
    columns = np.full_like(costs,np.iinfo(np.int32).max)
    for d in range(-2,3):
        x,y = max(-d,0),max(d,0)
        columns[y:y+n-abs(d),2-d] = costs[x:x+n-abs(d),2+d]
    def unique(data):
        return np.partition(data,1,axis=1)[:,1]
    row, col = unique(costs), unique(columns)
    fwd = costs[:-1,3]
    back = costs[1:,1]
    win = ((fwd<row[:-1]) & (fwd<col[1:]) & (back<row[1:]) & (back<col[:-1]))
    result = {}
    for k in np.flatnonzero(win[:,9]):
        regions = list(map(int,np.flatnonzero(win[k,:9])))
        if any(abs(i//3-j//3)+abs(i%3-j%3)>=2 for i in regions for j in regions):
            result[int(k)] = [sum(1<<i for i in regions),int(fwd[k,9]),int(back[k,9])]
    return result


def propose(raw, fixed):
    # Three consecutive swaps, either phase. Never synthesize a missing swap.
    raw = {int(k):v for k,v in raw.items()}
    stable = {j for i in raw if i+2 in raw and i+4 in raw for j in (i,i+2,i+4)}
    ensure(all(i+1 not in stable for i in stable),'Overlapping swaps')
    hints, forward = set(),set()
    for i in stable:
        _,x,y = raw[i]
        choices = [(i,i+1),(i+1,i)]
        hints.update(choices)
        if x==y:
            continue
        p = choices[int(x>y)]
        if all((p[0]-a)*(p[1]-b)>0 for a,b in fixed):
            forward.add(p)
    ensure(audit['ordered'](fixed|forward),'Crossed locked map')
    return hints,forward


def generate(args,row):
    ensure(row['split'] in ('development','evaluation'),'Split')
    def load(ident):
        item = bench.BY_ID[ident]
        ensure(item['split']==row['split'],'Source split changed')
        path = m.source(item,args.cache,args.cache,True,a['FLOOR'])
        kind = item['kind']
        ref = (m.decode(path,m.N,True) if kind=='progressive' else
               bench.fields.native(path,kind,args.cache))
        return path,kind,ref
    path,kind,ref = load(row['source'])
    case = row['case']
    if case in m.CASES:
        other = load(bench.BY_ID[row['source']]['other'])[2] if case=='unrelated' else None
        pair = a['delivered'](ref,other,row)
    else:
        raw,ids,rate,_ = bench.fields.render(ref,path,kind,args.cache,case)
        ensure(ids==row['lineage'] and [bench.fields.ref_rate(kind,case),rate]==row['rate'],
               'Field lineage or rate')
        stream,times = a['encode'](raw,rate,case)
        ensure(times==row['pts_ms'][1],'Field times')
        pair = [b''.join(ref),stream]
    ensure([sha256(v).hexdigest() for v in pair]==row['decoded_sha256'],'Different decoded pixels')
    return pair


def run(args):
    version = a['checksum']([m.sha(path) for path in
             [Path(__file__),HERE/'vote-audit.py',Path(bench.fields.__file__),Path(m.__file__),
              Path(shutil.which('ffmpeg')),Path(shutil.which('ffprobe'))]])
    records = {}
    args.checkpoints.mkdir(parents=True,exist_ok=True)
    for name,row,fixed in sorted(audit['ledger'](),key=lambda r:r[1]['split']):
        if not eligible(row['pts_ms']):
            continue
        if args.stop_file and args.stop_file.exists():
            raise RuntimeError('Foreground active')
        ensure(shutil.disk_usage(args.checkpoints).free>=a['FLOOR'],'Storage floor')
        def compute():
            pair = generate(args,row)
            first = witnesses(distances(*pair))
            reverse = witnesses(distances(*pair[::-1]))
            ensure(first=={k:[bits,y,x] for k,(bits,x,y) in reverse.items()},'Asymmetric detection')
            # JSON keys are strings. Normalize before hashing so a resumed
            # checkpoint sorts e.g. 10 and 2 in the same order as a fresh one.
            return {str(i):v for i,v in first.items()}
        key = a['checksum']([version,name,row['pts_ms'],row['decoded_sha256']])
        raw = a['checkpoint'](args.checkpoints/(name+'.json'),key,compute)
        records[name] = raw
        if raw or len(records)%20==0:
            print(len(records),name,len(raw),file=sys.stderr,flush=True)
    return records


def tally(records):
    found = set()
    groups = defaultdict(Counter)
    for name,row,fixed in audit['ledger']():
        if not eligible(row['pts_ms']):
            continue
        found.add(name)
        raw = records[name]
        n = len(row['pts_ms'][0])
        ensure(all(0<=int(i)<n-1 and 0<v[0]<512 and min(v[1:])>=0
                   and max(v[1:])<=255*AREA for i,v in raw.items()),'Witness bounds')
        hints,add = propose(raw,fixed)
        flip = lambda p: {(j,i) for i,j in p}
        rev = {i:[mask,y,x] for i,(mask,x,y) in raw.items()}
        ensure(propose(rev,flip(fixed))==(flip(hints),flip(add)),'Asymmetric proposals')
        truth = fc.validate_truth(row)
        v = groups[row['split'],'crossed' if row['case'].endswith('_wrong') else 'control']
        v.update(cases=1,active=int(bool(hints)),raw=len(raw),reported=len(hints),
                 correct=len(hints&truth),wrong=len(hints-truth),prior=len(hints&fixed),
                 additions=len(add&truth),bad=len(add-truth),new_empty=int(not fixed and bool(add)))
    ensure(found==records.keys(),'Case coverage')
    for tag,counts in sorted(groups.items()):
        print(*tag,dict(counts),file=sys.stderr)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('cache','checkpoints','stop-file','verify'):
        p.add_argument('--'+key,type=Path)
    args = p.parse_args()
    if args.cache:
        ensure(args.checkpoints,'Provide a checkpoint directory')
        records = run(args)
        if args.verify:
            ensure(records==json.loads(args.verify.read_bytes()),'Different field evidence')
        else:
            print(json.dumps(records,sort_keys=True))
    else:
        records = json.loads((args.verify or HERE/'field-swap.json').read_bytes())
    tally(records)
