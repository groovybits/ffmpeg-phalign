# SPDX-License-Identifier: LGPL-2.1-or-later
"""Reproduce a false blend pattern near AVC prediction boundaries."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from moving_controls import bench, compare, ensure, execute, lines, m, reference, score

# Maximum GOP, CRF, B-frames. The first window exposed the problem.
SETTINGS = [(10,21,3),(10,30,4),(12,28,0),(15,24,3),(24,32,2),
            (25,26,4),(48,22,0),(50,29,3),(60,25,4),(90,34,3)]
FRESH = [(11,23,3),(36,26,0)]
BUILDS = ('v43','v44','v45','v46')


def cases():
    for spec in SETTINGS:
        for strength in (0,12):
            yield 'first','mobile',spec,strength
    for name in ('mobile','crew','news','foreman'):
        for spec in FRESH:
            for strength in (0,12):
                yield 'later',name,spec,strength


def edits(group, strength):
    if not strength:
        return []
    start,skip = (6,81) if group=='first' else (4,64)
    return [i for i in range(start,m.N-1,5) if i!=skip]


def baseline(build, files, raw, root, truth):
    pairs = []
    for d in (1,-1):
        result = compare.run(*build,'regional',files[::d],raw[::d],root)
        pairs.append([p[::d] for p in result])
    ensure(pairs[0] == pairs[1], 'Changed baseline on reversal')
    stats,_ = score.score(raw[0],truth,pairs[0])
    return dict(pairs=pairs[0],stats=stats,removed=[])


def sample(root, source, group, title, spec, strength, builds):
    period,crf,bframes = spec
    indices = edits(group,strength)
    ref = list(source)
    data = list(ref)
    truth = [[i] for i in range(m.N)]
    for i in indices:
        data[i] = m.mix(ref[i],ref[i+1],strength)
        truth[i].append(i+1)
    a,b = root/'a.mkv',root/'b.mkv'
    m.ff(*m.raw_input(m.CLOCK),'-an','-threads','1','-c:v','libx264','-preset','veryfast',
         '-crf',str(crf),'-x264-params',f'keyint={period}:scenecut=0:bframes={bframes}:threads=1',
         b,data=b''.join(data))
    m.encode(ref,m.CLOCK,a,'identity')
    raw = [m.decode(file,m.N) for file in (a,b)]
    ensure(ref==raw[0], 'Reference changed')
    row = dict(group=group,title=title,period=period,crf=crf,bframes=bframes,strength=strength,
               edits=indices,decoded=[sha256(b''.join(x)).hexdigest() for x in raw])
    for version,build in builds.items():
        run = baseline if version=='v43' else execute
        row[version] = run(build,[a,b],raw,root,truth)
    return row


def verify(rows):
    totals = {}
    for row,(group,title,spec,strength) in zip(rows,cases(),strict=True):
        ensure((row['group'],row['title'],row['strength'])==(group,title,strength)
               and tuple(row[k] for k in ('period','crf','bframes'))==spec, 'Recipe drift')
        indices = edits(group,strength)
        ensure(row['edits']==indices, 'Incorrect blend positions')
        before = set(map(tuple,row['v43']['pairs']))
        old = set(map(tuple,row['v45']['pairs']))
        new = set(map(tuple,row['v46']['pairs']))
        ensure(old <= new and all(j not in indices for i,j in new-old),
               'Lost an existing pair or admitted a blend')
        for key in BUILDS:
            item = row[key]
            pairs = set(map(tuple,item['pairs']))
            marked = set(map(tuple,item['removed']))
            ensure(len(pairs)==len(item['pairs']) and pairs<=before and marked==before-pairs,
                   'Unexpected map or veto list')
            ensure(item['pairs']==sorted(item['pairs']) and all(i==j and 0<=i<m.N for i,j in pairs),
                   'Wrong timing')
            correct = {p for p in pairs if p[1] not in indices}
            blends = pairs-correct
            stats = item['stats']
            ensure((stats['eligible'],stats['correct'],stats['mixed_accepted'],stats['accepted'])==
                   (m.N-len(indices),len(correct),len(blends),len(pairs)), 'Bad stats')
            lost = {p for p in marked if p[1] not in indices}
            totals.setdefault((group,key),Counter()).update(cases=1,correct=len(correct),
                    eligible=m.N-len(indices),accepted=len(pairs),blends=len(blends),lost=len(lost))
    for label,counts in totals.items():
        print(*label,dict(counts))
    return totals


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in (*BUILDS,'out','cache'):
        p.add_argument('--'+key,type=Path)
    p.add_argument('--demo',type=Path,help='Create the Mobile GOP 48 example and check VMAF')
    p.add_argument('--floor-gib',type=int,default=16)
    args = p.parse_args()
    if args.demo:
        from tile_vmaf import check
        ensure(args.cache and args.v46 and args.floor_gib>=0,'Supply cache, v46 and valid floor')
        root = args.demo.resolve()
        root.mkdir()
        floor = args.floor_gib*2**30
        m.room(root,floor)
        ref = m.decode(m.source(bench.BY_ID['mobile'],args.cache,root,True,floor),m.N,True)
        saved, = [row for row in lines(HERE/'prediction.jsonl')
                  if row['group']=='first' and row['period']==48 and row['strength']==12]
        build = args.v46.resolve()
        demo = sample(root,ref,'first','mobile',(48,22,0),12,
                      {'v46':[build/'framealign',build/'ffmpeg']})
        ensure(all(saved[k]==v for k,v in json.loads(json.dumps(demo)).items()),'Demo drift')
        check(root,build,[root/'a.mkv',root/'b.mkv'],saved['v46'])
    if args.out:
        ensure(args.cache and args.floor_gib>=0 and all(getattr(args,k) for k in BUILDS),
               'Supply all four builds, the source cache and a nonnegative floor')
        builds = {k:[(getattr(args,k)/tool).resolve(strict=True) for tool in ('framealign','ffmpeg')]
                  for k in BUILDS}
        saved = lines(HERE/'prediction.jsonl')
        root = args.out.resolve().parent
        floor = args.floor_gib*2**30
        current = None
        with args.out.open('x') as out:
            for group,title,spec,strength in cases():
                m.room(root,floor)
                if current!=(group,title):
                    current = group,title
                    entry = bench.BY_ID[title]
                    ensure(entry['split'] in ('development','evaluation'), 'Sealed input')
                    ref = (reference(title,args.cache,root,floor) if group=='later' else
                           m.decode(m.source(entry,args.cache,root,True,floor),m.N,True))
                with TemporaryDirectory(dir=root) as d:
                    item = sample(Path(d),ref,group,title,spec,strength,builds)
                print(json.dumps(item,separators=(',',':')),file=out,flush=True)
        ensure(lines(args.out)==saved,'Replay diverges from saved evidence')
    verify(lines(args.out or HERE/'prediction.jsonl'))


if __name__=='__main__':
    main()
