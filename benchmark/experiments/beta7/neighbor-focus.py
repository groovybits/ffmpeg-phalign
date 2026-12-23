# SPDX-License-Identifier: LGPL-2.1-or-later
"""Independently alter the lost picture itself after decoding. Both maps start empty."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import runpy
import sys

HERE = Path(__file__).resolve().parent
trial = runpy.run_path(str(HERE/'neighbor-trial.py'))
s, a, ensure, budget, m, read = (trial[k] for k in ('s','a','ensure','budget','m','read'))
LEVELS = [('Y6',0,6),('Y24',0,24),('Cb8',1,8),('Cr8',2,8)]


def edit_center(name,coord,plane,amp,hybrid):
    i,j = coord
    seed = sha256(f'follow-up/{name}/{i}/{j}'.encode()).digest()
    xy = [2*(seed[0]%121),2*(seed[1]%67)]
    positions = s['e']['region'](*xy,plane)
    values = [j*m.SIZE+p for p in positions]
    b = bytearray(hybrid[1])
    direction = 1 if sum(b[k] for k in values)<128*len(values) else -1
    for k in values:
        b[k] = max(0,min(255,b[k]+direction*amp))
    ensure(hybrid[1]!=b, 'No second change')
    return [hybrid[0], bytes(b)]


def check(args,row,name,edit,isolated):
    original,raw,rate = s['inputs'](row,args)
    pts = row['pts_ms']
    valid = budget['fc'].validate_truth(row)-{tuple(edit['ij'])}
    ref = s['decks'](args.ffmpeg,original[:1],pts[:1])
    seen, result = set(),[]
    for key in sorted(isolated,key=lambda key:int(key[1:]),reverse=True):
        test = isolated[key]
        positions = sorted(set(map(tuple,test['lost']))-seen)
        if not positions:
            continue
        seen.update(positions)
        hybrid = s['isolated'](raw,rate,row,original,edit['edits'][key],edit['ij'][1],edit['xy'],test['sha256'])
        for ij in positions:
            ensure(ij in valid,'Not a clean neighbor')
            for variant, plane, amp in LEVELS:
                if args.stop_file and args.stop_file.exists():
                    raise RuntimeError('Foreground work started')
                pair = edit_center(name,ij,plane,amp,hybrid)
                data = ref+s['decks'](args.ffmpeg,pair[1:],pts[1:])
                _, before = s['inspect'](args.baseline,data,pair,pts)
                _, after = s['inspect'](args.driver,data,pair,pts)
                eligible = valid-{ij}
                old, new = [set(map(tuple,v['pairs'])) for v in (before,after)]
                result.append(dict(site=ij,change=key,variant=variant,
                                   digest=sha256(pair[1]).hexdigest(),eligible=len(eligible),
                                   before=a['checksum'](before),after=a['checksum'](after),
                                   prior=len(old&eligible),correct=len(new&eligible),
                                   prior_wrong=sorted(old-eligible),wrong=sorted(new-eligible),
                                   added_wrong=sorted(new-old-eligible),gained=sorted((new-old)&eligible),
                                   lost=sorted((old-new)&eligible)))
    return result


def summarize(cases):
    totals = {}
    for records in cases.values():
        for test in records:
            for group in ('all',test['variant']):
                v = totals.setdefault(group,Counter())
                v['trials']+=1
                for field in ('prior','correct','eligible'):
                    v[field]+=test[field]
                for field in ('gained','prior_wrong','added_wrong','wrong','lost'):
                    v[field]+=len(test[field])
                ensure(test['prior']+len(test['gained'])-len(test['lost'])==test['correct'],'Bad count')
    return totals


def main(args):
    edits,tests = read('rival-edits.json'),read('rival-isolate.json')
    version = a['checksum']([m.sha(path) for path in (Path(__file__),args.clock,args.ffmpeg,args.driver,
            args.baseline,HERE/'stage-trace.py',HERE/'vote-audit.py',HERE/'rival-neighbors.py',
            HERE/'rival-edits.py',Path(m.__file__))])
    results={}
    for name,row,_,_,_ in budget['inventory'](args.clock):
        if name not in tests:
            continue
        ensure(row['split']=='development' and budget['fc'].category(row['case']) in
               ('edits','compression'),'Wrong group')
        key = a['checksum']([version,name,row['pts_ms'],row['decoded_sha256'],edits[name],tests[name]])
        def calculate():
            return check(args,row,name,edits[name],tests[name])
        results[name] = a['checkpoint'](args.checkpoints/(name+'.json'),key,calculate)
        print(name,summarize({name:results[name]})['all'],file=sys.stderr,flush=True)
    totals = summarize(results)
    ensure(results.keys()==tests.keys() and totals['all']['trials']==72,'Missing cases')
    report = dict(cases=results,totals=totals)
    if args.verify:
        ensure(report==json.loads(args.verify.read_bytes()),'Results differ')
    else:
        print(json.dumps(report,sort_keys=True))


if __name__=='__main__':
    main(trial['arguments']())
