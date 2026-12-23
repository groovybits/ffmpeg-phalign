# SPDX-License-Identifier: LGPL-2.1-or-later
"""Audit the fixed 386-case, two-order native replay without opening a single video.

Run with --run REPLAY --save to record the verified change-only evidence.
Use --run REPLAY to compare another replay. With no arguments, reconstruct
all deterministic maps and totals from the committed evidence alone.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy

HERE = Path(__file__).resolve().parent
base = runpy.run_path(str(HERE/'order-bound.py'))
picture,fc,ensure,m,read = (base[k] for k in ('picture','fc','ensure','m','read'))
SAVED = HERE/'swap-native.json'
REVIEWS = HERE/'field-review.json'
LEDGER_SHA = 'ac8d9515596d12bf468401ec1e31d52b1e39a04fb225541eab7303c2ee609dcd'
REVIEW_SHA = '5089a9eeb4d3c688891da9f277f5fc3c295f0a5f390a950a6ea79676ca56b1bc'


def inputs():
    rows, earlier = picture.inputs()
    ensure(m.sha(picture.SAVED)==LEDGER_SHA and m.sha(REVIEWS)==REVIEW_SHA,'Changed evidence')
    ledger = read(picture.SAVED)
    picture.verify(rows,earlier,ledger)
    review = read(REVIEWS)['cases']
    expected = Counter(development=249,evaluation=229)
    for name,v in review.items():
        ensure(name in rows and rows[name]['case'].endswith('_wrong'),'Unexpected proposal group')
        expected[rows[name]['split']] -= len(fc.checked_pairs(rows[name],v['kept']))
    ensure(not any(expected.values()) and len(rows)==386,'Changed scope or proposals')
    return rows,ledger['cases'],review


def cadence(points,pts):
    """Recompute cadence.rs from the final ordered map and millisecond PTS.

    An insertion can change the previous neighbor and the length of a run
    even at a retained coordinate. The old map and new map need separate checks.
    """
    def step(k,n):
        return tuple(points[k][i]-points[k-n][i] for i in (0,1))
    def agrees(k,n):
        a,b = [clock[points[k][i]]-clock[points[k-n][i]] for i,clock in enumerate(pts)]
        return max(a,b)<=500 and abs(a-b)<=2
    strides = [step(k,1) for k in range(1,len(points))]
    out = []
    for k in range(len(points)):
        value = [0,0,0]
        for n in range(1,min(6,k)+1):
            x,y = step(k,n)
            if max(x,y)>12 or not agrees(k,n):
                continue
            if n>1 and (k<3*n or strides[k-3*n:k]!=strides[k-n:k]*3
                        or not all(agrees(k-d*n,n) for d in (1,2))):
                continue
            run = out[-1][2]+1 if out[-1][:2]==[x,y] else 1
            value = [x,y,run]
            break
        out.append(value)
    return out


def collect(root,rows,prior):
    # collect verifies the frozen inputs, build consistency, both directions,
    # real clocks, output digests, matched steps and the independently scored truth.
    # The underlying replay driver checks every filter pin against the decoded input.
    measured = fc.collect(root,rows)
    ensure(measured['cases'].keys()==rows.keys(),'Missing cases')
    changes = {}
    for name,row in rows.items():
        record = measured['cases'][name]
        trace,current = fc.unpack(row,record)
        old,fixed = fc.unpack(row,prior[name])
        ensure(fixed<=current,'Lost prior coordinate at '+name)
        ensure(cadence(trace['pairs'],row['pts_ms'])==trace['steps'],'Wrong cadence at '+name)
        if current==fixed:
            ensure(record['sha256']==prior[name]['sha256'],'Trace drift on unchanged map at '+name)
            continue
        distance = dict(zip(map(tuple,trace['pairs']),trace['distance'],strict=True))
        ensure([distance[tuple(p)] for p in old['pairs']]==old['distance'],'Distance drift at '+name)
        changes[name] = dict(added=[[i,j,distance[i,j]] for i,j in sorted(current-fixed)],
                             pins=trace['pins'],hints=trace['hints'],sha256=record['sha256'])
    cli,ffmpeg = measured['environment']['matchers']['regional']
    return dict(build=dict(framealign=cli['sha256'],ffmpeg=ffmpeg['sha256']),changes=changes)


def verify(rows,prior,review,proof):
    ensure(set(proof['build'])=={'framealign','ffmpeg'} and
           all(re.fullmatch('[0-9a-f]{64}',v) for v in proof['build'].values()),'Bad build hashes')
    changes = proof['changes']
    ensure(changes.keys()<=review.keys(),'Unexpected changed case')
    totals = {split:Counter() for split in ('development','evaluation')}
    hashes = {}
    for name,row in rows.items():
        truth = fc.validate_truth(row)
        old,fixed = fc.unpack(row,prior[name])
        ensure(fixed<=truth and cadence(old['pairs'],row['pts_ms'])==old['steps'],'Bad prior '+name)
        allowed = set(map(tuple,review.get(name,{}).get('kept',[])))
        ensure(allowed<=truth-fixed and base['ordered'](fixed|allowed),'Bad proposals at '+name)
        current = fixed
        hashes[name] = prior[name]['sha256']
        if name in changes:
            new = changes[name]
            added = new['added']
            extra = fc.checked_pairs(row,[[i,j] for i,j,d in added])
            ensure(extra and extra<=allowed and all(type(d) is int and 0<=d<=64
                   for i,j,d in added),'Unexpected addition at '+name)
            dists = dict(zip(map(tuple,old['pairs']),old['distance'],strict=True))
            dists.update({(i,j):d for i,j,d in added})
            points = sorted(dists)
            current = fc.checked_pairs(row,points)
            ensure(len(new['hints'])==2 and all(type(h) is int and h>=0 for h in new['hints']),
                   'Invalid hint counts at '+name)
            ensure(len(new['pins'])==2 and all(re.fullmatch('[0-9a-f]{64}',v) and
                   v!=sha256(b'').hexdigest() for v in new['pins']),'Invalid pin hashes at '+name)
            trace = dict(pairs=points,distance=[dists[p] for p in points],
                         steps=cadence(points,row['pts_ms']),pins=new['pins'],hints=new['hints'])
            hashes[name] = fc.fingerprint(trace)
            ensure(hashes[name]==new['sha256'],'Reconstructed trace differs at '+name)
        ensure(fixed<=current<=truth,'Regressed pair at '+name)
        prior_stats,stats = fc.count(row,fixed),fc.count(row,current)
        wrong = stats['wrong_time']
        extra = stats['accepted']-stats['correct']-wrong
        total = totals[row['split']]
        total.update(cases=1,eligible=len(truth),proposed=len(allowed),prior=len(fixed),
                     correct=stats['correct'],gained=len(current-fixed),lost=len(fixed-current),
                     missed=stats['missed'],wrong=wrong,extra=extra,
                     changed=int(current!=fixed),target_cases=stats['targets'],
                     empty_before=prior_stats['empty'],empty=stats['empty'],complete=stats['perfect'])
    fingerprint = sha256(json.dumps(hashes,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return dict(**proof,ledger=LEDGER_SHA,proposals=REVIEW_SHA,traces=fingerprint,
                totals={k:dict(v) for k,v in totals.items()})


def write(result):
    # A case with no map change takes no space here. Its full deterministic
    # trace is inherited from the pinned ledger and included in traces.
    def compact(v):
        return json.dumps(v,sort_keys=True,separators=(',',':'))
    lines = []
    for k,v in sorted(result.items()):
        if k in ('changes','totals'):
            entries = [f'    "{name}":'+compact(row) for name,row in sorted(v.items())]
            body = '{\n'+',\n'.join(entries)+'\n  }'
        else:
            body = compact(v)
        lines.append(f'  "{k}":'+body)
    text = '{\n'+',\n'.join(lines)+'\n}\n'
    ensure(json.loads(text)==result,'Serialization failed')
    SAVED.write_text(text)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',type=Path)
    p.add_argument('--save',action='store_true')
    args = p.parse_args()
    ensure(not args.save or args.run,'Saving requires a complete paired replay')
    rows,prior,review = inputs()
    if args.run:
        result = verify(rows,prior,review,collect(args.run,rows,prior))
    else:
        saved = read(SAVED)
        proof = {k:saved[k] for k in ('build','changes')}
        result = verify(rows,prior,review,proof)
    if args.save:
        write(result)
    else:
        saved = read(SAVED)
        ensure(dict(result,build=saved['build'])==saved,'Proof or totals differ')
        if args.run:
            print('Matching executable hashes',result['build']==saved['build'])
    for split,counts in result['totals'].items():
        print(split,dict(counts),f"{counts['correct']/counts['eligible']:.2%}")


if __name__=='__main__':
    main()
