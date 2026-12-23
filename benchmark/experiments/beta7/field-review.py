# SPDX-License-Identifier: LGPL-2.1-or-later
"""Undo supported adjacent swaps on one deck at a time and ask the pinned core again."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import json
import runpy
import shutil
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
f = runpy.run_path(str(HERE/'field-swap.py'))
s = runpy.run_path(str(HERE/'stage-trace.py'))
a, m, ensure, audit = (f[k] for k in ('a','m','ensure','audit'))
fixtures = runpy.run_path(str(HERE/'field-controls.py'))


def review(args,pair,pts,raw):
    # A matching clock is necessary. The permutation is never inferred
    # from the edit map. Neither deck gets new presentation timestamps.
    ensure(f['eligible'](pts),'Unrelated clocks')
    hints,_ = f['propose'](raw,set())
    size = len(pts[0])
    swap = list(range(size))
    for i,j in hints:
        swap[i] = j
    ensure(all(swap[swap[i]]==i for i in range(size)),'Broken permutation')
    confirmed = set(hints)
    proofs = []
    for side in range(2):
        data = list(pair)
        data[side] = b''.join(pair[side][i*m.SIZE:(i+1)*m.SIZE] for i in swap)
        _,report = s['inspect'](args.baseline,s['decks'](args.ffmpeg,data,pts),data,pts)
        keep = {(swap[i],j) if side==0 else (i,swap[j]) for i,j in report['pairs']}
        valid = hints&keep
        confirmed &= valid
        proofs.append(dict(map_digest=a['checksum'](report),inside=len(valid)))
    return dict(confirmed=sorted(confirmed),passes=proofs)


def select(pair,raw,fixed,reviewed):
    # No close clock or codec setting can prove uniqueness. Reject a
    # picture reused anywhere in this finite window, and large chroma shifts.
    src = [np.frombuffer(d,np.uint8).reshape(-1,m.SIZE) for d in pair]
    allowed = []
    for deck in src:
        freq = Counter(bytes(frame) for frame in deck)
        allowed.append([freq[bytes(frame)]==1 for frame in deck])
    _,proposed = f['propose'](raw,fixed)
    checked = proposed & set(map(tuple,reviewed['confirmed']))
    keep = set()
    for i,j in checked:
        if not (allowed[0][i] and allowed[1][j]):
            continue
        x,y = src[0][i],src[1][j]
        # Use both full chroma means with the same 14-level bound as
        # Sample::consistent in the existing same-clock check.
        if all(abs(int(x[k:k+9216].sum())-int(y[k:k+9216].sum()))<=14*9216
               for k in (36864,46080)):
            keep.add((i,j))
    return dict(ordered=len(proposed),confirmed_ordered=len(checked),kept=sorted(keep))


def analyze(args,pair,pts,raw,fixed):
    inputs = review(args,pair,pts,raw)
    output = select(pair,raw,fixed,inputs)
    flipped = {k:[mask,y,x] for k,(mask,x,y) in raw.items()}
    opposite = dict(confirmed=[(j,i) for i,j in inputs['confirmed']])
    back = select(pair[::-1],flipped,{(j,i) for i,j in fixed},opposite)
    ensure(output['kept']==sorted((j,i) for i,j in back['kept']),'Asymmetric filters')
    return dict(**inputs,**output)


def artificial(args):
    src = fixtures['fixture']()
    other = src[np.arange(len(src))^1]
    other[::2,:256*144] += 1
    color = other.copy()
    color[:,256*144:] = 208
    a,b = src.copy(),other.copy()
    a[:,:256*124] = 48
    b[:,:256*124] = 188
    mark = other.copy()
    mark[9,:256*144].reshape(144,256)[56:68,124:140] += 6
    # A slowly shifting color cast makes the second copy byte-distinct.
    repeat = np.concatenate((src,src))
    repeat[20:,256*144:] += 1
    duplicate = np.concatenate((other,other))
    duplicate[20:,256*144:] += 1
    data = {}
    for name,x,y in [('positive',src,other),('chroma',src,color),('shared_strip',a,b),
                     ('repeat',np.tile(src,(2,1)),np.tile(other,(2,1))),
                     ('changed_patch',src,mark),('near_repeat',repeat,duplicate)]:
        pair = [v.tobytes() for v in (x,y)]
        pts = [list(range(0,len(x)*20,20))]*2
        raw = f['witnesses'](f['distances'](*pair))
        result = analyze(args,pair,pts,raw,set())
        data[name] = result
    return data


def run(args,records):
    files = [Path(__file__),HERE/'field-swap.py',HERE/'stage-trace.py',HERE/'vote-audit.py',
             HERE/'field-controls.py',args.ffmpeg,args.baseline,
             Path(m.__file__),Path(f['bench'].fields.__file__)]
    signature = a['checksum']([m.sha(v) for v in files])
    args.checkpoints.mkdir(parents=True,exist_ok=True)
    checked = {}
    for name,row,fixed in sorted(audit['ledger'](),key=lambda r:r[1]['split']):
        if name not in records:
            continue
        raw = records[name]
        hints,_ = f['propose'](raw,fixed)
        if not hints:
            continue
        if args.stop_file and args.stop_file.exists():
            raise RuntimeError('Foreground active')
        ensure(shutil.disk_usage(args.checkpoints).free>=a['FLOOR'],'Storage floor')
        def compute():
            return analyze(args,f['generate'](args,row),row['pts_ms'],raw,fixed)
        key = a['checksum']([signature,name,row['pts_ms'],row['decoded_sha256'],sorted(fixed),raw])
        v = a['checkpoint'](args.checkpoints/(name+'.json'),key,compute)
        print(name,len(hints),len(v['confirmed']),len(v['kept']),file=sys.stderr,flush=True)
        checked[name] = v
    tests = a['checkpoint'](args.checkpoints/'generated.json',signature,lambda:artificial(args))
    return dict(cases=checked,controls=tests)


def tally(records,results):
    seen = set()
    totals = defaultdict(Counter)
    for name,row,fixed in audit['ledger']():
        if name not in records:
            continue
        hints,proposals = f['propose'](records[name],fixed)
        if not hints:
            continue
        seen.add(name)
        result = results['cases'][name]
        checked,kept = (set(map(tuple,result[k])) for k in ('confirmed','kept'))
        ensure(checked<=hints and kept<=checked&proposals and not fixed&kept and
               audit['ordered'](fixed|kept),'Proposal containment')
        ensure(len(proposals)==result['ordered'] and
               len(checked&proposals)==result['confirmed_ordered'],'Count mismatch')
        truth = f['fc'].validate_truth(row)
        totals[row['split']].update(cases=1,hints=len(hints),confirmed=len(checked),
                ordered=len(proposals),confirmed_ordered=len(checked&proposals),kept=len(kept),
                correct=len(kept&truth),wrong=len(kept-truth),formerly_empty=int(not fixed and bool(kept)))
    ensure(seen==results['cases'].keys(),'Missing second pass')
    for tag,v in sorted(totals.items()):
        print(tag,dict(v),file=sys.stderr)
    for name,v in sorted(results['controls'].items()):
        print(name,v['ordered'],v['confirmed_ordered'],len(v['kept']),file=sys.stderr)
        if name=='changed_patch':
            print('Modified center still proposed',[8,9] in v['kept'],file=sys.stderr)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('cache','checkpoints','ffmpeg','baseline','stop-file','verify'):
        p.add_argument('--'+key,type=Path)
    args = p.parse_args()
    records = json.loads((HERE/'field-swap.json').read_bytes())
    if args.cache:
        result = run(args,records)
        if args.verify:
            ensure(result==json.loads(args.verify.read_bytes()),'Different review results')
        else:
            print(json.dumps(result,sort_keys=True))
    else:
        result = json.loads((args.verify or HERE/'field-review.json').read_bytes())
    tally(records,result)
