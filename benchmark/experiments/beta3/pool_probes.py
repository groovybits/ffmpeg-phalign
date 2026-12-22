# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare exact coordinates in v46 and v47 on separate sets of AVC and cadence controls."""
import argparse
from collections import Counter
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import adjacent
import cadence_probe
import moving_controls
import prediction
from prediction import ensure, m, lines, execute, reference, edits, sha256, bench

# Max GOP, CRF and number of B-frames. Including the unedited case
# keeps the codec itself in the test even when there is no donor.
SPECS = ((24,27,0),(40,25,0),(18,23,2))


def cases():
    for name in ('mobile','crew'):
        for spec in SPECS:
            for weight in (None,0,1,3,6,12):
                yield name,spec,weight


def sample(root, a, title, spec, weight, builds):
    gop,quality,bframes = spec
    b = list(a)
    truth = [[i] for i in range(m.N)]
    if weight is not None:
        for i in edits('later',12):
            b[i] = m.mix(a[i],a[i+1],12)
            truth[i].append(i+1)
            if weight:
                b[i+1] = m.mix(a[i+1],a[i],weight)
                truth[i+1].append(i)
    ref,enc = root/'a.mkv',root/'b.mkv'
    m.encode(a,m.CLOCK,ref,'identity')
    m.ff(*m.raw_input(m.CLOCK),'-an','-threads','1','-c:v','libx264','-preset','veryfast',
         '-crf',str(quality),'-x264-params',f'keyint={gop}:scenecut=0:bframes={bframes}:threads=1',
         enc,data=b''.join(b))
    b = m.decode(enc,m.N)
    ensure(m.decode(ref,m.N)==a, 'Reference changed')
    row = dict(title=title,spec=spec,weight=weight,edited=[i for i,g in enumerate(truth) if len(g)>1],
               decoded=[sha256(b''.join(deck)).hexdigest() for deck in (a,b)])
    for version,build in builds.items():
        row[version] = execute(build,[ref,enc],[a,b],root,truth)
    return row


def dual(root, a, title, spec, weight, builds):
    results = {}

    def observe(build,paths,raw,job,truth):
        result = execute(build,paths,raw,job,truth)
        k, = [key for key,value in builds.items() if value==build]
        results[k] = result
        return result

    with patch.object(adjacent,'execute',observe):
        record = adjacent.sample(root,a,title,spec,weight,builds)
    row = {k:record[k] for k in ('title','gop','weight','sha')}
    row.update(results)
    return row


def generate(args):
    root = args.out.resolve().parent
    floor = args.floor_gib*2**30
    builds = {v:[(getattr(args,v)/f).resolve(strict=True) for f in ('framealign','ffmpeg')]
              for v in ('v46','v47')}
    ensure(builds['v46']!=builds['v47'], 'Use distinct build directories')
    current = None

    def source(group,name):
        nonlocal current, ref
        m.room(root,floor)
        if current!=(group,name):
            current=group,name
            if group=='later':
                ref=reference(name,args.cache,root,floor)
            else:
                item=bench.BY_ID[name]
                ensure(item['split'] in ('development','evaluation'),'Sealed input')
                ref=m.decode(m.source(item,args.cache,root,True,floor),m.N,True)
        return ref

    ref = None
    with args.out.open('x') as output:
        def put(group,row):
            print(json.dumps([group,row],separators=(',',':')),file=output,flush=True)

        for group,name,spec,weight in prediction.cases():
            a=source(group,name)
            with TemporaryDirectory(dir=root) as d:
                row=prediction.sample(Path(d),a,group,name,spec,weight,{'v47':builds['v47']})
            put('gop',row)
        for name,spec,weight in adjacent.recipes():
            if weight:
                a=source('later',name)
                with TemporaryDirectory(dir=root) as d:
                    put('dual',dual(Path(d),a,name,spec,weight,builds))
        for name,spec,weight in cases():
            a=source('later',name)
            with TemporaryDirectory(dir=root) as d:
                put('challenge',sample(Path(d),a,name,spec,weight,builds))
        saved=lines(HERE/'moving-controls.jsonl')
        for (group,name,spec),old in zip(moving_controls.cases(),saved,strict=True):
            a=source(group,name)
            with TemporaryDirectory(dir=root) as d:
                # Older harness calls the test slot v45. Label the new record explicitly.
                row=moving_controls.sample(Path(d),a,name,spec,{'v45':builds['v47']},old)
            put('moving',dict(title=name,trial=spec[0],decoded=row['decoded'],v47=row['v45']))
        for name in cadence_probe.TITLES:
            a=source('later',name)
            for kind in cadence_probe.TRIALS:
                with TemporaryDirectory(dir=root) as d:
                    row=cadence_probe.sample(Path(d),a,name,kind,builds['v47'])
                put('cadence',{k:row[k] for k in ('title','trial','decoded','edits','stats','pairs')})


def delta(old,new,edited):
    mixed=set(edited)
    def accepted(item):
        pairs=item['pairs']
        ensure(pairs==sorted(pairs) and all(i==j and 0<=i<m.N for i,j in pairs),'Clock drift')
        kept={i for i,j in pairs}
        scores=item['stats']
        ensure(len(kept)==len(pairs)==scores['accepted'] and
               len(kept-mixed)==scores['correct'] and len(kept&mixed)==scores['mixed_accepted']
               and scores['eligible']==m.N-len(mixed), 'Score drift')
        return kept
    before,after=map(accepted,(old,new))
    diff=before-after
    ensure(not after-before, 'New pair')
    ensure(diff<=mixed, 'Lost a clean pair')
    if 'removed' in old:
        def blocked(item):
            ids={i for i,j in item['removed'] if i==j}
            ensure(len(ids)==len(item['removed']), 'Malformed veto list')
            return ids
        ensure(blocked(new)==blocked(old)|diff and not blocked(new)&after,'Wrong exclusions')
    return dict(cases=1,correct=len(after-mixed),eligible=m.N-len(mixed),accepted=len(after),
                blends=len(after&mixed),withheld=len(diff),lost=0,added=0)


def verify(rows):
    groups={label:[] for label in ('gop','dual','challenge','moving','cadence')}
    totals={}
    for label,item in rows:
        groups[label].append(item)
    def add(name,old,new,ids):
        change=delta(old,new,ids)
        totals.setdefault(name,Counter()).update(change)

    gop=lines(HERE/'prediction.jsonl')
    ensure(len(gop)==36,'Wrong GOP count')
    for old,row in zip(gop,groups['gop'],strict=True):
        ensure(all(row[k]==old[k] for k in ('title','period','crf','bframes','group','strength',
                                            'decoded','edits')), 'GOP drift')
        add(row['group'],old['v46'],row['v47'],row['edits'])
    prior=[r for r in lines(HERE/'adjacent.jsonl') if r['weight']]
    ensure(len(prior)==16,'Wrong two-way count')
    ids=set(edits('later',12))
    for old,row in zip(prior,groups['dual'],strict=True):
        ensure(all(row[k]==old[k] for k in ('title','gop','weight','sha')),'Two-way input drift')
        ensure(row['v46']['stats']==old['v46']['stats'] and
               [[j,j] for j in old['v46']['removed']]==row['v46']['removed'],'Wrong baseline')
        add('dual',row['v46'],row['v47'],ids|{i+1 for i in ids})
    for (title,spec,weight),row in zip(cases(),groups['challenge'],strict=True):
        ensure(row['title']==title and tuple(row['spec'])==spec and row['weight']==weight,'Recipe drift')
        targets=set() if weight is None else ids
        if weight:
            targets=ids|{i+1 for i in ids}
        ensure(row['edited']==sorted(targets),'Edit map drift')
        add('challenge',row['v46'],row['v47'],targets)
    # v46 matched both v45 control ledgers exactly. Use the verified shared maps.
    moving=lines(HERE/'moving-controls.jsonl')
    ensure(len(moving)==62,'Wrong motion control count')
    for i,(old,row) in enumerate(zip(moving,groups['moving'],strict=True)):
        ensure(all(row[k]==old[k] for k in ('title','trial','decoded')),'Motion drift')
        add('interruption' if i<30 else 'later_motion',old['v45'],row['v47'],old['edits'])
    probe=lines(HERE/'v45-cadence.jsonl')
    ensure(len(probe)==28,'Wrong cadence count')
    for old,row in zip(probe,groups['cadence'],strict=True):
        ensure(all(row[k]==old[k] for k in ('title','trial','decoded','edits')),'Cadence drift')
        add('cadence',old,row,old['edits'])
    return totals


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('v46','v47','cache','out'):
        p.add_argument('--'+key,type=Path)
    p.add_argument('--floor-gib',type=int,default=16)
    args=p.parse_args()
    saved=lines(HERE/'v47-probes.jsonl')
    if args.out:
        ensure(args.v46 and args.v47 and args.cache and args.floor_gib>=0,'Missing inputs')
        generate(args)
        ensure(lines(args.out)==saved,'Changed control replay')
    for key,value in verify(saved).items():
        print(key,dict(value))


if __name__=='__main__':
    main()
