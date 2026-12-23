# SPDX-License-Identifier: LGPL-2.1-or-later
"""Replay the saved AVC controls. Never pass source edits to a decision process."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
import argparse
import json
import runpy
import struct
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
challenge = runpy.run_path(str(HERE/'sync-challenge.py'))
s, a, m, budget, ensure, read = (challenge[k] for k in ('s','a','m','budget','ensure','read'))
gate = challenge['screen']['gate']
AREA = 256*144
YY, XX = np.mgrid[:35,:62]*4
LIMIT = 3*96


def sensor(driver, videos, pairs):
    def direction(order):
        frame = bytearray(struct.pack('<I',len(pairs)))
        for point in pairs:
            for side in order:
                off = point[side]*m.SIZE
                frame.extend(videos[side][off:off+AREA])
        raw = subprocess.check_output([driver],input=frame,timeout=30)
        return np.frombuffer(raw,dtype='<i4').reshape(max(0,len(pairs)-4),35,62,6)
    left = direction((0,1))
    right = direction((1,0))
    ensure(np.array_equal(left[...,0],-right[...,0]) and
           np.array_equal(left[...,1:],right[...,1:]),'Asymmetric evidence')
    return left


def reference(videos, points):
    """Independent integer calculation at every patch in one five-pair window."""
    def sums(plane):
        integral = np.pad(plane.cumsum(-1).cumsum(-2),((0,0),(1,0),(1,0)))
        return (integral[:,8:,12:]-integral[:,:-8,12:]-
                integral[:,8:,:-12]+integral[:,:-8,:-12])[:,::4,::4]
    x, y = [np.frombuffer(v,dtype=np.uint8).reshape(-1,m.SIZE)[[p[k] for p in points],:AREA]
            .reshape(5,144,256).astype(np.int32) for k,v in enumerate(videos)]
    dif = x-y
    total = sums(dif)
    bias = np.abs(total[2])
    sign = np.sign(total[2])
    prev = np.maximum(0,(total[:2]*sign).max(0))
    post = np.maximum(0,(total[3:]*sign).max(0))
    count = np.where(sign>0,sums(dif>=2)[2],np.where(sign<0,sums(dif<=-2)[2],0))
    grad = np.zeros_like(dif[:1])
    for image in [x[2:3],y[2:3]]:
        dx, dy = np.abs(np.diff(image,axis=2)), np.abs(np.diff(image,axis=1))
        dx[:,:,3::4] = 0
        dy[:,3::4,:] = 0
        grad[:,:,1:] += dx
        grad[:,1:,:] += dy
    score = np.where(count>=72,np.maximum(0,bias-np.maximum(0,np.maximum(prev,post)-96)),0)
    return np.stack([total[2],prev,post,count,sums(grad)[0],score],axis=-1)


def origins(trace):
    """The final local and selected maps coincide on these fixtures."""
    def coords(label):
        return {tuple(p[:2]) for p in trace[label]}
    initial, retained = coords('initial'),coords('retained')
    local = coords('local_color_screen')
    mode = 'local' if local==initial else 'sequence'
    ensure(initial==coords(mode+'_color_screen'),'Unknown file retry')
    start = {}
    for stage in ('walk','temporal','color','anchored','overlay','texture','screened',
                  'context','anchors','extension','replay','color_screen'):
        key = mode+'_'+stage
        if key in trace:
            # A prior appearance before removal does not count as the admission.
            start = {p:start.get(p,key) for p in coords(key)}
    sources = {}
    for p in coords('final'):
        if p in retained:
            if p in initial:
                sources[p] = start[p]
            else:
                ensure(p in coords('merged'),'Missing merge')
                sources[p] = 'regional' if p in coords('offered') else 'program'
                ensure(p in coords('offered') or p in coords('program_offered'),'Missing offer')
        else:
            ensure((p in coords('sync')) != (p in coords('interior')),'Unknown recovery')
            sources[p] = 'sync' if p in coords('sync') else 'interior'
    return sources


def measure(args, inputs, views, pts, saved, previous):
    digest = sha256(inputs[1]).hexdigest()
    ensure(digest==saved['sha256'],'Delivery changed')
    if previous and inputs[1]==previous[0]:
        ensure(saved['map_digest']==previous[1]['map_digest'],'Identical decode changed map')
        return previous[1:]
    data = views+s['decks'](args.ffmpeg,inputs[1:],pts[1:])
    stages, report = s['inspect'](args.baseline,data,inputs,pts)
    ensure(a['checksum'](report)==saved['map_digest'],'Observer differs from native proof')
    pairs = list(map(tuple,report['pairs']))
    fixed = set(pairs)
    ensure(pairs==sorted(fixed) and all(i==j and pts[0][i]==pts[1][j] for i,j in pairs),
           'Pairs changed time')
    ensure(len(fixed)==saved['accepted'],'Native count changed')
    origins_by_pair = origins(stages)
    ensure(set(origins_by_pair)==fixed,'Missing stage')
    evidence = sensor(args.sensor,inputs,pairs)
    values, supported = {}, []
    for k,p in enumerate(pairs):
        context = gate['flanks'](fixed-{p},pts,p)
        if context:
            ensure(k>=2 and k+2<len(pairs) and context==pairs[k-2:k]+pairs[k+1:k+3],
                   'Unexpected flanks')
            values[p[0]] = evidence[k-2]
            if origins_by_pair[p]=='sync':
                supported.append([*p,None])
    ensure(sum(v=='sync' for v in origins_by_pair.values())==saved['sync'] and
           len(supported)==saved['checked'],'Coverage differs')
    # Check numerical equivalence independently at the first, middle and last window.
    for k in {0,len(evidence)//2,len(evidence)-1} if len(evidence) else []:
        ensure(np.array_equal(reference(inputs,pairs[k:k+5]),evidence[k]),'Raster disagreement')
    return (dict(map_digest=saved['map_digest'],accepted=len(fixed),checked=len(values),
                 origins=dict(Counter(origins_by_pair.values()))),fixed,supported,origins_by_pair,values)


def peak(grid, mask=None):
    # Prefer strongest coherent excursions, breaking ties in raster order.
    rank = grid[...,5]
    index = np.argmax(rank if mask is None else np.where(mask,rank,-1))
    y,x = np.unravel_index(index,rank.shape)
    return [4*int(x),4*int(y),*map(int,grid[y,x])]


def classify(clean, delivery, j, x, y):
    size = m.SIZE
    target = slice(j*size,(j+1)*size)
    region = s['e']['region'](x,y,0)
    delta = np.frombuffer(delivery[target],np.uint8).astype(np.int16)-np.frombuffer(clean[target],np.uint8)
    local = delta[region]
    tag = ('delivery' if clean==delivery else 'frame' if not np.any(delta) else
           'elsewhere' if not np.any(local) else 'local')
    return dict(identity=tag,changed=int(np.count_nonzero(local)),net=int(local.sum()),
                other=int(np.count_nonzero(delta)-np.count_nonzero(local)))


def record(name, saved, trial, clean, delivery, origins_by_pair, values):
    crf = saved['crf']
    rows = {}
    alerts = {}
    old = [i for i,j,*rest in saved['flags'] if challenge['fitted']([i,j,*rest])]
    for j,grid in values.items():
        if grid[...,5].max()>LIMIT or j in old:
            alerts[j] = peak(grid)
    for j in saved['edits']:
        seed = sha256(f'controlled/{name}/{crf}/{j}'.encode()).digest()
        x,y = 2*(seed[0]%121),2*(seed[1]%67)
        row = classify(clean,delivery,j,x,y)
        ensure((j in saved['unchanged'])==(row['changed']==0),'Local identity changed')
        row.update(x=x,y=y,stage=origins_by_pair.get((j,j)),supported=j in values)
        ensure(bool(row['stage'])==([j,j] in saved['wrong']),'Edit label changed')
        if j in values:
            grid = values[j]
            inside = (XX>=x)&(XX<=x+4)&(YY>=y)&(YY<=y+4)
            ensure(inside.any(),'Missing patch')
            # Scoring only. A witness with maximum absolute signed bias is also
            # recorded when no coherent excursion reaches the edited position.
            row['peak'] = peak(grid)
            row['target'] = peak(grid,inside)
            index = np.argmax(np.where(inside,np.abs(grid[...,0]),-1))
            row['bias'] = peak(grid,np.arange(inside.size).reshape(inside.shape)==index)
        rows[j] = row
    trial.update(crf=crf,edits=rows,peaks=alerts,old=old)
    return trial


def run(args):
    native = read('sync-native.json')
    saved = read('sync-challenge.json')['cases']
    result = {}
    for name,row,_,_,_ in budget['inventory'](args.clock):
        if row['split']!='development' or row['case']!='avc':
            continue
        rows = []
        previous = None
        def collect(options,inputs,views,pts):
            nonlocal previous
            k = len(rows)
            original = saved[name][k]
            ensure(native[name][k]['map_digest']==original['map_digest'],'Missing native digest')
            ensure(bool(original['edits'])==bool(k%2),'Trial order changed')
            values = measure(options,inputs,views,pts,original,previous if k%2 else None)
            trial,fixed,checked,stage,grid = values
            if k%2==0:
                previous = (inputs[1],*values)
            rows.append(record(name,original,trial.copy(),previous[0],inputs[1],stage,grid))
            return original.copy(),fixed,checked
        with patch.dict(challenge['fresh'].__globals__,decision=collect):
            trials = challenge['fresh'](args,row,name)
        ensure(json.loads(json.dumps(trials))==saved[name],'Control recipes changed')
        result[name] = rows
        print(name,[r['origins'] for r in rows[1::2]],file=sys.stderr,flush=True)
    ensure(result.keys()==saved.keys(),'Missing control')
    if args.verify:
        ensure(json.loads(json.dumps(result))==json.loads(args.verify.read_bytes()),'Proof changed')
    else:
        print(json.dumps(result,sort_keys=True))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('clock','ffmpeg','baseline','sensor'):
        p.add_argument(key,type=Path)
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--stop-file',type=Path)
    p.add_argument('--verify',type=Path)
    run(p.parse_args())
