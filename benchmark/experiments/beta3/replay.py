# SPDX-License-Identifier: LGPL-2.1-or-later
"""Replay Benchmark 1.0 offline, checkpointing each case. One worker, two input orders."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import resource
import shutil
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
import bench
import compare
import fields
import media as m
import score
from media import ensure

GROUPS = [('core','evaluation','core'), ('crowd','evaluation','crowd'),
          ('core','development','dev'), ('crowd','development','cdev')]
ORDERS = ('forward','reverse')


def child_cpu():
    t = resource.getrusage(resource.RUSAGE_CHILDREN)
    return t.ru_utime + t.ru_stime


def record(row, case, ref, other, source, tmp, tools):
    calls, logs = [], []
    invoke, verify = compare._invoke, compare._verify

    def timed(command, *args, **kwargs):
        start = child_cpu()
        result = invoke(command, *args, **kwargs)
        if Path(command[0]) in tools['regional']:
            calls.append((Path(command[0]).name, round((child_cpu()-start)*1e6)))
        return result

    def checked(log, report, outputs, raw):
        pairs = verify(log, report, outputs, raw)
        logs.append(dict(distance=[p[2] for p in report['pairs']], steps=report['matched_steps'],
                         pts_us=[report[k+'_timing']['pts_us'] for k in ('left','right')],
                         hints=len(report['gap_hints']['rows']), output_sha256=[m.sha(p) for p in outputs]))
        return pairs

    with patch.object(compare, '_invoke', timed), patch.object(compare, '_verify', checked):
        result = bench.run_case(row, case, ref, other, source, tmp, tools, None)
    ensure([name for name,_ in calls] == [p.name for p in tools['regional']]*2 and len(logs)==2,
           'Wrong CLI/filter invocation count')
    for k, order in enumerate(ORDERS):
        record = logs[k]
        record['cpu_us'] = [v for _, v in calls[2*k:2*k+2]]
        step = 1 if k == 0 else -1
        # The MKV origin can be nonzero (variable_pts starts at 83 ms).
        expected = [[1000*(t-side[0]) for t in side] for side in result['pts_ms'][::step]]
        ensure(expected == record['pts_us'], 'Normalized timestamps differ from assembly')
    result['audit'] = dict(zip(ORDERS,logs))
    # Materialize eligible coordinates independently of any matcher's output.
    result['unique'] = sorted(score.score(ref, result['lineage'],
        [(g[0],j) for j,g in enumerate(result['lineage']) if len(g)==1])[1])
    return result


def batch(args, tools, folder, rows, meta):
    floor = args.floor_gib * 2**30
    folder.mkdir(exist_ok=True)
    manifest = folder/'run.json'
    names = [r['id']+'.'+c for r in rows for c in bench.recipes(r)]
    expected = dict(meta,expected=names)
    if manifest.exists():
        ensure(json.loads(manifest.read_text())==expected, 'Resume requires the same build and fixtures')
    else:
        ensure(not list(folder.iterdir()), 'Refusing to mix unrelated files')
        bench.put(manifest, expected)
    for row in rows:
        name = row['id']
        if args.source and args.source != name:
            continue
        pending = [c for c in bench.recipes(row) if not (folder/(name+'.'+c+'.json')).exists()]
        if not pending:
            continue
        m.room(folder, floor)
        with TemporaryDirectory(dir=folder.parent) as d:
            tmp = Path(d)
            source = m.source(row, args.cache, tmp, True, floor)
            kind = row['kind']
            ref = m.decode(source,m.N,True) if kind=='progressive' else fields.native(source,kind,tmp)
            other = None
            if set(pending) & {'ad_insert','unrelated'}:
                alt = bench.BY_ID[row['other']]
                ensure(alt!=row and all(alt[k]==row[k] for k in ('track','split')), 'Split crossed')
                other = m.decode(m.source(alt,args.cache,tmp,True,floor),m.N,True)
            for c in pending:
                m.room(folder, floor)
                dest = folder/(name+'.'+c+'.json')
                with TemporaryDirectory(dir=tmp) as job:
                    result = record(row,c,ref,other,source,Path(job),tools)
                    bench.put(Path(job)/'result.json',result)
                    (Path(job)/'result.json').rename(dest)
                print(name,c,result['scores']['forward']['regional']['correct'],flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('cache','build','out'):
        parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--source',choices=[r['id'] for r in bench.SOURCES if r['split']!='reserve'])
    parser.add_argument('--floor-gib',type=int,default=16)
    args=parser.parse_args()
    ensure(args.floor_gib>=0,'Negative floor')
    args.out=args.out.resolve()
    args.out.mkdir(exist_ok=True)
    tools={'regional':[(args.build/k).resolve(strict=True) for k in ('framealign','ffmpeg')]}
    meta=dict(version=1,python=platform.python_version(),numpy=bench.np.__version__,
              files={p.name:m.sha(p) for p in [ROOT/'sources.json', *ROOT.glob('*.py'), Path(__file__)]},
              encoders=[bench.fingerprint(Path(shutil.which(x))) for x in ('ffmpeg','ffprobe')],
              matchers={'regional':list(map(bench.fingerprint,tools['regional']))})
    for track,split,folder in GROUPS:
        rows=[r for r in bench.SOURCES if r['track']==track and r['split']==split]
        batch(args,tools,args.out/folder,rows,meta)


if __name__=='__main__':
    main()
