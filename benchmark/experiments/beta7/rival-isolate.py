# SPDX-License-Identifier: LGPL-2.1-or-later
"""Substitute only the edited delivery's center picture. Keep every neighbor byte-identical."""
from pathlib import Path
from hashlib import sha256
import argparse
import json
import runpy
import shutil
import sys

HERE = Path(__file__).resolve().parent
h = runpy.run_path(str(HERE/'rival-actual.py'))
a, e, bench, ensure, budget, m = (h[k] for k in ('a','e','bench','ensure','budget','m'))


def isolate(name, row, prior, test, neighbors, args, tools):
    def load(ident):
        entry = bench.BY_ID[ident]
        ensure(entry['split']=='development' and entry['kind']=='progressive','Invalid source')
        f = m.source(entry,args.cache,args.checkpoints,True,a['FLOOR'])
        return m.decode(f,m.N,True)
    source = row['source']
    ref = load(source)
    other = load(bench.BY_ID[source]['other']) if row['case']=='ad_insert' else None
    raw, _, _, rate, _, _ = m.progressive(ref,row['case'],other)
    original = a['delivered'](ref,other,row)[1]
    decoded = [original[k:k+m.SIZE] for k in range(0,len(original),m.SIZE)]
    site = tuple(test['ij'])
    j = site[1]
    valid = budget['fc'].validate_truth(row)-{site}
    ensure(prior<=valid,'Changed accepted site')
    results, cache = {}, {}
    for key, observations in neighbors.items():
        if not any(v[3]==0 for v in observations):
            continue
        if args.stop_file and args.stop_file.exists():
            raise RuntimeError('Foreground work started')
        change = test['edits'][key]
        patch = bytearray(raw[j])
        for p in e['region'](*test['xy'],2 if key=='Cr17' else 0):
            patch[p] = min(255,max(0,patch[p]+change['step']))
        altered = list(raw)
        altered[j] = bytes(patch)
        data, times = a['encode'](altered,rate,row['case'])
        ensure(times==row['pts_ms'][1] and sha256(data).hexdigest()==change['sha256'],'Changed delivery')
        hybrid = list(decoded)
        hybrid[j] = data[j*m.SIZE:(j+1)*m.SIZE]
        ensure([k for k in range(len(decoded)) if hybrid[k]!=decoded[k]]==[j],'Invalid intervention')
        digest = sha256(b''.join(hybrid)).hexdigest()
        if digest not in cache:
            check = h['maps'](tools,[ref,hybrid],row['pts_ms'],row['rate'])
            accepted = set(map(tuple,check['pairs']))
            cache[digest] = dict(sha256=digest,map_digest=a['checksum'](check),eligible=len(valid),
                                 correct=len(valid&accepted),wrong=sorted(accepted-valid),
                                 lost=sorted(prior-accepted),gained=sorted((accepted&valid)-prior))
        results[key] = cache[digest]
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ('clock','build'):
        p.add_argument(k,type=Path)
    for k in ('cache','checkpoints'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--stop-file',type=Path)
    p.add_argument('--verify',type=Path)
    args = p.parse_args()
    args.checkpoints.mkdir(parents=True,exist_ok=True)
    tools = [args.build/k for k in ('framealign','ffmpeg')]
    edits = json.loads((HERE/'rival-edits.json').read_bytes())
    neighbors = json.loads((HERE/'rival-neighbors.json').read_bytes())
    files = [Path(__file__),HERE/'rival-edits.py',HERE/'rival-actual.py',HERE/'vote-audit.py',
             args.clock,Path(m.__file__),Path(h['compare'].__file__),*tools,
             *[Path(shutil.which(x)) for x in ('ffmpeg','ffprobe')]]
    version = a['checksum']([m.sha(f) for f in files])
    results = {}
    for name,row,_,prior,_ in budget['inventory'](args.clock):
        if not any(v[3]==0 for g in neighbors.get(name,{}).values() for v in g):
            continue
        ensure(row['split']=='development' and budget['fc'].category(row['case']) in
               ('edits','compression'),'Wrong group')
        signature = a['checksum']([version,name,row['decoded_sha256'],row['pts_ms'],sorted(prior),
                                   edits[name],neighbors[name]])
        def calculate():
            return isolate(name,row,prior,edits[name],neighbors[name],args,tools)
        results[name] = a['checkpoint'](args.checkpoints/(name+'.json'),signature,calculate)
        print(name,len(results[name]),flush=True,file=sys.stderr)
    ensure(len(results)==8 and sum(map(len,results.values()))==16,'Changed selection')
    if args.verify:
        ensure(results==json.loads(args.verify.read_bytes()),'Different isolation result')
    else:
        print(json.dumps(results,sort_keys=True))


if __name__=='__main__':
    main()
