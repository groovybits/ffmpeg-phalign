# SPDX-License-Identifier: LGPL-2.1-or-later
"""Test only new field proposals against the existing five-pair luma diagnostic."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import json
import runpy
import shutil
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
r = runpy.run_path(str(HERE/'field-review.py'))
scan = runpy.run_path(str(HERE/'identity-check.py'))
f, a, m, ensure, audit = (r[k] for k in ('f','a','m','ensure','audit'))


def screen(driver,pair,review):
    confirmed = set(map(tuple,review['confirmed']))
    offers = set(map(tuple,review['kept']))
    ensure(offers<=confirmed,'Unconfirmed proposal')
    # Require both members of all three swaps. No projection from
    # partially verified neighbors and no feeding accepted proposals back.
    ready = {(i,j) for i,j in offers if abs(i-j)==1 and
             all((i+k,j+k) in confirmed and (j+k,i+k) in confirmed for k in (-2,0,2))}
    peaks = {p:[] for p in ready}
    for side in (0,1):
        if not ready:
            break
        order = sorted(confirmed,key=lambda p:p[side])
        ensure(len({p[side] for p in order})==len(order),'Duplicate coordinate')
        values = scan['sensor'](driver,pair,order)
        for point in ready:
            k = order.index(point)
            ensure(2<=k<len(order)-2 and all(order[k+t][side]==point[side]+t
                                             for t in range(-2,3)),'Incomplete history')
            peaks[point].append(int(values[k-2,...,5].max()))
    return [[i,j,*peaks[i,j]] for i,j in sorted(ready)]


def stress(args,baseline):
    src = r['fixtures']['fixture']()
    other = src[np.arange(len(src))^1]
    other[::2,:256*144] += 1
    out = {}
    pts = [list(range(0,len(src)*20,20))]*2
    for tag in ('positive','changed_patch','smaller','striped','cb','cr'):
        data = other.copy()
        patch = data[9,:256*144].reshape(144,256)
        if tag=='changed_patch':
            patch[56:68,124:140] += 6
        elif tag=='smaller':
            patch[58:66,128:136] += 6
        elif tag=='striped':
            patch[56:68,124:140:2] += 6
            patch[56:68,125:140:2] -= 6
        elif tag in ('cb','cr'):
            start = 36864+9216*(tag=='cr')
            data[9,start:start+9216].reshape(72,128)[28:34,62:70] += 17
        pair = [src.tobytes(),data.tobytes()]
        if tag in baseline['controls']:
            review = baseline['controls'][tag]
        else:
            raw = f['witnesses'](f['distances'](*pair))
            review = r['analyze'](args,pair,pts,raw,set())
        out[tag] = dict(offers=[list(p) for p in review['kept']],
                        scores=screen(args.sensor,pair,review))
    return out


def run(args,baseline):
    args.checkpoints.mkdir(exist_ok=True,parents=True)
    files = [Path(__file__),HERE/'identity-check.py',HERE/'field-review.py',HERE/'field-swap.py',
             HERE/'field-controls.py',args.sensor,args.baseline,args.ffmpeg]
    signature = a['checksum']([m.sha(v) for v in files])
    result = {}
    for name,row,fixed in sorted(audit['ledger'](),key=lambda r:r[1]['split']):
        if name not in baseline['cases']:
            continue
        if args.stop_file and args.stop_file.exists():
            raise RuntimeError('Foreground active')
        ensure(shutil.disk_usage(args.checkpoints).free>=a['FLOOR'],'Storage floor')
        review = baseline['cases'][name]
        def compute():
            if not review['kept']:
                return []
            return screen(args.sensor,f['generate'](args,row),review)
        key = a['checksum']([signature,name,review,row['decoded_sha256']])
        scores = a['checkpoint'](args.checkpoints/(name+'.json'),key,compute)
        print(name,len(review['kept']),len(scores),file=sys.stderr,flush=True)
        result[name] = scores
    return dict(cases=result,controls=stress(args,baseline))


def accepted(scores):
    return {(i,j) for i,j,x,y in scores if max(x,y)<=scan['LIMIT']}


def tally(result,baseline):
    ensure(result['cases'].keys()==baseline['cases'].keys(),'Missing reviews')
    totals = defaultdict(Counter)
    for name,row,fixed in audit['ledger']():
        if name not in result['cases']:
            continue
        reviewed = baseline['cases'][name]
        data = result['cases'][name]
        offers = set(map(tuple,reviewed['kept']))
        check = {(i,j) for i,j,x,y in data}
        ensure(check<=offers and len(check)==len(data),'Score coordinates')
        keep = accepted(data)
        ensure(not fixed&keep and audit['ordered'](fixed|keep),'Ordered output')
        truth = f['fc'].validate_truth(row)
        totals[row['split']].update(offers=len(offers),checked=len(data),alerts=len(data)-len(keep),
            correct=len(keep&truth),wrong=len(keep-truth),formerly_empty=int(not fixed and bool(keep)))
    for tag,v in sorted(totals.items()):
        print(tag,dict(v),file=sys.stderr)
    for tag,case in sorted(result['controls'].items()):
        keep = accepted(case['scores'])
        print(tag,len(case['offers']),len(keep),'center',(8,9) in keep,file=sys.stderr)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('cache','checkpoints','ffmpeg','baseline','sensor','stop-file','verify'):
        p.add_argument('--'+key,type=Path)
    args = p.parse_args()
    baseline = json.loads((HERE/'field-review.json').read_bytes())
    if args.cache:
        result = run(args,baseline)
        if args.verify:
            ensure(result==json.loads(args.verify.read_bytes()),'Changed measurement')
        else:
            print(json.dumps(result,sort_keys=True))
    else:
        result = json.loads((args.verify or HERE/'field-screen.json').read_bytes())
    tally(result,baseline)
