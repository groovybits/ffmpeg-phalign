# SPDX-License-Identifier: LGPL-2.1-or-later
"""Use measured baseline and retry maps on original, flat, striped and fresh center edits."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
gate = runpy.run_path(str(HERE/'history-gate.py'))
ranges = runpy.run_path(str(HERE/'neighbor-range.py'))
s, m, read, budget, ensure, bars = (ranges[k] for k in ('s','m','read','budget','ensure','bars'))
a = s['a']
FAMILIES = ('clean','stripes','mild','fresh')


def controls(pair,name,site,kind,records):
    """All edits are on the second deck. Reversing a comparison reverses the decks."""
    if kind=='stripes':
        for tag,plane,amp in bars['PROBES']:
            prior = next(r for r in records if tuple(r['site'])==site and r['variant']==tag)
            yield tag,bars['alter'](pair,name,site,plane,amp),prior
        return
    i,j = site
    prefix = 'rows' if kind=='mild' else 'alternate'
    seed = sha256(f'{prefix}/{name}/{i}/{j}'.encode()).digest()
    if kind=='mild':
        expected = ranges['mild'](pair,name,site)
    for plane,channel in enumerate(['Y','Cb','Cr']):
        scale = 2 if plane else 1
        for pattern in (('flat3','rows4') if kind=='mild' else ('check5','line7')):
            tag = pattern+'-'+channel
            b = bytearray(pair[1])
            x,y = 2*(seed[0]%121),2*(seed[1]%67)
            for k,pos in enumerate(s['e']['region'](x,y,plane)):
                v,u = divmod(k,16//scale)
                if pattern=='flat3':
                    delta = 3
                elif pattern=='rows4':
                    delta = 4*(-1 if (v*scale//2)%2 else 1)
                elif pattern=='check5':
                    delta = 5*(-1 if (u+v+seed[2])%2 else 1)
                else:
                    if v*scale//2 != seed[3]%6:
                        continue
                    delta = 7*(-1 if seed[2]%2 else 1)
                p = j*m.SIZE+pos
                b[p] = min(255,max(0,b[p]+delta))
            ensure(b!=pair[1],'Missing change')
            changed = [pair[0],bytes(b)]
            if kind=='mild':
                ensure(expected[tag]==ranges['residuals'](changed,site),'Mild probes differ')
            yield tag,changed,None


def score(pair,pts,before,after):
    fixed = set(map(tuple,before['pairs']))
    retry = set(map(tuple,after['pairs']))
    ensure(len(fixed)==len(before['pairs']) and len(retry)==len(after['pairs']),'Duplicate')
    ensure(fixed<=retry,'Retry lost a prior pair')
    distances = dict(zip(map(tuple,after['pairs']),after['distance'],strict=True))
    ensure(all(distances[tuple(p)]==d for p,d in zip(before['pairs'],before['distance'],strict=True)),
           'Old distance changed')
    proposals = []
    for site in sorted(retry-fixed):
        anchors,peaks = gate['examine'](pair,fixed,pts,site)
        swapped = {(v,u) for u,v in fixed}
        rev,other = gate['examine'](pair[::-1],swapped,pts[::-1],site[::-1])
        ensure(anchors==[(v,u) for u,v in rev] and peaks==other,'Order changed')
        proposals.append(dict(site=site,anchors=anchors,peaks=peaks))
    return proposals


def trial(args,row,reference,pair,prior):
    if args.stop_file and args.stop_file.exists():
        raise RuntimeError('Foreground work started')
    pts = row['pts_ms']
    data = reference+s['decks'](args.ffmpeg,pair[1:],pts[1:])
    _,base = s['inspect'](args.baseline,data,pair,pts)
    _,retry = s['inspect'](args.retry,data,pair,pts)
    result = dict(digest=sha256(pair[1]).hexdigest(),before=a['checksum'](base),
                  after=a['checksum'](retry),prior=len(base['pairs']))
    if prior:
        ensure(all(result[k]==prior[k] for k in result),'Prior map or decoded delivery changed')
    result['proposals'] = score(pair,pts,base,retry)
    return result,base


def driver(args):
    edits,isolates,targets = [read(k+'.json') for k in ('rival-edits','rival-isolate','neighbor-stripes')]
    native = read('neighbor-native.json')
    for name,row,_,_,_ in budget['inventory'](args.clock):
        if name not in targets['cases']:
            continue
        ensure(row['split']=='development' and budget['fc'].category(row['case']) in
               ('edits','compression'),'Unexpected comparison')
        if args.stop_file and args.stop_file.exists():
            raise RuntimeError('Foreground work started')
        base,raw,rate = s['inputs'](row,args)
        reference = s['decks'](args.ffmpeg,base[:1],row['pts_ms'][:1])
        edit = edits[name]
        records = targets['cases'][name]
        locations = sorted({(item['change'],tuple(item['site'])) for item in records})
        cases = []
        for change in sorted({key for key,_ in locations}):
            isolate = isolates[name][change]
            hybrid = s['isolated'](raw,rate,row,base,edit['edits'][change],edit['ij'][1],
                                    edit['xy'],isolate['sha256'])
            test = native['isolated'][name]['isolated/'+change]
            old = dict(digest=isolate['sha256'],before=isolate['map_digest'],
                       after=test['map_digest'],prior=isolate['correct'])
            def generate():
                yield 'clean','original',None,hybrid,old
                for key,site in locations:
                    if key!=change:
                        continue
                    for kind in FAMILIES[1:]:
                        for tag,data,prior in controls(hybrid,name,site,kind,records):
                            yield kind,tag,site,data,prior
            for kind,tag,site,data,prior in generate():
                if args.group and kind!=args.group:
                    continue
                r,fixed = trial(args,row,reference,data,prior)
                # Only now supply the edit list to the scorer.
                truth = budget['fc'].validate_truth(row)-{tuple(edit['ij']),site}
                ensure(set(map(tuple,fixed['pairs']))<=truth,'Existing baseline error')
                for p in r['proposals']:
                    p['valid'] = p['site'] in truth
                if prior and 'wrong' in prior:
                    wrong = [list(p['site']) for p in r['proposals'] if not p['valid']]
                    ensure(wrong==prior['wrong'],'Prior wrong pairs changed')
                r.update(kind=kind,variant=tag,change=change,altered=site,eligible=len(truth))
                cases.append(r)
        print(name,len(cases),file=sys.stderr,flush=True)
        yield name,cases


def summary(cases):
    out = {}
    for kind in FAMILIES:
        trials = [r for rows in cases.values() for r in rows if r['kind']==kind]
        if not trials:
            continue
        entries = [p for r in trials for p in r['proposals']]
        record = dict(trials=len(trials),eligible=sum(r['eligible'] for r in trials),
                      prior=sum(r['prior'] for r in trials),no_context=sum(not p['anchors'] for p in entries))
        for method in ('retry',*gate['NAMES']):
            passed = [p for p in entries if method=='retry' or gate['votes'](p['peaks'])[method]]
            record[method]=[sum(p['valid'] for p in passed),sum(not p['valid'] for p in passed)]
        out[kind] = record
    return out


def parse():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('clock','ffmpeg','baseline','retry'):
        p.add_argument(key,type=Path)
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--stop-file',type=Path)
    p.add_argument('--verify',type=Path)
    p.add_argument('--group',choices=FAMILIES)
    args = p.parse_args()
    args.checkpoints = args.cache  # Offline loader only. Nothing is written to the media cache.
    return args


if __name__=='__main__':
    args = parse()
    cases = dict(driver(args))
    totals = summary(cases)
    counts = dict(clean=5,stripes=32,mild=48,fresh=48)
    ensure({k:r['trials'] for k,r in totals.items()}==
           {k:v for k,v in counts.items() if not args.group or args.group==k},'Coverage')
    report = dict(cases=cases,totals=totals)
    if args.verify:
        expected=json.loads(args.verify.read_bytes())
        selected={k:[r for r in v if not args.group or r['kind']==args.group]
                  for k,v in expected['cases'].items()}
        ensure(json.loads(json.dumps(cases))==selected and
               totals=={k:expected['totals'][k] for k in totals},'History replay differs')
    else:
        print(json.dumps(report,sort_keys=True))
