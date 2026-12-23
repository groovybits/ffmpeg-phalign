# SPDX-License-Identifier: LGPL-2.1-or-later
"""Try changes with opposite signs and smaller flat changes at each new winning site."""
from pathlib import Path
from hashlib import sha256
import argparse
import json
import runpy
import shutil
import sys

HERE = Path(__file__).resolve().parent
n = runpy.run_path(str(HERE/'neighbor-native.py'))
s, a, ensure, budget, m, read, h = (n[k] for k in ('s','a','ensure','budget','m','read','h'))
PROBES = [('flat-Y4',0,4), ('bars-Y8',0,8), ('bars-Cb8',1,8), ('bars-Cr8',2,8)]


def alter(pair, name, ij, plane, amplitude):
    i, j = ij
    seed = sha256(f'stripes/{name}/{i}/{j}'.encode()).digest()
    xy = [2*(seed[0]%121),2*(seed[1]%67)]
    b = bytearray(pair[1])
    for col, pos in enumerate(s['e']['region'](*xy,plane)):
        # Two luma columns correspond to one 4:2:0 chroma column.
        flip = amplitude==8 and (col//(1 if plane else 2))%2
        delta = -amplitude if flip else amplitude
        k = j*m.SIZE+pos
        b[k] = min(255,max(0,b[k]+delta))
    ensure(b!=pair[1], 'Missing change')
    return [pair[0],bytes(b)]


def measure(args, name, row, chosen, edits, isolates, tools):
    base, raw, rate = s['inputs'](row,args)
    pts = row['pts_ms']
    ref = s['decks'](args.ffmpeg,base[:1],pts[:1])
    valid = budget['fc'].validate_truth(row)-{tuple(edits['ij'])}
    out = []
    for change, sites in chosen.items():
        hybrid = s['isolated'](raw,rate,row,base,edits['edits'][change],
                               edits['ij'][1],edits['xy'],isolates[change]['sha256'])
        for ij in sites:
            ensure(ij in valid,'Invalid site')
            for label, plane, amp in PROBES:
                if args.stop_file and args.stop_file.exists():
                    raise RuntimeError('Foreground work started')
                pair = alter(hybrid,name,ij,plane,amp)
                data = ref+s['decks'](args.ffmpeg,pair[1:],pts[1:])
                _,old = s['inspect'](args.baseline,data,pair,pts)
                raw_pair = [[stream[i:i+m.SIZE] for i in range(0,len(stream),m.SIZE)] for stream in pair]
                new = h['maps'](tools,raw_pair,pts,row['rate'])
                prior, actual = [set(map(tuple,z['pairs'])) for z in (old,new)]
                eligible = valid-{ij}
                ensure(prior<=eligible,'Unexpected prior error')
                out.append(dict(site=ij,change=change,variant=label,
                                digest=sha256(pair[1]).hexdigest(),eligible=len(eligible),
                                before=a['checksum'](old),after=a['checksum'](new),
                                prior=len(prior),correct=len(actual&eligible),
                                prior_wrong=[],wrong=sorted(actual-eligible),
                                added_wrong=sorted(actual-eligible),gained=sorted((actual-prior)&eligible),
                                lost=sorted(prior-actual)))
    return out


def main(args):
    edits, isolates, trial = [read(k+'.json') for k in ('rival-edits','rival-isolate','neighbor-color')]
    tools = [args.build/k for k in ('framealign','ffmpeg')]
    version = a['checksum']([m.sha(f) for f in [Path(__file__),args.clock,args.ffmpeg,args.baseline,
               Path(m.__file__),Path(h['compare'].__file__),HERE/'rival-actual.py',HERE/'stage-trace.py',
               HERE/'vote-audit.py',HERE/'rival-edits.py',*tools,
               *[Path(shutil.which(k)) for k in ('ffmpeg','ffprobe')]]])
    results = {}
    for name,row,_,_,_ in budget['inventory'](args.clock):
        if name not in isolates:
            continue
        ensure(row['split']=='development' and budget['fc'].category(row['case']) in
               ('edits','compression'),'Wrong group')
        seen, chosen = set(), {}
        for change in sorted(isolates[name],key=lambda k:int(k[1:]),reverse=True):
            recovered = trial['cases'][name]['isolated/'+change]['recovered']
            sites = set(map(tuple,recovered))-seen
            if sites:
                chosen[change] = sorted(sites)
                seen.update(sites)
        if not seen:
            continue
        key = a['checksum']([version,name,row['decoded_sha256'],row['pts_ms'],edits[name],
                             isolates[name],chosen])
        def run():
            return measure(args,name,row,chosen,edits[name],isolates[name],tools)
        results[name] = a['checkpoint'](args.checkpoints/(name+'.json'),key,run)
        print(name,len(results[name]),file=sys.stderr,flush=True)
    totals = n['focus']['summarize'](results)
    ensure(totals['all']['trials']==32,'Missing cases')
    report = dict(cases=results,totals=totals)
    if args.verify:
        ensure(report==json.loads(args.verify.read_bytes()),'Results differ')
    else:
        print(json.dumps(report,sort_keys=True))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('clock','ffmpeg','baseline','build'):
        p.add_argument(key,type=Path)
    for key in ('cache','checkpoints'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--stop-file',type=Path)
    p.add_argument('--verify',type=Path)
    args=p.parse_args()
    args.checkpoints.mkdir(parents=True,exist_ok=True)
    main(args)
