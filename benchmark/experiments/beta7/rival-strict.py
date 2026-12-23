# SPDX-License-Identifier: LGPL-2.1-or-later
"""Challenge every remaining development site under the combined ratio and line checks."""
from hashlib import sha256
from pathlib import Path
import argparse
import json
import runpy
import shutil
import sys

HERE = Path(__file__).resolve().parent
h = runpy.run_path(str(HERE/'rival-actual.py'))
a, e, bench, ensure, budget, m = (h[k] for k in ('a','e','bench','ensure','budget','m'))
VARIANTS = [('Y4',0,4),('Y6',0,6),('Cb6',1,6),('Cr6',2,6)]


def passes(r):
    return bool(r[1] and r[3] and not r[5] and not r[6])


def trial(row, trace, prior, ij, clean, xy, variant, step, args, tools):
    def load(ident):
        entry = bench.BY_ID[ident]
        ensure(entry['split']=='development' and entry['kind']=='progressive','Invalid source')
        f = m.source(entry,args.cache,args.checkpoints,True,a['FLOOR'])
        return m.decode(f,m.N,True)
    source = row['source']
    ref = load(source)
    other = load(bench.BY_ID[source]['other']) if row['case']=='ad_insert' else None
    i,j = ij
    raw, _, _, rate, _, _ = m.progressive(ref,row['case'],other)
    pair = a['delivered'](ref,other,row)
    stamps = row['pts_ms']
    ensure(raw[j]==ref[i] and a['probe'](args.rival,pair,stamps,trace['pairs'],[ij])==[clean],
           'Unconfirmed clean proposal')
    key,plane,amplitude = variant
    changed = bytearray(raw[j])
    area = e['region'](*xy,plane)
    for p in area:
        changed[p] = min(255,max(0,changed[p]+step))
    ensure(abs(step)==amplitude and bytes(changed) not in ref, 'No new edit')
    raw[j] = bytes(changed)
    data, pts = a['encode'](raw,rate,row['case'])
    ensure(pts==stamps[1] and len(data)==len(pair[1]),'Changed timestamps')
    changed_inside = sum(data[j*m.SIZE+p]!=pair[1][j*m.SIZE+p] for p in area)
    decoded = [data[k:k+m.SIZE] for k in range(0,len(data),m.SIZE)]
    decks = [ref,decoded]
    if pair[1]!=data:
        current = h['maps'](tools,decks,stamps,row['rate'])
    else:
        current = {k:trace[k] for k in ('pairs','distance','pins')}
    pairs = current['pairs']
    proposals = h['additions'](args.clock,args.rival,decks,stamps,pairs)
    valid = budget['fc'].validate_truth(row)-{ij}
    accepted = set(map(tuple,pairs))
    ensure(prior<=valid and ij not in prior,'Wrong site')
    return dict(variant=key,step=step,inside=changed_inside,identical=pair[1]==data,
                sha256=sha256(data).hexdigest(),map_digest=a['checksum'](current),
                eligible=len(valid),correct=len(accepted&valid),wrong=sorted(accepted-valid),
                lost=sorted(prior-accepted),gained=len((accepted&valid)-prior),proposals=proposals)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ('clock','rival','build'):
        p.add_argument(k,type=Path)
    for k in ('cache','checkpoints'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--stop-file',type=Path)
    p.add_argument('--verify',type=Path)
    args = p.parse_args()
    args.checkpoints.mkdir(parents=True,exist_ok=True)
    tools = [args.build/k for k in ('framealign','ffmpeg')]
    files = [Path(__file__),HERE/'rival-actual.py',HERE/'rival-edits.py',HERE/'vote-audit.py',
             HERE/'rival-dev.json',args.clock,args.rival,Path(m.__file__),Path(h['compare'].__file__),
             *tools,*[Path(shutil.which(x)) for x in ('ffmpeg','ffprobe')]]
    version = a['checksum']([m.sha(f) for f in files])
    baseline = json.loads((HERE/'rival-dev.json').read_bytes())['cases']
    results = {}
    for name,row,trace,prior,offers in budget['inventory'](args.clock):
        if name not in baseline:
            continue
        ensure(row['split']=='development' and budget['fc'].category(row['case']) in
               ('edits','compression'),'Wrong group')
        for ij,clean in zip(sorted(offers['phase']),baseline[name]['rows'],strict=True):
            if not passes(clean):
                continue
            ensure(name not in results,'Duplicate site')
            seed = sha256(('second/'+name).encode()).digest()
            xy = [2*(seed[0]%121),2*(seed[1]%67)]
            group = []
            results[name] = dict(ij=list(ij),xy=xy,clean=clean,trials=group)
            for variant in VARIANTS:
                for sign in (-1,1):
                    if args.stop_file and args.stop_file.exists():
                        raise RuntimeError('Foreground work started')
                    step = variant[2]*sign
                    def calculate():
                        return trial(row,trace,prior,ij,clean,xy,variant,step,args,tools)
                    signature = a['checksum']([version,name,trace['pairs'],row['decoded_sha256'],
                                               row['pts_ms'],ij,xy,variant,step])
                    path = args.checkpoints/(name+'-'+variant[0]+str(sign)+'.json')
                    group.append(a['checkpoint'](path,signature,calculate))
                    print(name,variant[0],step,file=sys.stderr,flush=True)
    ensure(len(results)==2,'Selection changed')
    if args.verify:
        ensure(results==json.loads(args.verify.read_bytes()),'Changed results')
        print('Verified 16 direct challenges')
    else:
        print(json.dumps(results,sort_keys=True))


if __name__=='__main__':
    main()
