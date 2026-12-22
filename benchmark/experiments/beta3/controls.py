# SPDX-License-Identifier: LGPL-2.1-or-later
"""Repeat the 44 quiet controls and eight independently assembled Crew cases."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PAIRED = HERE.parent/'brackets'/'paired'
sys.path[:0] = [str(HERE),str(PAIRED),str(HERE.parents[1])]
import bench
import compare
import media as m
import score
from experiments.quiet import check
import context


def run(paths, raw, tmp, build):
    saved = []
    original = compare._verify

    def inspect(log, report, outputs, frames):
        pairs = original(log,report,outputs,frames)
        blocked = report['regional'].get('time_conflicts',[])
        m.ensure(not set(pairs).intersection(map(tuple, blocked)), 'Veto emitted')
        saved.append([list(p) for p in blocked])
        return pairs

    maps = []
    with patch.object(compare,'_verify',inspect):
        for step in (1,-1):
            pairs = compare.run(*build,'regional',paths[::step],raw[::step],tmp)
            maps.append([p[::step] for p in pairs])
    m.ensure(maps[0]==maps[1] and saved[0]==[v[::-1] for v in saved[1]],'Different directions')
    return maps[0],saved[0]


def quiet(root, cache, builds, floor):
    src = m.source(bench.BY_ID['container'],cache,root,True,floor)
    for title in ('container','moving','small','chroma'):
        ref = m.decode(src,m.N,True) if title=='container' else check.synthetic(title)
        for name, ids in check.cases():
            m.room(root,floor)
            with TemporaryDirectory(dir=root) as tmp:
                job=Path(tmp)
                paths,raw,truth,stamps = check.assemble(name,title,ref,ids,job)
                row = dict(name=title+'.'+name,decoded=[sha256(b''.join(fs)).hexdigest() for fs in raw])
                for version,build in builds.items():
                    pairs,blocked = run(paths,raw,job,build)
                    stats,_ = score.score(ref,truth,pairs)
                    row[version] = dict(pairs=pairs,blocked=blocked,stats=stats)
                yield row


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('cache','v41','v42','out'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--floor-gib',type=int,default=16)
    args=p.parse_args()
    m.ensure(args.floor_gib>=0,'Negative floor')
    floor=args.floor_gib*2**30
    builds={v:[(getattr(args,v)/name).resolve(strict=True) for name in ('framealign','ffmpeg')]
            for v in ('v41','v42')}
    m.room(args.out.parent,floor)
    with TemporaryDirectory(dir=args.out.parent) as folder, args.out.open('x') as out:
        root=Path(folder).resolve()
        old=[json.loads(s) for s in (PAIRED/'context.jsonl').read_text().splitlines()]
        # Pass an empty cache of previously measured maps. Every cell must actually run.
        for before,after in zip(old,context.run(root,builds['v42'],args.cache,{},floor),strict=True):
            m.ensure(before==json.loads(json.dumps(after)), 'Crew fixture or decision changed')
            print(json.dumps(dict(crew=after),separators=(',',':')),file=out,flush=True)
            print('Crew',after['edits'],[33,28] in before['pairs'],flush=True)
        for row in quiet(root,args.cache,builds,floor):
            old,new=row['v41'],row['v42']
            expected=[[69,70],[70,71],[71,72]] if row['name']=='container.avc' else []
            m.ensure(old['blocked']==[] and new['blocked']==expected,'Unexpected withholding')
            m.ensure(set(old['pairs'])-set(map(tuple,expected))==set(new['pairs']),'Unexpected map')
            m.ensure(old['stats']['correct']==new['stats']['correct'],'Correct pair lost')
            if expected:
                m.ensure(not new['pairs'] and old['stats']['wrong_time']==3,'Slip not reproduced')
            print(json.dumps(row,separators=(',',':')),file=out,flush=True)
            print(row['name'],new['stats']['correct'],new['blocked'],flush=True)


if __name__=='__main__':
    main()
