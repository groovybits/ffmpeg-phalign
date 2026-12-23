# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check the separate instrumented predictions against both actual file interfaces."""
from pathlib import Path
from hashlib import sha256
import argparse
import json
import runpy
import shutil
import sys

HERE = Path(__file__).resolve().parent
focus = runpy.run_path(str(HERE/'neighbor-focus.py'))
h = runpy.run_path(str(HERE/'rival-actual.py'))
s, a, ensure, budget, m, read = (focus[k] for k in ('s','a','ensure','budget','m','read'))


def interventions(row, group, name, args, controls, encoded, altered, probes):
    base, raw, rate = s['inputs'](row,args)
    edit, isolates, strong = controls
    points = edit['ij']
    site = points[1]
    if group=='original':
        yield 'original',base,encoded[name]['original']['map_digest'],[]
    if group=='encoded':
        for key,c in edit['edits'].items():
            stream = s['encode'](raw,rate,row,site,edit['xy'],2 if key=='Cr17' else 0,c['step'],c['sha256'])
            label = 'encoded/'+key
            yield label,[base[0],stream],encoded[name][label]['map_digest'],[points]
    if group=='targeted':
        for k,test in enumerate(strong['trials']):
            plane = {'Y4':0,'Y6':0,'Cb6':1,'Cr6':2}[test['variant']]
            stream = s['encode'](raw,rate,row,strong['ij'][1],strong['xy'],plane,test['step'],test['sha256'])
            label = 'targeted/'+str(k)
            yield label,[base[0],stream],encoded[name][label]['map_digest'],[strong['ij']]
    if group in ('isolated','focus'):
        for key,record in isolates.items():
            queries = [r for r in altered[name] if r['change']==key] if group=='focus' else []
            if group=='focus' and not queries:
                continue
            hybrid = s['isolated'](raw,rate,row,base,edit['edits'][key],site,edit['xy'],record['sha256'])
            if group=='isolated':
                label = 'isolated/'+key
                yield label,hybrid,encoded[name][label]['map_digest'],[points]
            for query in queries:
                plane,amp = probes[query['variant']]
                xy = query['site']
                changed = focus['edit_center'](name,xy,plane,amp,hybrid)
                ensure(sha256(changed[1]).hexdigest()==query['digest'],'Alteration mismatch')
                label = 'focus/'+key+'-'+str(xy[0])+'-'+query['variant']
                yield label,changed,query['after'],[points,xy]


def verify(tools,pair,pts,rates,digest,truth,excluded):
    raw=[[data[i:i+m.SIZE] for i in range(0,len(data),m.SIZE)] for data in pair]
    report = h['maps'](tools,raw,pts,rates)
    ensure(a['checksum'](report)==digest,'Map, distance or output bytes differ from Rust prediction')
    selected=set(map(tuple,report['pairs']))
    valid=truth-set(map(tuple,excluded))
    ensure(selected<=valid, 'False admission in native tools')
    return dict(eligible=len(valid),correct=len(selected),map_digest=digest)


def main(args):
    edits,isolates,strong = [read('rival-'+k+'.json') for k in ('edits','isolate','strict')]
    encoded = json.loads(args.trial.read_bytes())['cases']
    altered = json.loads(args.focus.read_bytes())['cases']
    probes = {key:(p,amp) for key,p,amp in focus['LEVELS']}
    tools = [args.build/k for k in ('framealign','ffmpeg')]
    version = a['checksum']([m.sha(f) for f in [Path(__file__),args.clock,Path(m.__file__),
              Path(h['compare'].__file__),HERE/'rival-actual.py',HERE/'stage-trace.py',
              HERE/'neighbor-focus.py',HERE/'vote-audit.py',HERE/'rival-edits.py',*tools,
              *[Path(shutil.which(k)) for k in ('ffmpeg','ffprobe')]]])
    index={k:r for k,r,_,_,_ in budget['inventory'](args.clock) if k in edits}
    results = {}
    for group, tests in [('isolated',isolates),('focus',altered),('encoded',edits),
                         ('targeted',strong),('original',edits)]:
        if args.group and args.group!=group:
            continue
        result = {}
        for name in sorted(tests):
            if args.stop_file and args.stop_file.exists():
                raise RuntimeError('Foreground work started')
            row=index[name]
            ensure(row['split']=='development' and budget['fc'].category(row['case']) in
                   ('edits','compression'),'Wrong group')
            truth=budget['fc'].validate_truth(row)
            controls=edits[name],isolates.get(name,{}),strong.get(name)
            key=a['checksum']([version,name,group,row['decoded_sha256'],row['pts_ms'],
                  controls,encoded[name],altered.get(name)])
            def calculate():
                entries = {}
                for label,pair,digest,excluded in interventions(row,group,name,args,controls,
                                                               encoded,altered,probes):
                    if args.stop_file and args.stop_file.exists():
                        raise RuntimeError('Foreground work started')
                    def run():
                        return verify(tools,pair,row['pts_ms'],row['rate'],digest,truth,excluded)
                    path = args.checkpoints/(name+'-'+label.replace('/','-')+'.json')
                    entries[label]=a['checkpoint'](path,a['checksum']([key,label,digest]),run)
                return entries
            result[name]=a['checkpoint'](args.checkpoints/(name+'-'+group+'-all.json'),key,calculate)
            print(group,name,len(result[name]),file=sys.stderr,flush=True)
        count=sum(map(len,result.values()))
        expected=dict(isolated=16,focus=72,encoded=56,targeted=16,original=14)
        ensure(count==expected[group],'Incomplete native checks')
        results[group]=result
    if args.verify:
        expected=json.loads(args.verify.read_bytes())
        ensure(results=={k:expected[k] for k in results},'Different evidence')
    else:
        print(json.dumps(results,sort_keys=True))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('clock','build'):
        p.add_argument(key,type=Path)
    for key in ('cache','checkpoints'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--trial',type=Path,default=HERE/'neighbor-color.json')
    p.add_argument('--focus',type=Path,default=HERE/'neighbor-focus-color.json')
    p.add_argument('--group',choices=('original','isolated','encoded','focus','targeted'))
    p.add_argument('--stop-file',type=Path)
    p.add_argument('--verify',type=Path)
    args=p.parse_args()
    args.checkpoints.mkdir(exist_ok=True,parents=True)
    main(args)
