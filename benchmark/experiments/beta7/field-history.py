# SPDX-License-Identifier: LGPL-2.1-or-later
"""Apply the existing three-plane Rust history checks to the same reversal proposals."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import json
import runpy
import shutil
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
s = runpy.run_path(str(HERE/'field-screen.py'))
h = runpy.run_path(str(HERE/'history-rust.py'))
audit,f,a,ensure = (s[k] for k in ('audit','f','a','ensure'))
read = h['read']


def compare(exe,pair,points):
    values = []
    for i,j,_,_ in points:
        ensure(abs(i-j)==1,'Expected adjacent exchange')
        # The center belongs to three complete swaps already checked by
        # field-audit.py. Each ordering has two neighbors on either side.
        origins = {p:q for k in (-2,0,2) for p,q in [(i+k,j+k),(j+k,i+k)]}
        both = []
        for side in (0,1):
            order = sorted(origins.items(),key=lambda p:p[side])
            k = order.index((i,j))
            ensure(k in (2,3),'Missing support')
            anchors = order[k-2:k]+order[k+1:k+3]
            peaks,lines = h['measure'](exe,pair,(i,j),anchors)
            # Independent Walsh and patch counts for the first window per case.
            if not values:
                residual = np.stack([h['gate']['residual'](pair,p) for p in [(i,j),*anchors]])
                ensure(h['gate']['peaks'](residual)==peaks,'Reference disagreement')
            both.append([peaks,lines])
        values.append([i,j,both])
    return values


def controls(exe,scores):
    raw = s['r']['fixtures']['fixture']()
    b = raw[np.arange(len(raw))^1]
    b[::2,:256*144] += 1
    result = {}
    for name,row in scores.items():
        data = b.copy()
        start = {'cb':36864,'cr':46080}.get(name,0)
        if start:
            data[9,start:start+9216].reshape(72,128)[28:34,62:70] += 17
        else:
            y = data[9,:36864].reshape(144,256)
            if name=='changed_patch':
                y[56:68,124:140] += 6
            elif name=='smaller':
                y[58:66,128:136] += 6
            elif name=='striped':
                y[56:68,124:140:2] += 6
                y[56:68,125:140:2] -= 6
            else:
                ensure(name=='positive','Unexpected control')
        result[name] = compare(exe,[raw.tobytes(),data.tobytes()],row['scores'])
    return result


def run(args,scores):
    args.checkpoints.mkdir(exist_ok=True,parents=True)
    files = [Path(__file__),args.history,HERE/'history-rust.py',HERE/'history-gate.py',
             HERE/'field-swap.py',HERE/'field-controls.py']
    signature = a['checksum']([s['m'].sha(v) for v in files])
    result = {}
    for name,row,_ in sorted(audit['ledger'](),key=lambda r:r[1]['split']):
        if name not in scores['cases']:
            continue
        if args.stop_file and args.stop_file.exists():
            raise RuntimeError('Foreground active')
        ensure(shutil.disk_usage(args.checkpoints).free>=a['FLOOR'],'Storage floor')
        points = scores['cases'][name]
        def compute():
            return compare(args.history,f['generate'](args,row),points) if points else []
        key = a['checksum']([signature,name,row['decoded_sha256'],points])
        result[name] = a['checkpoint'](args.checkpoints/(name+'.json'),key,compute)
        print(name,len(points),file=sys.stderr,flush=True)
    return dict(cases=result,controls=controls(args.history,scores['controls']))


def votes(points,rows):
    ensure([p[:2] for p in points]==[p[:2] for p in rows],'Coordinates')
    result = defaultdict(set)
    for i,j,both in rows:
        ensure(len(both)==2,'Orders')
        for mode in ('streaks','pixels','combined'):
            if all(h['passes'](peaks,lines)[mode] for peaks,lines in both):
                result[mode].add((i,j))
    result['joint'] = result['combined'] & s['accepted'](points)
    return result


def tally(result,scores):
    totals = defaultdict(Counter)
    ensure(all(result[k].keys()==scores[k].keys() for k in scores),'Coverage')
    for name,row,fixed in audit['ledger']():
        if name in result['cases']:
            points = scores['cases'][name]
            v = votes(points,result['cases'][name])
            totals[row['split']].update(checked=len(points))
            for mode in ('streaks','pixels','combined','joint'):
                ensure(v[mode]<=f['fc'].validate_truth(row)-fixed and
                       audit['ordered'](fixed|v[mode]),'Error or crossing')
                totals[row['split']][mode] += len(v[mode])
    for tag,t in sorted(totals.items()):
        print(tag,dict(t),file=sys.stderr)
    for tag,rows in sorted(result['controls'].items()):
        v = votes(scores['controls'][tag]['scores'],rows)
        print(tag,{k:[len(v[k]),(8,9) in v[k]] for k in ('streaks','pixels','combined','joint')},
              file=sys.stderr)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('cache','checkpoints','history','stop-file','verify'):
        p.add_argument('--'+key,type=Path)
    args = p.parse_args()
    scores = read('field-screen.json')
    if args.cache:
        result = run(args,scores)
        if args.verify:
            ensure(result==json.loads(args.verify.read_bytes()),'Different history evidence')
        else:
            print(json.dumps(result,sort_keys=True))
    else:
        result = json.loads((args.verify or HERE/'field-history.json').read_bytes())
    tally(result,scores)
