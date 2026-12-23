# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check experiment outputs against the native maps. Keep these trials out of the score."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
import json
import runpy
import sys

HERE = Path(__file__).resolve().parent
s = runpy.run_path(str(HERE/'stage-trace.py'))
a, bench, ensure, budget, m, read = (s[k] for k in ('a','bench','ensure','budget','m','read'))


def compare(args, data, raw, pts, expected, valid, lost=()):
    new, fields = s['inspect'](args.driver,data,raw,pts)
    accepted = set(map(tuple,fields['pairs']))
    ensure(len(accepted)==len(fields['pairs']),'Duplicate')
    previous = accepted
    actual = a['checksum'](fields)
    if actual!=expected:
        base, older = s['inspect'](args.baseline,data,raw,pts)
        ensure(a['checksum'](older)==expected,'Native baseline differs')
        previous = set(map(tuple,older['pairs']))
        distances = {tuple(p[:2]):p[2] for p in base['final']}
        ensure(all(distances.get(tuple(p[:2]),p[2])==p[2] for p in new['final']),'Changed distance')
    ensure(previous<=valid, 'Unexpected existing false pair')
    extra = accepted-previous
    return dict(eligible=len(valid),prior=len(previous),correct=len(accepted&valid),
                recovered=sorted(extra & set(map(tuple,lost))),gained=sorted(extra&valid),
                lost=sorted(previous-accepted),wrong=sorted(accepted-valid),map_digest=actual)


def run(args, row, trace, edit, actual, isolates, strict):
    original,raw,rate = s['inputs'](row,args)
    pts = row['pts_ms']
    valid = budget['fc'].validate_truth(row)
    output = {}
    data = s['decks'](args.ffmpeg,original,pts)
    digest = a['checksum']({k:trace[k] for k in ('pairs','distance','pins')})
    output['original'] = compare(args,data,original,pts,digest,valid)
    def score(key, delivery, target, meta):
        if args.stop_file and args.stop_file.exists():
            raise RuntimeError('Foreground work started')
        prepared = data[:1]+s['decks'](args.ffmpeg,[delivery],pts[1:])
        r = compare(args,prepared,[original[0],delivery],pts,meta['map_digest'],
                    valid-{tuple(target)},meta['lost'])
        ensure(r['eligible']==meta['eligible'] and r['prior']==meta['correct'],'Score changed')
        output[key] = r
    j = edit['ij'][1]
    for key,record in edit['edits'].items():
        delivered = s['encode'](raw,rate,row,j,edit['xy'],2 if key=='Cr17' else 0,
                                record['step'],record['sha256'])
        if key in isolates:
            i0,i1=j*m.SIZE,(j+1)*m.SIZE
            hybrid = original[1][:i0]+delivered[i0:i1]+original[1][i1:]
            ensure(sha256(hybrid).hexdigest()==isolates[key]['sha256'],'Wrong hybrid')
            score('isolated/'+key,hybrid,edit['ij'],isolates[key])
        if delivered==original[1]:
            ensure(actual[key]['map_digest']==digest,'Unchanged clip, changed map')
            keep = json.loads(json.dumps(output["original"]))
            keep['eligible']-=1
            if edit['ij'] in keep['gained']:
                keep['gained'].remove(edit['ij'])
                keep['correct']-=1
                keep['wrong']=[edit['ij']]
            output['encoded/'+key] = keep
        else:
            score('encoded/'+key,delivered,edit['ij'],actual[key])
    if strict:
        for k,trial in enumerate(strict['trials']):
            plane = {'Y4':0,'Y6':0,'Cb6':1,'Cr6':2}[trial['variant']]
            delivery = s['encode'](raw,rate,row,strict['ij'][1],strict['xy'],plane,
                                   trial['step'],trial['sha256'])
            score('targeted/'+str(k),delivery,strict['ij'],trial)
    return output


def summarize(cases):
    totals = {}
    for name, trials in cases.items():
        for key, result in trials.items():
            v = totals.setdefault(key.split('/')[0],Counter())
            v['cases']+=1
            for field in ('prior','correct','eligible'):
                v[field]+=result[field]
            for field in ('gained','wrong','lost','recovered'):
                v[field]+=len(result[field])
            ensure(result['prior']+len(result['gained'])-len(result['lost'])==result['correct'],
                   'Totals differ')
    return totals


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('clock','ffmpeg','baseline','driver'):
        p.add_argument(key,type=Path)
    for key in ('cache','checkpoints'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--stop-file',type=Path)
    p.add_argument('--verify',type=Path)
    args=p.parse_args()
    args.checkpoints.mkdir(parents=True,exist_ok=True)
    return args


def main(args):
    edits,tests,full,targets = [read('rival-'+k+'.json') for k in ('edits','isolate','actual','strict')]
    version = a['checksum']([m.sha(path) for path in (Path(__file__),args.clock,args.ffmpeg,args.driver,
                 args.baseline,HERE/'stage-trace.py',HERE/'vote-audit.py',HERE/'rival-neighbors.py',
                 HERE/'rival-edits.py',Path(m.__file__))])
    results={}
    for name,row,trace,_,_ in budget['inventory'](args.clock):
        if name not in edits:
            continue
        ensure(row['split']=='development' and budget['fc'].category(row['case']) in
               ('edits','compression'),'Wrong group')
        parts=edits[name],full[name],tests.get(name,{}),targets.get(name)
        key = a['checksum']([version,name,row['pts_ms'],row['decoded_sha256'],trace,parts])
        def calculate():
            return run(args,row,trace,*parts)
        results[name] = a['checkpoint'](args.checkpoints/(name+'.json'),key,calculate)
        print(name,[(k,r['gained'],r['wrong'],r['lost']) for k,r in results[name].items()
                    if r['gained'] or r['lost'] or r['wrong']],file=sys.stderr,flush=True)
    ensure(results.keys()==edits.keys(),'Missing cases')
    report = dict(cases=results,totals=summarize(results))
    if args.verify:
        ensure(report==json.loads(args.verify.read_bytes()),'Results differ')
    else:
        print(json.dumps(report,sort_keys=True))


if __name__=='__main__':
    main(arguments())
