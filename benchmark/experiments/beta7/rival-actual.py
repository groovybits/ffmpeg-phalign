# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fresh CLI + FFmpeg maps of the generated edits. Check each returned frame and timestamp."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import argparse
import json
import runpy
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
e = runpy.run_path(str(HERE/'rival-edits.py'))
a, bench, ensure, budget, m = (e[k] for k in ('a','bench','ensure','budget','m'))
from replay import compare  # noqa: E402

MiB = 2**20


def inputs(raw, times, rates, tmp):
    # Only materialize two bounded lossless excerpts. Re-encode the actual
    # perturbation to the original codec in memory before this step.
    ensure(shutil.disk_usage(tmp).free >= a['FLOOR']+64*MiB, 'Space floor')
    files = []
    for frames, stamps, rate in zip(raw,times,rates,strict=True):
        ensure(len(frames)==len(stamps)<=144 and all(len(f)==55296 for f in frames), 'Frame budget')
        path = tmp/(str(len(files))+'.mkv')
        ensure(m.encode(frames,rate,path,'identity',stamps)==stamps, 'Retiming')
        ensure(path.stat().st_size<=8*MiB, 'Excerpt too large')
        ensure(m.decode(path,len(frames))==frames, 'Lossless staging error')
        files.append(path)
    # Two inputs at most 8 MiB each plus both verified pins of at most
    # 144*55296 bytes each. No raw reference or source copies on disk.
    ensure(shutil.disk_usage(tmp).free >= a['FLOOR']+32*MiB, 'Output floor')
    return files


def maps(tools, raw, times, rates):
    checked = []
    verify = compare._verify
    with TemporaryDirectory() as directory:
        tmp = Path(directory)
        files = inputs(raw,times,rates,tmp)
        for step in (1,-1):
            def audit(log,report,outputs,frames):
                pairs = verify(log, report, outputs, frames)
                ensure([report[k+'_timing']['pts_us'] for k in ('left','right')]==
                       [[1000*(t-ts[0]) for t in ts] for ts in times[::step]], 'Wrong clock')
                checked.append(dict(pairs=[p[::step] for p in pairs], distance=[r[2] for r in report['pairs']],
                                    pins=[m.sha(f) for f in outputs[::step]]))
                return pairs
            with patch.object(compare,'_verify',audit):
                compare.run(*tools,'regional',files[::step],raw[::step],tmp)
    ensure(len(checked)==2 and checked[0]==checked[1], 'Different input orders')
    return checked[0]


def additions(clock, rival, raw, times, pairs):
    header = [*map(len,times),len(pairs),*[1000*t for ts in times for t in ts],
              *[v for p in pairs for v in p]]
    phase = json.loads(subprocess.check_output([clock], input=(' '.join(map(str,header))+'\n').encode(),
                                               timeout=15))
    scores = a['probe'](rival, list(map(b''.join,raw)), times, pairs, phase)
    return [[*p,*s] for p,s in zip(phase,scores,strict=True)]


def delivery(name, row, trace, prior, example, key, args, tools):
    def load(ident):
        entry = bench.BY_ID[ident]
        ensure(entry['split']=='development' and entry['kind']=='progressive','Invalid source')
        f = m.source(entry,args.cache,args.checkpoints,True,a['FLOOR'])
        return m.decode(f,m.N,True)
    source = row['source']
    ref = load(source)
    ensure(sha256(b''.join(ref)).hexdigest()==row['decoded_sha256'][0], 'Reference changed')
    other = load(bench.BY_ID[source]['other']) if row['case']=='ad_insert' else None
    raw, lineage, ar, br, _, _ = m.progressive(ref,row['case'],other)
    ensure(lineage==row['lineage'] and [ar,br]==row['rate'], 'Different recipe')
    edit = example['edits'][key]
    i,j = example['ij']
    ensure(raw[j]==ref[i], 'Invalid challenge site')
    plane,step = {k:(p,d) for k,p,d in e['VARIANTS']}[key]
    ensure(abs(edit['step'])==step, 'Changed amplitude')
    patched = bytearray(raw[j])
    for p in e['region'](*example['xy'],plane):
        patched[p] = min(255,max(0,patched[p]+edit['step']))
    ensure(bytes(patched) not in ref,'Edit duplicates original')
    raw[j] = bytes(patched)
    stream, stamps = a['encode'](raw,br,row['case'])
    ensure(stamps==row['pts_ms'][1] and sha256(stream).hexdigest()==edit['sha256'], 'Wrong delivery')
    decoded = [stream[n:n+m.SIZE] for n in range(0,len(stream),m.SIZE)]
    decks = [ref,decoded]
    if edit['whole']:
        base = maps(tools,decks,row['pts_ms'],row['rate'])
    else:
        ensure(edit['sha256']==row['decoded_sha256'][1], 'Different picture bytes')
        base = {k:trace[k] for k in ('pairs','distance','pins')}
    pairs = base['pairs']
    proposals = additions(args.clock,args.rival,decks,row['pts_ms'],pairs)
    valid = budget['fc'].validate_truth(row)-{(i,j)}
    accepted = set(map(tuple,pairs))
    ensure((i,j) not in prior and len(pairs)==len(accepted), 'Unexpected map')
    return dict(eligible=len(valid), correct=len(valid & accepted), wrong=sorted(accepted-valid),
                gained=len((accepted&valid)-prior), lost=sorted(prior-accepted),
                map_digest=a['checksum'](base), rerun=edit['whole'], proposals=proposals)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ('clock','rival','build'):
        p.add_argument(k,type=Path)
    for k in ('cache','checkpoints'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--changes',type=Path,default=HERE/'rival-edits.json')
    p.add_argument('--stop-file',type=Path)
    p.add_argument('--verify',type=Path)
    args = p.parse_args()
    args.checkpoints.mkdir(parents=True,exist_ok=True)
    tools = [args.build/k for k in ('framealign','ffmpeg')]
    tests = json.loads(args.changes.read_bytes())
    files = [Path(__file__),HERE/'rival-edits.py',HERE/'vote-audit.py',args.changes,args.clock,
             args.rival,Path(m.__file__),Path(compare.__file__),*tools,
             *[Path(shutil.which(x)) for x in ('ffmpeg','ffprobe')]]
    version = a['checksum']([m.sha(f) for f in files])
    results = {}
    for name,row,trace,prior,offers in budget['inventory'](args.clock):
        if name not in tests:
            continue
        ensure(row['split']=='development' and budget['fc'].category(row['case']) in
               ('edits','compression') and tuple(tests[name]['ij']) in offers['phase'], 'Wrong group')
        results[name] = {}
        for key in sorted(tests[name]['edits']):
            if args.stop_file and args.stop_file.exists():
                raise RuntimeError('Foreground work started')
            def calculate():
                return delivery(name,row,trace,prior,tests[name],key,args,tools)
            signature = a['checksum']([version,name,key,trace['pairs'],row['decoded_sha256'],row['pts_ms']])
            path = args.checkpoints/(name+'-'+key+'.json')
            record = a['checkpoint'](path,signature,calculate)
            results[name][key] = record
            print(name,key,record['correct'],len(record['wrong']),len(record['proposals']),
                  file=sys.stderr,flush=True)
    ensure(len(results)==14 and all(len(v)==4 for v in results.values()),'Wrong group size')
    if args.verify:
        ensure(results == json.loads(args.verify.read_bytes()), 'Changed controls')
        print('Verified the 56 edit outcomes')
    else:
        print(json.dumps(results,sort_keys=True))


if __name__ == '__main__':
    main()
