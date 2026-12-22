# SPDX-License-Identifier: LGPL-2.1-or-later
"""Explain v44's decisions on v43 weak_mix pairs. Equal-clock diagnostic only."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from replay import m, bench, ensure
from audit import read, checked_pairs, classify
from verify import read_lines


def signal(ref, encoded, pairs):
    def cells(deck):
        raw = np.frombuffer(b''.join(deck), np.uint8).reshape(-1,216,256)[:,:144]
        return raw.reshape(-1,72,2,128,2).mean(axis=(2,4))
    a,b = cells(ref),cells(encoded)
    evidence = {}
    for i,j in pairs:
        ensure(i == j, 'Diagnostic needs an aligned clock')
        if i in (0,len(a)-1):
            continue
        r = b[i-1:i+2]-a[i-1:i+2]
        motion = (a[i+1]+b[i+1]-a[i-1]-b[i-1])/2
        excess = r[1]-(r[2]+r[0])/2
        power = np.mean(motion**2)
        noise = np.mean(excess**2)
        cross = np.mean(motion*excess)
        slope = cross/power if power else 0.
        center = np.mean(motion*r[1])/power if power else 0.
        corr = cross/np.sqrt(power*noise) if power*noise else 0.
        if power < 16:
            reason = 'low_motion'
        elif not .03 <= abs(slope) <= .11 or abs(corr) < .15:
            reason = 'excess'
        elif np.sign(slope)*center < .02:
            reason = 'center'
        else:
            reason = 'sequence'
        evidence[i] = (float(slope),reason)
    return evidence


def decision(evidence):
    withheld = set()
    for start in evidence:
        for step in range(2,13):
            for slots in (7,8):
                end = start+step*(slots-1)
                if end not in evidence:
                    continue
                phase = set(range(start,end+1,step))
                active = {k for k in phase if k in evidence and evidence[k][1]=='sequence'}
                if len(active)<7 or start not in active or end not in active:
                    continue
                values = [evidence[k][0] for k in sorted(active)]
                mean = abs(sum(values))/len(values)
                if min(values)*max(values)<=0 or mean<.04:
                    continue
                rest = [abs(evidence[k][0]) for k in range(start,end) if k not in phase and k in evidence]
                if len(rest)>=.7*(end-start+1-slots) and sum(rest)<=.6*mean*len(rest):
                    withheld.update(active)
    return {(i,i) for i in withheld}


def materialize(row,pairs,cache,root,floor):
    m.room(root,floor)
    entry = bench.BY_ID[row['source']]
    ensure(entry['split'] in ('evaluation','development'), 'Sealed input')
    path = m.source(entry,cache,root,True,floor)
    ref = m.decode(path,m.N,True)
    data,truth,_,rate,pts,_ = m.progressive(ref,'weak_mix')
    with TemporaryDirectory(dir=root) as folder:
        other = Path(folder)/'b.mkv'
        m.encode(data,rate,other,'weak_mix',pts)
        actual = m.decode(other,m.N)
    ensure(truth==row['lineage'] and row['decoded_sha256']==[
        sha256(b''.join(x)).hexdigest() for x in (ref,actual)], 'Decoded inputs changed')
    return signal(ref,actual,pairs)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('cache','out'):
        p.add_argument('--'+key,type=Path)
    p.add_argument('--floor-gib',type=int,default=16)
    args = p.parse_args()
    dest = args.out or HERE/'residuals.json'
    rows = [r for r in read_lines(HERE/'maps.jsonl') if r['case']=='weak_mix']
    before = read(HERE/'v43.json')['cases']
    if args.cache:
        ensure(args.out and args.floor_gib>=0 and not dest.exists(),'Choose a fresh output')
        signals = {}
        for r in rows:
            name = r['source']+'.weak_mix'
            old = checked_pairs(r,before[name].get('trace',r['v42'])['pairs'])
            signals[name] = materialize(r,old,args.cache,dest.parent,args.floor_gib*2**30)
        bench.put(dest,signals)
    saved = read(dest)
    after = read(HERE/'v44.json')['cases']
    ensure(len(saved)==len(rows)==11,'Missing observations')
    for split in ('evaluation','development'):
        counts = Counter()
        for r in rows:
            if r['split'] != split:
                continue
            name = r['source']+'.weak_mix'
            old,new = [checked_pairs(r,case[name].get('trace',r['v42'])['pairs']) for case in (before,after)]
            ensure(r['pts_ms'][0]==r['pts_ms'][1], 'Clocks changed')
            evidence = {int(i):v for i,v in saved[name].items()}
            ensure(set(evidence)=={i for i,j in old if 0<i<m.N-1 and i==j}, 'Missing observations')
            removed = decision(evidence)
            ensure(old-new==removed and new<=old, name+' differs from the compiled map')
            mixed = classify(r,old)['mixed_accepted']
            ensure(removed<=mixed,'Non-blend removed')
            reasons = Counter(evidence[i][1] for i,j in mixed-removed)
            counts.update(reasons)
            print(name, len(removed),'of',len(mixed),dict(reasons))
        print(split,dict(counts))


if __name__=='__main__':
    main()
